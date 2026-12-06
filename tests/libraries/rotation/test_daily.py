from aican_rotation import daily

from aican.libraries.rotation.daily import DailyFile


def test_the_handler_a_logging_section_names_is_the_daily_file() -> None:
    assert DailyFile is daily.DailyFile
