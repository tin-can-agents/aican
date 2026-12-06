import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, cast

import anyio
import pytest

from aican.configuration.language import PhrasingWording
from aican.configuration.settings import (
    ClaudeCodeAcknowledgementSettings,
    ClaudeCodePhrasingSettings,
    RouterAcknowledgementSettings,
)
from aican.entrypoints.acknowledgement import (
    GRACE,
    Acknowledged,
    PhrasingWiring,
    anticipate,
    chosen,
    claude_code_setup,
    phrasing,
)
from aican.entrypoints.lifecycle import Switched, switched
from aican.features.conversation.domain.turn_trace import AcknowledgementChosen, Report
from aican.features.speaking.abilities.acknowledge.domain.phrase import PhraseOutcome
from aican.features.speaking.abilities.acknowledge.implementation.acknowledge import Clips, Phrased
from aican.features.speaking.abilities.acknowledge.implementation.claude_code import ClaudeCode, ClaudeCodeSetup

pytestmark = pytest.mark.anyio

PATIENCE: Final = 10.0
SOUND: Final = b"\x01\x00" * 480
WORDING: Final = PhrasingWording(prompt="Acknowledge.", warm_up="Hello.", forbidden=(r"\bI will\b",))
FAKE: Final = """
import json, sys
for line in sys.stdin:
    print(json.dumps({"type": "system", "subtype": "init", "apiKeySource": "none"}), flush=True)
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "Go on."}), flush=True)
"""


def first(sentences: Sequence[str]) -> str:
    return sentences[0]


def fake_claude(directory: Path) -> str:
    path = directory / "claude"
    _ = path.write_text(f"#!{sys.executable}\n{FAKE}", encoding="utf-8")
    path.chmod(0o755)
    return str(path)


def claude_code_settings(directory: Path) -> ClaudeCodeAcknowledgementSettings:
    return ClaudeCodeAcknowledgementSettings(
        wait=PATIENCE, claude_code=ClaudeCodePhrasingSettings(executable=fake_claude(directory))
    )


async def voiced(sentence: str) -> bytes | None:
    return SOUND if sentence else None


def stop_route(words: str) -> str | None:
    return "stop" if words.startswith("Stop") else None


async def clips() -> Clips:
    recorded = Clips(draw=first)
    recorded.pools = [{"Let me see.": SOUND}]
    return recorded


@dataclass(slots=True)
class Wired:
    reports: list[Report] = field(default_factory=list)

    def wiring(self, wording: PhrasingWording | None = WORDING) -> PhrasingWiring:
        return PhrasingWiring(
            voice=voiced,
            route_of=stop_route,
            telemetry=self.reports.append,
            wording=wording,
            environment={"PATH": "/usr/bin:/bin"},
        )


async def warm(switch: Switched[Phrased | None]) -> None:
    assert switch.current is not None
    writing = cast("ClaudeCode", switch.current.phrase)
    with anyio.fail_after(PATIENCE):
        while True:
            if writing.spares.statistics().tasks_waiting_send > 0:
                return
            await anyio.sleep(0.01)


async def said(switch: Switched[Phrased | None], words: str) -> object:
    return await Acknowledged(phrasing=switch, clips=await clips())(words)


def test_the_claude_code_setup_takes_the_settings_and_the_wording_of_the_language() -> None:
    assert claude_code_setup(ClaudeCodePhrasingSettings(model="sonnet"), WORDING) == ClaudeCodeSetup(
        executable="claude",
        model="sonnet",
        effort="low",
        prompt="Acknowledge.",
        warm_up="Hello.",
        turns=5,
        timeout=15.0,
        retry=30.0,
        grace=GRACE,
    )


def test_an_outcome_is_reported_as_the_acknowledgement_chosen_at_its_time() -> None:
    outcome = PhraseOutcome(
        words="Hi?", sentence="Go on.", source="phrased", reason=None, phrasing=0.5, voicing=0.2, waited=0.1
    )
    assert chosen(outcome, 3.0) == AcknowledgementChosen(
        words="Hi?", sentence="Go on.", source="phrased", reason=None, phrasing=0.5, voicing=0.2, waited=0.1, at=3.0
    )


async def test_the_router_says_the_acknowledgement_by_default() -> None:
    async with switched(phrasing(RouterAcknowledgementSettings(), Wired().wiring())) as switch:
        anticipate(switch, "Where are we?")
        assert await said(switch, "Where are we?") == ("Let me see.", SOUND)


async def test_claude_code_writes_the_acknowledgement_once_chosen(tmp_path: Path) -> None:
    async with switched(phrasing(claude_code_settings(tmp_path), Wired().wiring())) as switch:
        await warm(switch)
        anticipate(switch, "Where are we?")
        assert await said(switch, "Where are we?") == ("Go on.", SOUND)


async def test_the_acknowledgement_chosen_is_reported(tmp_path: Path) -> None:
    wired = Wired()
    async with switched(phrasing(claude_code_settings(tmp_path), wired.wiring())) as switch:
        await warm(switch)
        _ = await said(switch, "Where are we?")
    assert [
        (report.source, report.sentence) for report in wired.reports if isinstance(report, AcknowledgementChosen)
    ] == [("phrased", "Go on.")]


async def test_the_words_of_a_routed_route_keep_the_routers_acknowledgement(tmp_path: Path) -> None:
    async with switched(phrasing(claude_code_settings(tmp_path), Wired().wiring())) as switch:
        assert await said(switch, "Stop it.") == ("Let me see.", SOUND)


async def test_a_language_without_wording_keeps_the_router(tmp_path: Path) -> None:
    async with switched(phrasing(claude_code_settings(tmp_path), Wired().wiring(None))) as switch:
        assert switch.current is None


async def test_going_back_to_the_router_closes_claude_code(tmp_path: Path) -> None:
    async with switched(phrasing(claude_code_settings(tmp_path), Wired().wiring())) as switch:
        written = switch.current
        await switch.switch(phrasing(RouterAcknowledgementSettings(), Wired().wiring()))
        await anyio.wait_all_tasks_blocked()
        assert (switch.current, written is not None and written.closed) == (None, True)


async def test_new_settings_start_a_new_claude_code(tmp_path: Path) -> None:
    settings = claude_code_settings(tmp_path)
    async with switched(phrasing(settings, Wired().wiring())) as switch:
        before = switch.current
        await switch.switch(phrasing(settings.model_copy(update={"wait": 0.1}), Wired().wiring()))
        assert (switch.current is not before, switch.current is not None) == (True, True)
