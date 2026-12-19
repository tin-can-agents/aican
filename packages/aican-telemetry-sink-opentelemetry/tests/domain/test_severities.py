from aican_telemetry_sink.reports import Acknowledged, AcknowledgementChosen, Forwarded, Understood, Unsaid
from aican_telemetry_sink_opentelemetry.domain.severities import Severity, kept, severity_named, severity_of

FORWARDED = Forwarded(
    text="Where are we?",
    interrupted=False,
    understood=Understood(route=None, ranking=(), fallback=None),
    voice_end=1.0,
    at=1.5,
)
PLAYED = Acknowledged(sentence="Let me see.", words="Where are we?", at=2.0)
CHOSEN = AcknowledgementChosen(
    words="Where are we?",
    sentence=None,
    source="routed",
    reason=None,
    phrasing=None,
    voicing=None,
    waited=0.1,
    at=2.0,
)
UNSAID = Unsaid(said=4, written=150, ratio=3, floor=120, text="A long list.", at=2.5)


def test_the_severities_are_the_lowest_numbers_of_their_ranges_in_opentelemetry() -> None:
    assert [each.value for each in Severity] == [1, 5, 9, 13, 17, 21]


def test_a_severity_is_named_by_its_short_name_in_lower_case() -> None:
    assert severity_named("warn") is Severity.WARN


def test_an_utterance_forwarded_holds_the_words_said_and_is_a_trace() -> None:
    assert severity_of(FORWARDED) is Severity.TRACE


def test_an_acknowledgement_played_holds_the_words_said_and_is_a_trace() -> None:
    assert severity_of(PLAYED) is Severity.TRACE


def test_an_acknowledgement_chosen_holds_the_words_said_and_is_a_trace() -> None:
    assert severity_of(CHOSEN) is Severity.TRACE


def test_a_reminder_of_text_left_unsaid_holds_the_text_written_and_is_a_debug() -> None:
    assert severity_of(UNSAID) is Severity.DEBUG


def test_a_severity_below_the_minimum_is_dropped() -> None:
    assert not kept(Severity.DEBUG, Severity.INFO)


def test_a_severity_at_the_minimum_is_kept() -> None:
    assert kept(Severity.INFO, Severity.INFO)


def test_a_severity_above_the_minimum_is_kept() -> None:
    assert kept(Severity.ERROR, Severity.INFO)
