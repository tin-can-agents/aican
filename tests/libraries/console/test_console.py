import io

from rich.console import Console

from aican.libraries.console.console import said, tabled

ROWS = (("vlc", "allowed"), ("[chrono]", "pending"))


def shown(*, terminal: bool, no_color: bool) -> tuple[Console, io.StringIO]:
    written = io.StringIO()
    return Console(file=written, force_terminal=terminal, no_color=no_color, width=80, highlight=False), written


def tabled_in(*, terminal: bool, no_color: bool) -> str:
    console, written = shown(terminal=terminal, no_color=no_color)
    tabled(("tool", "state"), ROWS, console)
    return written.getvalue()


def test_lines_are_said_as_they_are_markup_included() -> None:
    console, written = shown(terminal=False, no_color=False)
    said(["[bold]vlc[/bold]: allowed"], console)
    assert written.getvalue() == "[bold]vlc[/bold]: allowed\n"


def test_a_table_redirected_is_plain_text() -> None:
    assert tabled_in(terminal=False, no_color=False) == "vlc: allowed\n[chrono]: pending\n"


def test_a_table_under_no_color_is_plain_text() -> None:
    assert tabled_in(terminal=True, no_color=True) == "vlc: allowed\n[chrono]: pending\n"


def test_a_table_in_a_terminal_is_drawn_with_its_headers() -> None:
    drawn = tabled_in(terminal=True, no_color=False)
    assert ("tool" in drawn, "[chrono]" in drawn, "vlc: allowed" in drawn) == (True, True, False)
