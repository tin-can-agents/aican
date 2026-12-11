from dataclasses import replace
from datetime import UTC, datetime

from aican.features.conversation.abilities.hold_conversation.domain.news import NewsWording, notes_of, told
from aican.features.conversation.domain.turn_taking import (
    BridgeCut,
    EndingHeld,
    Forward,
    NotificationMissed,
    NotificationSaid,
    RanOrder,
)

WORDING = NewsWording(
    cut_while_talking="Cut while talking.",
    cut_while_silent="Cut while silent.",
    notification_said="A {kind} notification was said.",
    notification_missed="A {kind} notification was missed.",
    order_ran="{order} ran at {time}.",
    order_failed="Not run: {reason}.",
    cut_off="Cut off.",
    ending_held="The end is held.",
)


def test_a_cut_while_the_assistant_talked_is_told_as_such() -> None:
    assert told(BridgeCut(talking=True), WORDING) == "Cut while talking."


def test_a_cut_while_the_bridge_was_silent_is_told_as_such() -> None:
    assert told(BridgeCut(talking=False), WORDING) == "Cut while silent."


def test_a_notification_said_is_told_with_its_kind() -> None:
    assert told(NotificationSaid(kind="timer"), WORDING) == "A timer notification was said."


def test_a_notification_missed_is_told_with_its_kind() -> None:
    assert told(NotificationMissed(kind="task"), WORDING) == "A task notification was missed."


RAN = RanOrder(text="VLC pause.", at=datetime(2026, 12, 11, 9, 30, 5, 250, tzinfo=UTC))
RAN_TOLD = "VLC pause. ran at 2026-12-11T09:30:05+00:00."
PLAIN = Forward(text="Hello.", interrupted=False, pieces=1, failure=None, ran=())


def test_plain_words_carry_no_note() -> None:
    assert notes_of(PLAIN, WORDING) == ()


def test_an_order_that_ran_is_told_with_its_words_and_the_time_it_ran() -> None:
    assert notes_of(replace(PLAIN, ran=(RAN,)), WORDING) == (RAN_TOLD,)


def test_words_that_cut_the_assistant_off_are_told_as_such_after_the_orders_that_ran() -> None:
    assert notes_of(replace(PLAIN, interrupted=True, ran=(RAN,)), WORDING) == (RAN_TOLD, "Cut off.")


def test_an_order_that_failed_is_told_with_its_reason_just_before_its_words() -> None:
    assert notes_of(replace(PLAIN, failure="no player", ran=(RAN,)), WORDING) == (RAN_TOLD, "Not run: no player.")


def test_an_end_held_for_a_confirmation_is_told() -> None:
    assert told(EndingHeld(), WORDING) == "The end is held."
