"""The /tasks bulk buttons must reply with a count, not crash."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from memoriant_ops_bot.orchestrator.selectors.task_selector import handle_task_callback


@pytest.mark.parametrize("action", ["tsc:cancelall", "tsc:cleanup"])
@pytest.mark.parametrize("count", [1, 3])
async def test_bulk_action_reports_count(action: str, count: int) -> None:
    hub = MagicMock()
    hub.cancel_all = AsyncMock(return_value=count)
    hub.registry.cleanup_finished.return_value = count
    hub.registry.list_all.return_value = []

    response = await handle_task_callback(hub, 1, action)

    assert str(count) in response.text
