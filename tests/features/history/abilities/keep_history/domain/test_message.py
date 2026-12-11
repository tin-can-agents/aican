import json
from datetime import UTC, datetime, timedelta, timezone

from aican.features.history.abilities.keep_history.domain.message import Message, line_of, oldest_kept

MORNING = datetime(2026, 12, 11, 9, 0, tzinfo=UTC)


def message(**params: object) -> Message:
    return Message(conversation="session-1", directory="/work", at=MORNING, params=params)


def test_a_message_is_the_acp_notification_of_a_session_update() -> None:
    assert json.loads(line_of(message(sessionId="session-1", update={"sessionUpdate": "plan"}))) == {
        "jsonrpc": "2.0",
        "method": "session/update",
        "params": {
            "sessionId": "session-1",
            "update": {"sessionUpdate": "plan"},
            "_meta": {"aican/at": "2026-12-11T09:00:00+00:00", "aican/cwd": "/work"},
        },
    }


def test_the_moment_is_added_to_the_meta_the_agent_gave() -> None:
    assert json.loads(line_of(message(_meta={"traceparent": "00"})))["params"]["_meta"] == {
        "traceparent": "00",
        "aican/at": "2026-12-11T09:00:00+00:00",
        "aican/cwd": "/work",
    }


def test_a_meta_that_is_no_table_gives_way_to_the_moment() -> None:
    assert json.loads(line_of(message(_meta="odd")))["params"]["_meta"] == {
        "aican/at": "2026-12-11T09:00:00+00:00",
        "aican/cwd": "/work",
    }


def test_the_moment_keeps_its_time_zone() -> None:
    told = Message(conversation="c", directory="/work", at=MORNING.astimezone(timezone(timedelta(hours=1))), params={})
    assert '"aican/at": "2026-12-11T10:00:00+01:00"' in line_of(told)


def test_what_is_not_ascii_is_written_as_it_is() -> None:
    assert "déjà" in line_of(message(text="déjà"))


def test_the_days_kept_are_counted_back_from_now() -> None:
    assert oldest_kept(MORNING, 7) == datetime(2026, 12, 4, 9, 0, tzinfo=UTC)
