from typing import TYPE_CHECKING, ClassVar

import pytest
from aican_error_reporter.settings import BRICK

from aican_testing.conformance import context, nothing_wrong, problems, undescribed

if TYPE_CHECKING:
    from aican_error_reporter.ports import ErrorReporterAdapter


def unnamed(destination: str | None) -> list[str]:
    return [] if destination is None or destination else ["the destination is named by an empty string"]


class ErrorReporterConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    def test_every_setting_of_the_adapter_has_a_description(self, error_reporter_adapter: ErrorReporterAdapter) -> None:
        nothing_wrong(undescribed(error_reporter_adapter))

    def test_an_empty_section_raises_no_problem(self, error_reporter_adapter: ErrorReporterAdapter) -> None:
        nothing_wrong(problems(error_reporter_adapter, {}))

    async def test_the_destination_of_the_errors_is_named_or_absent(
        self, error_reporter_adapter: ErrorReporterAdapter
    ) -> None:
        async with error_reporter_adapter.opened({}, context(BRICK, {})) as reporter:
            nothing_wrong(unnamed(reporter.destination))
