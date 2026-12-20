from typing import TYPE_CHECKING, ClassVar, Final

import pytest
from aican_tool_description.ports import Misdeclared, ToolDescriptionAdapter
from aican_tool_description.tools import Tool, Unreadable

from aican_testing.conformance import context, cut_short, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from aican_kernel.adapter import Section
    from aican_tool_description.commands import Listing
    from aican_tool_description.tools import Publications

BRICK: Final = "tool_description"
UNKNOWN: Final = Tool(alias="unknown", command=None, declared={})
STRANGE: Final = {"a-key-no-source-reads": True}


def unfilled(adapter: object) -> list[str]:
    return [] if isinstance(adapter, ToolDescriptionAdapter) else ["the adapter does not fill the port"]


def keyless(adapter: ToolDescriptionAdapter) -> list[str]:
    return [] if "properties" in adapter.tool_schema else ["the adapter does not say which keys of a tool it reads"]


def taken(adapter: ToolDescriptionAdapter) -> list[str]:
    told = "a key the adapter does not read is taken"
    return [] if isinstance(adapter.declared(STRANGE), Misdeclared) else [told]


def claimed(adapter: ToolDescriptionAdapter) -> list[str]:
    presented = ["a tool the adapter does not read is presented"] * (adapter.presented(UNKNOWN) is not None)
    reached = ["a tool the adapter does not read is reached"] * (adapter.access(UNKNOWN) is not None)
    return presented + reached


def sourceless(listing: Listing) -> list[str]:
    return [] if listing.source else ["a listing does not say its source"]


def published(publications: Publications | Unreadable) -> list[str]:
    if isinstance(publications, Unreadable):
        return [f"what a tool the adapter does not read publishes cannot be read: {publications.reason}"]
    return [f"a tool the adapter does not read publishes {name}" for name in publications.programs]


class ToolDescriptionConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    async def test_the_adapter_fills_its_port(self, tool_description_adapter: ToolDescriptionAdapter) -> None:
        nothing_wrong(unfilled(tool_description_adapter))

    async def test_every_setting_of_the_adapter_has_a_description(
        self, tool_description_adapter: ToolDescriptionAdapter
    ) -> None:
        nothing_wrong(undescribed(tool_description_adapter))

    async def test_the_settings_given_raise_no_problem(
        self, tool_description_adapter: ToolDescriptionAdapter, tool_description_section: Section
    ) -> None:
        nothing_wrong(problems(tool_description_adapter, tool_description_section))

    async def test_the_adapter_says_which_keys_of_a_tool_it_reads(
        self, tool_description_adapter: ToolDescriptionAdapter
    ) -> None:
        nothing_wrong([*keyless(tool_description_adapter), *taken(tool_description_adapter)])

    async def test_a_tool_it_does_not_read_is_neither_presented_nor_reached(
        self, tool_description_adapter: ToolDescriptionAdapter
    ) -> None:
        nothing_wrong(claimed(tool_description_adapter))

    async def test_a_tool_it_does_not_read_is_told_as_a_value_and_publishes_nothing(
        self, tool_description_adapter: ToolDescriptionAdapter, tool_description_section: Section
    ) -> None:
        async with tool_description_adapter.opened(
            tool_description_section, context(BRICK, tool_description_section)
        ) as description:
            listing = await description.commands(UNKNOWN)
            publications = await description.publications(UNKNOWN)
        nothing_wrong([*sourceless(listing), *published(publications)])

    async def test_an_adapter_whose_listing_is_cut_short_still_closes(
        self, tool_description_adapter: ToolDescriptionAdapter, tool_description_section: Section
    ) -> None:
        await cut_short(
            tool_description_adapter.opened(tool_description_section, context(BRICK, tool_description_section)),
            lambda description: description.commands(UNKNOWN),
        )
