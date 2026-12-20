from typing import TYPE_CHECKING, ClassVar, Final

import pytest
from aican_effect.ports import EffectAdapter

from aican_testing import samples
from aican_testing.conformance import context, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from aican_effect.ports import Effects
    from aican_kernel.adapter import Section

BRICK: Final = "effects"
SAMPLE: Final = 2


def unfilled(adapter: object) -> list[str]:
    return [] if isinstance(adapter, EffectAdapter) else ["the adapter does not fill the port"]


def _cut(sound: bytes) -> list[str]:
    return ["a sample is cut"] if len(sound) % SAMPLE else []


def inconsistent(effects: Effects) -> list[str]:
    sound = samples.tone(0.5)
    effect = effects.started()
    return [
        *_cut(effect.push(sound) + effect.end()),
        *_cut(effects.whole(sound)),
        *([] if effects.whole(sound) == effects.whole(sound) else ["the same sound gives another one"]),
    ]


def unnamed(first: Effects, second: Effects) -> list[str]:
    return [] if first.fingerprint == second.fingerprint else ["the same section has two fingerprints"]


class EffectConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    def test_the_adapter_fills_its_port(self, effect_adapter: EffectAdapter) -> None:
        nothing_wrong(unfilled(effect_adapter))

    def test_every_setting_of_the_adapter_has_a_description(self, effect_adapter: EffectAdapter) -> None:
        nothing_wrong(undescribed(effect_adapter))

    def test_the_settings_given_raise_no_problem(self, effect_adapter: EffectAdapter, effect_section: Section) -> None:
        nothing_wrong(problems(effect_adapter, effect_section))

    async def test_what_comes_out_of_the_effects_is_a_sound(
        self, effect_adapter: EffectAdapter, effect_section: Section
    ) -> None:
        async with effect_adapter.opened(effect_section, context(BRICK, effect_section)) as effects:
            nothing_wrong(inconsistent(effects))

    async def test_the_same_section_has_one_fingerprint(
        self, effect_adapter: EffectAdapter, effect_section: Section
    ) -> None:
        async with (
            effect_adapter.opened(effect_section, context(BRICK, effect_section)) as first,
            effect_adapter.opened(effect_section, context(BRICK, effect_section)) as second,
        ):
            nothing_wrong(unnamed(first, second))
