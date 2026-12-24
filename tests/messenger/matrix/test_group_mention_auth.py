"""With no room allowlist, group members must be on the user allowlist."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from memoriant_ops_bot.messenger.matrix.bot import MatrixBot


def _authorized(sender: str, *, rooms: list[str], users: list[str], dm: bool = False) -> bool:
    bot = SimpleNamespace(
        _config=SimpleNamespace(
            group_mention_only=True,
            matrix=SimpleNamespace(allowed_rooms=rooms, allowed_users=users),
        ),
        _allowed_rooms_set=set(rooms),
        _is_dm_room=lambda _room: dm,
    )
    event = MagicMock()
    event.sender = sender
    return MatrixBot._is_authorized(bot, SimpleNamespace(room_id="!group:s"), event)


def test_stranger_rejected_in_group_without_room_allowlist() -> None:
    assert _authorized("@stranger:s", rooms=[], users=["@owner:s"]) is False


def test_listed_user_accepted_in_group_without_room_allowlist() -> None:
    assert _authorized("@owner:s", rooms=[], users=["@owner:s"]) is True


def test_nobody_accepted_when_both_allowlists_are_empty() -> None:
    assert _authorized("@stranger:s", rooms=[], users=[]) is False


@pytest.mark.parametrize("sender", ["@stranger:s", "@owner:s"])
def test_listed_room_still_admits_every_member(sender: str) -> None:
    assert _authorized(sender, rooms=["!group:s"], users=["@owner:s"]) is True
