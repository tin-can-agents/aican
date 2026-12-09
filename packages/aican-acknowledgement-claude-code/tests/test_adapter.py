import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, cast

import anyio
import pytest
from aican_acknowledgement.ports import Bridge, Clip, Outcome, Prepare, Refused, Request
from aican_acknowledgement_claude_code.adapter import GRACE, ClaudeCodeAcknowledgementAdapter, claude_code_setup
from aican_acknowledgement_claude_code.phrased import Phrased
from aican_acknowledgement_claude_code.sessions import ClaudeCode, ClaudeCodeSetup
from aican_acknowledgement_claude_code.settings import ClaudeCodeSettings
from aican_kernel.adapter import Section
from aican_testing.acknowledgement_conformance import AcknowledgementConformance
from aican_testing.conformance import context

pytestmark = pytest.mark.anyio

PATIENCE: Final = 10.0
SOUND: Final = b"\x01\x00" * 480
WORDING: Final = {"prompt": "Acknowledge.", "warm_up": "Hello."}
FAKE: Final = """
import json, sys
for line in sys.stdin:
    print(json.dumps({"type": "system", "subtype": "init", "apiKeySource": "none"}), flush=True)
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "Go on."}), flush=True)
"""


class TestClaudeCodeConforms(AcknowledgementConformance):
    @pytest.fixture
    def acknowledgement_adapter(self) -> ClaudeCodeAcknowledgementAdapter:
        return ClaudeCodeAcknowledgementAdapter()

    @pytest.fixture
    def acknowledgement_section(self) -> Section:
        return {"executable": "/nonexistent/claude"}


def fake_claude(directory: Path) -> str:
    path = directory / "claude"
    _ = path.write_text(f"#!{sys.executable}\n{FAKE}", encoding="utf-8")
    path.chmod(0o755)
    return str(path)


class Voices:
    @asynccontextmanager
    async def following(self, _prepare: Prepare, /) -> AsyncGenerator[None]:
        yield

    async def whole(self, sentence: str, /) -> bytes | None:
        return SOUND if sentence else None


class Fallback:
    last: str | None = None

    def anticipate(self, _request: Request, /) -> None:
        pass

    def said(self, sentence: str, /) -> None:
        self.last = sentence

    async def __call__(self, _request: Request, /) -> Clip | None:
        return ("Let me see.", SOUND)


def review(text: str, /, *, last: str | None) -> str | Refused:
    return text if last is None else Refused(reason="repeated", phrase=text, matched=None)


@dataclass(slots=True)
class Wired:
    told: list[Outcome] = field(default_factory=list)
    fallback: Fallback | None = field(default_factory=Fallback)
    reviewed: bool = True

    def bridge(self) -> Bridge:
        return Bridge(
            voices=Voices(),
            review=review if self.reviewed else None,
            tell=self.told.append,
            fallback=self.fallback,
        )


ASKED: Final = Request(words="Where are we?", route=None, fallback="neutral", voice="first")


async def warm(phrased: Phrased) -> None:
    writing = cast("ClaudeCode", phrased.phrase)
    with anyio.fail_after(PATIENCE):
        while True:
            if writing.spares.statistics().tasks_waiting_send > 0:
                return
            await anyio.sleep(0.01)


def test_the_claude_code_setup_takes_the_settings_and_the_wording_of_the_language() -> None:
    settings = ClaudeCodeSettings(model="sonnet", timeout=10.0, warm_up_timeout=20.0)
    assert claude_code_setup(settings, "Acknowledge.", "Hello.") == ClaudeCodeSetup(
        executable="claude",
        model="sonnet",
        effort="low",
        prompt="Acknowledge.",
        warm_up="Hello.",
        turns=5,
        timeout=10.0,
        warm_up_timeout=20.0,
        retry=30.0,
        grace=GRACE,
    )


async def test_claude_code_writes_the_acknowledgement_and_closes_when_left(tmp_path: Path) -> None:
    section = {"wait": PATIENCE, "executable": fake_claude(tmp_path), **WORDING}
    wired = Wired()
    adapter = ClaudeCodeAcknowledgementAdapter()
    async with (
        adapter.opened(section, context("acknowledgement")) as joinable,
        joinable.joined(wired.bridge()) as acknowledgement,
    ):
        phrased = cast("Phrased", acknowledgement)
        await warm(phrased)
        assert await phrased(ASKED) == ("Go on.", SOUND)
    assert (phrased.closed, [each.source for each in wired.told]) == (True, ["phrased"])


async def unwritten(section: Section, wired: Wired) -> Clip | None:
    adapter = ClaudeCodeAcknowledgementAdapter()
    async with (
        adapter.opened(section, context("acknowledgement")) as joinable,
        joinable.joined(wired.bridge()) as acknowledgement,
    ):
        acknowledgement.anticipate(ASKED)
        acknowledgement.said("Hello.")
        return await acknowledgement(ASKED)


async def test_a_language_without_wording_keeps_the_fallback() -> None:
    wired = Wired()
    assert await unwritten({}, wired) == ("Let me see.", SOUND)
    assert cast("Fallback", wired.fallback).last == "Hello."


async def test_a_language_without_review_keeps_the_fallback() -> None:
    assert await unwritten(WORDING, Wired(reviewed=False)) == ("Let me see.", SOUND)


async def test_a_language_without_wording_and_no_fallback_says_nothing() -> None:
    assert await unwritten({}, Wired(fallback=None)) is None


def test_it_is_available_everywhere() -> None:
    assert ClaudeCodeAcknowledgementAdapter().available()


def test_a_setting_it_does_not_know_is_a_problem() -> None:
    assert [problem.detail for problem in ClaudeCodeAcknowledgementAdapter().problems({"words": 3})] == ["words"]
