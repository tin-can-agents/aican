import pytest
from aican_testing.agent_output_conformance import EARLIER, ScriptedFeed, misshapen

pytestmark = pytest.mark.anyio

SCRIPTED = ScriptedFeed(past=("one",), coming=("two", "three"))


def test_what_cannot_follow_the_agent_does_not_fill_the_port() -> None:
    assert misshapen(None) == ["what is opened does not fill the port"]


async def test_the_scripted_feed_tells_live_what_comes_only() -> None:
    async with SCRIPTED.live() as lines:
        assert [line async for line in lines] == ["two", "three"]


async def test_the_scripted_feed_tells_the_current_conversation_then_what_comes() -> None:
    async with SCRIPTED.current() as lines:
        assert [line async for line in lines] == ["one", "two", "three"]


async def test_the_scripted_feed_has_one_earlier_conversation() -> None:
    assert await SCRIPTED.earlier(EARLIER) == ("one",)


async def test_the_scripted_feed_knows_no_other_conversation() -> None:
    assert await SCRIPTED.earlier("other") == ()


async def test_the_scripted_feed_lists_its_conversation() -> None:
    assert [each.name for each in await SCRIPTED.conversations()] == [EARLIER]
