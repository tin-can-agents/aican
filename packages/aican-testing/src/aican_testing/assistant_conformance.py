from typing import TYPE_CHECKING, ClassVar, Final, cast

import pytest
from aican_assistant.ports import AssistantAdapter, AssistantPeer

from aican_testing.conformance import context, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican_kernel.adapter import Section

BRICK: Final = "assistant"


def unfilled(adapter: object) -> list[str]:
    return [] if isinstance(adapter, AssistantAdapter) else ["the adapter does not fill the port"]


def unknown_live_keys(adapter: AssistantAdapter) -> list[str]:
    described = cast("Mapping[str, object]", adapter.schema.get("properties", {}))
    return [f"{key} applies on a reload and is not a setting" for key in sorted(adapter.reloadable - set(described))]


def misshapen(peer: object) -> list[str]:
    if not isinstance(peer, AssistantPeer):
        return ["what is opened does not fill the port"]
    return [] if peer.unanswered_after > 0 else ["the wait for an unanswering assistant is not positive"]


class AssistantConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    def test_the_adapter_fills_its_port(self, assistant_adapter: AssistantAdapter) -> None:
        nothing_wrong(unfilled(assistant_adapter))

    def test_every_setting_of_the_adapter_has_a_description(self, assistant_adapter: AssistantAdapter) -> None:
        nothing_wrong(undescribed(assistant_adapter))

    def test_the_keys_applied_on_a_reload_are_settings(self, assistant_adapter: AssistantAdapter) -> None:
        nothing_wrong(unknown_live_keys(assistant_adapter))

    def test_the_settings_given_raise_no_problem(
        self, assistant_adapter: AssistantAdapter, assistant_section: Section
    ) -> None:
        nothing_wrong(problems(assistant_adapter, assistant_section))

    async def test_what_is_opened_has_the_shape_of_the_port(
        self, assistant_adapter: AssistantAdapter, assistant_section: Section
    ) -> None:
        async with assistant_adapter.opened(assistant_section, context(BRICK)) as peer:
            nothing_wrong(misshapen(peer))
