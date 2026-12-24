"""Matrix reactions press bot buttons, so they must pass the allowlists."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from nio import MatrixRoom, ReactionEvent

from memoriant_ops_bot.messenger.matrix.bot import MatrixBot


def _bot(*, group_mention_only: bool = False) -> MatrixBot:
    bot = MatrixBot.__new__(MatrixBot)
    bot._ready = True
    bot._client = SimpleNamespace(user_id="@bot:s")
    bot._config = SimpleNamespace(
        group_mention_only=group_mention_only,
        matrix=SimpleNamespace(allowed_rooms=["!ok:s"], allowed_users=["@owner:s"]),
    )
    bot._allowed_rooms_set = {"!ok:s"}
    bot._button_tracker = MagicMock()
    bot._button_tracker.match_reaction.return_value = "upg:no"
    bot._handle_button_callback = AsyncMock()
    return bot


async def _react(bot: MatrixBot, room_id: str, sender: str) -> None:
    room = MagicMock(spec=MatrixRoom)
    room.room_id = room_id
    room.member_count = 5
    event = MagicMock(spec=ReactionEvent)
    event.sender = sender
    event.reacts_to = "$m"
    event.key = "1"
    await bot._on_reaction(room, event)


@pytest.mark.parametrize("mention_only", [False, True])
@pytest.mark.parametrize(
    ("room_id", "sender"), [("!ok:s", "@stranger:s"), ("!other:s", "@owner:s")]
)
async def test_unauthorized_reaction_ignored(room_id: str, sender: str, mention_only: bool) -> None:
    bot = _bot(group_mention_only=mention_only)
    await _react(bot, room_id, sender)
    bot._handle_button_callback.assert_not_awaited()


async def test_authorized_reaction_runs_callback() -> None:
    bot = _bot()
    await _react(bot, "!ok:s", "@owner:s")
    bot._handle_button_callback.assert_awaited_once_with("!ok:s", "$m", "upg:no")
