from dataclasses import dataclass, field

from aican_audio_source_subsonic.implementation.http.availability import Availability


@dataclass
class Told:
    events: list[str] = field(default_factory=list)

    def availability(self) -> Availability:
        return Availability(ready=lambda: self.events.append("ready"), failed=self.events.append)


def test_a_server_that_answers_twice_is_told_ready_once() -> None:
    told = Told()
    each = told.availability()
    _ = (each.answered(), each.answered())
    assert told.events == ["ready"]


def test_a_server_that_refuses_twice_is_told_failed_once_with_its_first_reason() -> None:
    told = Told()
    each = told.availability()
    _ = (each.refused("down"), each.refused("still down"))
    assert told.events == ["down"]


def test_a_server_that_answers_after_failing_is_told_ready_again() -> None:
    told = Told()
    each = told.availability()
    _ = (each.answered(), each.refused("down"), each.answered())
    assert told.events == ["ready", "down", "ready"]
