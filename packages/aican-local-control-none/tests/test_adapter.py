import pytest
from aican_kernel.adapter import Section
from aican_kernel.problems import Category
from aican_local_control_none.adapter import NoLocalControlAdapter
from aican_testing.conformance import AdapterConformance, Settled, said_nothing
from aican_testing.local_control_conformance import LocalControlConformance


class TestConforms(LocalControlConformance, AdapterConformance):
    @pytest.fixture
    def local_control_adapter(self) -> NoLocalControlAdapter:
        return NoLocalControlAdapter()

    @pytest.fixture
    def local_control_section(self) -> Section:
        return {}

    @pytest.fixture
    def adapter(self, local_control_adapter: NoLocalControlAdapter) -> NoLocalControlAdapter:
        return local_control_adapter

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing

    @pytest.fixture
    def section(self, local_control_section: Section) -> Section:
        return local_control_section


def test_a_setting_that_does_not_exist_is_told_with_its_key() -> None:
    assert [(each.detail, each.category) for each in NoLocalControlAdapter().problems({"volume": 1})] == [
        ("volume", Category.COULD_NOT_START)
    ]


def test_it_is_available_everywhere() -> None:
    assert NoLocalControlAdapter().available()
