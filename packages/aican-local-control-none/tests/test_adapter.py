import anyio
import pytest
from aican_kernel.adapter import Section
from aican_kernel.problems import Category
from aican_local_control_none.adapter import NoLocalControlAdapter
from aican_testing.conformance import context
from aican_testing.local_control_conformance import LocalControlConformance, Unasked


class TestConforms(LocalControlConformance):
    @pytest.fixture
    def local_control_adapter(self) -> NoLocalControlAdapter:
        return NoLocalControlAdapter()

    @pytest.fixture
    def local_control_section(self) -> Section:
        return {}


def test_a_setting_that_does_not_exist_is_told_with_its_key() -> None:
    assert [(each.detail, each.category) for each in NoLocalControlAdapter().problems({"volume": 1})] == [
        ("volume", Category.COULD_NOT_START)
    ]


def test_it_has_no_setting_to_describe() -> None:
    assert NoLocalControlAdapter().schema["properties"] == {}


def test_it_is_available_everywhere() -> None:
    assert NoLocalControlAdapter().available()


@pytest.mark.anyio
async def test_it_says_that_no_order_is_taken(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with (
        NoLocalControlAdapter().opened({}, context("local_control")) as control,
        anyio.create_task_group() as tasks,
    ):
        await tasks.start(control.serve, Unasked())
    assert "local control is off: its adapter takes no order" in caplog.text
