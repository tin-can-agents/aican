import pytest
from aican_grammar_hassil.adapter import HassilGrammarAdapter
from aican_kernel.adapter import Section
from aican_kernel.problems import Category
from aican_testing.conformance import AdapterConformance, Settled, said_nothing
from aican_testing.grammar_conformance import GrammarConformance


class TestConforms(GrammarConformance, AdapterConformance):
    @pytest.fixture
    def grammar_adapter(self) -> HassilGrammarAdapter:
        return HassilGrammarAdapter()

    @pytest.fixture
    def grammar_section(self) -> Section:
        return {}

    @pytest.fixture
    def adapter(self, grammar_adapter: HassilGrammarAdapter) -> HassilGrammarAdapter:
        return grammar_adapter

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing

    @pytest.fixture
    def section(self, grammar_section: Section) -> Section:
        return grammar_section


def test_a_setting_that_does_not_exist_is_told_with_its_key() -> None:
    assert [(each.detail, each.category) for each in HassilGrammarAdapter().problems({"volume": 1})] == [
        ("volume", Category.COULD_NOT_START)
    ]


def test_it_is_available_everywhere() -> None:
    assert HassilGrammarAdapter().available()
