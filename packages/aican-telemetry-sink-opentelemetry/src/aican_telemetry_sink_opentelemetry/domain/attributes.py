from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican_telemetry_sink.reports import Acknowledged, AcknowledgementChosen, FinishedTurn, Forwarded, Unsaid

type Attribute = str | int | float | bool | tuple[Mapping[str, str | float], ...]


def turn_attributes(turn: FinishedTurn) -> dict[str, Attribute]:
    response = {} if turn.response is None else {"response.latency": turn.response}
    return {"interrupted": turn.interrupted, **response}


def forwarded_attributes(report: Forwarded, voice_end: int) -> dict[str, Attribute]:
    understood = report.understood
    route = {} if understood.route is None else {"aican.route.name": understood.route}
    fallback = {} if understood.fallback is None else {"aican.route.fallback": understood.fallback}
    return {
        "aican.utterance.text": report.text,
        "aican.utterance.interrupted": report.interrupted,
        "aican.voice.end_time_unix_nano": voice_end,
        **route,
        **fallback,
        "aican.route.ranking": tuple({"route": name, "score": score} for name, score in understood.ranking),
    }


def played_attributes(report: Acknowledged) -> dict[str, Attribute]:
    return {"aican.acknowledgement.sentence": report.sentence, "aican.utterance.text": report.words}


def chosen_attributes(report: AcknowledgementChosen) -> dict[str, Attribute]:
    optional = {
        "aican.acknowledgement.sentence": report.sentence,
        "aican.acknowledgement.reason": report.reason,
        "aican.acknowledgement.phrasing.duration": report.phrasing,
        "aican.acknowledgement.voicing.duration": report.voicing,
    }
    return {
        "aican.utterance.text": report.words,
        "aican.acknowledgement.source": report.source,
        "aican.acknowledgement.wait.duration": report.waited,
        **{key: value for key, value in optional.items() if value is not None},
    }


def unsaid_attributes(report: Unsaid) -> dict[str, Attribute]:
    return {
        "aican.reminder.said.characters": report.said,
        "aican.reminder.written.characters": report.written,
        "aican.reminder.ratio": report.ratio,
        "aican.reminder.floor": report.floor,
        "aican.reminder.text": report.text,
    }
