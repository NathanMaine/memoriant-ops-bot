"""The internal API must authenticate callers when it listens beyond localhost."""

from __future__ import annotations

import runpy
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from aiohttp.test_utils import TestClient, TestServer

import memoriant_ops_bot
from memoriant_ops_bot.cli.base import CLIConfig, docker_wrap
from memoriant_ops_bot.multiagent.internal_api import InternalAgentAPI

_ENV = "MOPS_INTERAGENT_TOKEN"
_TOOLS = Path(memoriant_ops_bot.__file__).parent / "_home_defaults/workspace/tools"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(_ENV, "")
    monkeypatch.delenv(_ENV)


async def _client(api: InternalAgentAPI) -> TestClient:
    client = TestClient(TestServer(api._app))
    await client.start_server()
    return client


def _hub() -> MagicMock:
    hub = MagicMock()
    hub.submit.return_value = "t1"
    hub.registry.list_all.return_value = []
    return hub


async def test_docker_mode_rejects_unauthenticated_requests() -> None:
    api = InternalAgentAPI(port=0, docker_mode=True)
    hub = _hub()
    api.set_task_hub(hub)
    client = await _client(api)
    try:
        for headers in ({}, {"Authorization": "Bearer wrong"}):
            resp = await client.post("/tasks/create", json={"prompt": "x"}, headers=headers)
            assert resp.status == 401
            assert (await client.get("/tasks/list", headers=headers)).status == 401
        hub.submit.assert_not_called()
    finally:
        await client.close()


async def test_docker_mode_accepts_token_given_to_subprocesses() -> None:
    import os

    api = InternalAgentAPI(port=0, docker_mode=True)
    api.set_task_hub(_hub())
    client = await _client(api)
    try:
        token = os.environ[_ENV]
        assert len(token) >= 32
        cmd, _ = docker_wrap(["claude"], CLIConfig(working_dir=".", docker_container="box"))
        assert f"{_ENV}={token}" in cmd
        resp = await client.post(
            "/tasks/create", json={"prompt": "x"}, headers={"Authorization": f"Bearer {token}"}
        )
        assert resp.status == 200
        # `mops agents` probes health from the host without the token.
        assert (await client.get("/interagent/health")).status == 200
    finally:
        await client.close()


async def test_localhost_mode_unchanged() -> None:
    api = InternalAgentAPI(port=0)
    api.set_task_hub(_hub())
    client = await _client(api)
    try:
        assert (await client.post("/tasks/create", json={"prompt": "x"})).status == 200
    finally:
        await client.close()


@pytest.mark.parametrize(
    "script",
    ["task_tools/_shared.py", "agent_tools/ask_agent.py", "agent_tools/ask_agent_async.py"],
)
def test_tool_scripts_send_token(script: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(_ENV, "secret-token")
    seen: list[str | None] = []

    def fake_urlopen(req: object, **_: object) -> None:
        seen.append(req.get_header("Authorization"))  # type: ignore[attr-defined]
        raise OSError("stop before any network I/O")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    monkeypatch.setattr("sys.argv", ["tool", "target", "hello"])
    module = runpy.run_path(str(_TOOLS / script))
    calls = (
        [lambda: module["post_json"]("http://x", {}), lambda: module["get_json"]("http://x")]
        if "post_json" in module
        else [module["main"]]
    )
    for call in calls:
        with pytest.raises(SystemExit):
            call()
    assert seen == ["Bearer secret-token"] * len(calls)
