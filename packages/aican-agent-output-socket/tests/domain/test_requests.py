import json
from datetime import UTC, datetime
from typing import cast

import pytest
from aican_agent_output.ports import Conversation
from aican_agent_output_socket.domain.requests import (
    Ignored,
    Listed,
    Loaded,
    Refused,
    listing,
    loaded,
    refusal,
    request_of,
    unknown,
    unreadable,
)


def conversation(name: str, directory: str | None) -> Conversation:
    return Conversation(name=name, directory=directory, updated_at=datetime(2026, 12, 11, 9, 0, tzinfo=UTC))


def asked(method: str, **params: object) -> dict[str, object]:
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}


def test_the_conversations_may_be_listed() -> None:
    assert request_of(asked("session/list")) == Listed(id=1, directory=None)


@pytest.mark.parametrize("params", [None, {"cwd": None, "cursor": None}, {"cwd": 3}])
def test_the_conversations_of_every_folder_are_listed_without_one(params: object) -> None:
    assert request_of({"id": 1, "method": "session/list", "params": params}) == Listed(id=1, directory=None)


def test_the_conversations_of_one_folder_may_be_listed() -> None:
    assert request_of(asked("session/list", cwd="/work")) == Listed(id=1, directory="/work")


def test_a_next_page_never_given_is_refused() -> None:
    assert request_of(asked("session/list", cursor="2", cwd="/work")) == Refused(
        id=1, code=-32602, message="the sessions are listed at once, without a cursor"
    )


def test_a_conversation_may_be_loaded_as_acp_does() -> None:
    assert request_of(asked("session/load", sessionId="s", cwd="/", mcpServers=[])) == Loaded(id=1, conversation="s")


@pytest.mark.parametrize("params", [{}, {"sessionId": 3}, None, []])
def test_a_conversation_to_load_must_be_named(params: object) -> None:
    assert request_of({"id": 1, "method": "session/load", "params": params}) == Refused(
        id=1, code=-32602, message="session/load needs a sessionId"
    )


@pytest.mark.parametrize("method", ["session/prompt", "session/cancel", None])
def test_any_other_request_is_refused(method: object) -> None:
    assert request_of({"id": "a", "method": method}) == Refused(
        id="a", code=-32601, message="only session/list and session/load are answered"
    )


def test_a_notification_is_ignored() -> None:
    assert request_of({"method": "session/load"}) == Ignored()


@pytest.mark.parametrize("message", ["text", [], 3, None])
def test_what_is_not_a_request_is_refused(message: object) -> None:
    assert request_of(message) == Refused(id=None, code=-32600, message="a request is a JSON object")


@pytest.mark.parametrize("id_", [True, 1.5, [], None])
def test_an_identifier_that_json_rpc_does_not_know_is_taken_for_none(id_: object) -> None:
    assert request_of({"id": id_, "method": "session/list"}) == Listed(id=None, directory=None)


def test_the_conversations_are_listed_with_their_last_moment() -> None:
    assert json.loads(listing(Listed(id=1, directory=None), (conversation("s", "/work"),))) == {
        "jsonrpc": "2.0",
        "id": 1,
        "result": {"sessions": [{"sessionId": "s", "cwd": "/work", "updatedAt": "2026-12-11T09:00:00+00:00"}]},
    }


def listed(wanted: str | None, *directories: str | None) -> list[str]:
    told = cast(
        "dict[str, dict[str, list[dict[str, str]]]]",
        json.loads(listing(Listed(id=1, directory=wanted), tuple(conversation("s", each) for each in directories))),
    )
    return [session["cwd"] for session in told["result"]["sessions"]]


def test_the_conversations_of_every_folder_are_told() -> None:
    assert listed(None, "/work", "/play") == ["/work", "/play"]


def test_only_the_conversations_of_the_folder_asked_for_are_told() -> None:
    assert listed("/work", "/work", "/work/below") == ["/work"]


@pytest.mark.parametrize("wanted", [None, "relative"])
def test_a_conversation_without_an_absolute_folder_is_not_told(wanted: str | None) -> None:
    assert listed(wanted, None, "relative") == []


def test_the_end_of_a_conversation_loaded_is_told() -> None:
    assert json.loads(loaded("a")) == {"jsonrpc": "2.0", "id": "a", "result": {}}


def test_a_refusal_is_told_as_an_error() -> None:
    assert json.loads(refusal(Refused(id=2, code=-1, message="no"))) == {
        "jsonrpc": "2.0",
        "id": 2,
        "error": {"code": -1, "message": "no"},
    }


def test_a_conversation_not_kept_is_not_found() -> None:
    assert unknown(Loaded(id=1, conversation="s")) == Refused(
        id=1, code=-32002, message="no such session in the history"
    )


def test_what_is_not_json_is_refused() -> None:
    assert unreadable() == Refused(id=None, code=-32700, message="a request is one JSON object on one line")
