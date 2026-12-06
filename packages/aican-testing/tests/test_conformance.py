from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Category, Problem
from aican_testing.conformance import context, not_a_probability, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator


class Scripted:
    def __init__(self, schema: Schema, troubles: tuple[Problem, ...] = ()) -> None:
        self._schema: Schema = schema
        self._troubles: tuple[Problem, ...] = troubles

    @property
    def schema(self) -> Schema:
        return self._schema

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return list(self._troubles)

    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[object]:
        yield object()


def test_a_check_with_nothing_wrong_passes() -> None:
    nothing_wrong([])


def test_a_check_that_finds_something_wrong_fails_and_says_what() -> None:
    with pytest.raises(AssertionError, match="first\nsecond"):
        nothing_wrong(["first", "second"])


def test_a_setting_without_a_description_is_wrong() -> None:
    schema: Schema = {"properties": {"model": {"description": "The model."}, "device": {}}}
    assert undescribed(Scripted(schema)) == ["the setting device has no description"]


def test_an_adapter_without_properties_has_no_setting_to_describe() -> None:
    assert undescribed(Scripted({})) == []


def test_the_problems_of_a_section_are_told_with_their_category_and_detail() -> None:
    troubled = Scripted({}, (Problem(category=Category.FATAL, message="no model", detail="model"),))
    assert problems(troubled, {}) == ["fatal: no model (model)"]


def test_a_value_outside_zero_and_one_is_not_a_probability() -> None:
    assert not_a_probability([0.0, 0.4, 1.0, 1.2, -0.1]) == ["1.2 is not a probability", "-0.1 is not a probability"]


def test_the_context_names_its_brick() -> None:
    assert context("end_of_turn").brick == "end_of_turn"
