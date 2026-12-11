from dataclasses import dataclass
from typing import override

import pytest
from aican_transport.audio import BLOCK_BYTES

from aican.configuration.language import language_pack
from aican.entrypoints.speaking.waking import said_to_start
from aican.entrypoints.transport import Exchange
from tests.entrypoints.conftest import Kept, SettingsOf, Voiced

pytestmark = pytest.mark.anyio

ENGLISH = language_pack("en")


class Empty(Kept):
    @override
    async def stored(self, _sentence: str, /) -> bytes | None:
        return None


@dataclass(frozen=True, slots=True, kw_only=True)
class Unrecorded(Voiced):
    @override
    def cache(self, _name: str, /) -> Empty:
        return Empty()


async def test_the_recorded_notice_is_sent_while_the_bridge_wakes(settings_of: SettingsOf) -> None:
    exchange = Exchange()
    said = await said_to_start(settings_of(), ENGLISH, Voiced(), exchange)
    assert (said, any(exchange.sent(BLOCK_BYTES, 0.0))) == (True, True)


async def test_nothing_is_sent_before_the_notice_was_recorded(settings_of: SettingsOf) -> None:
    exchange = Exchange()
    said = await said_to_start(settings_of(), ENGLISH, Unrecorded(), exchange)
    assert (said, exchange.sent(BLOCK_BYTES, 0.0)) == (False, b"")
