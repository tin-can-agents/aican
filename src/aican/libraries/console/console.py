from typing import TYPE_CHECKING

from rich.console import Console
from rich.table import Table
from rich.text import Text

if TYPE_CHECKING:
    from collections.abc import Sequence


def console() -> Console:
    return Console(highlight=False, soft_wrap=True)


def styled(shown: Console) -> bool:
    return shown.is_terminal and not shown.no_color


def said(lines: Sequence[str], shown: Console) -> None:
    for line in lines:
        shown.print(line, markup=False)


def tabled(headers: tuple[str, str], rows: Sequence[tuple[str, str]], shown: Console) -> None:
    if not styled(shown):
        said([f"{first}: {second}" for first, second in rows], shown)
        return
    table = Table(*headers)
    for row in rows:
        table.add_row(*(Text(cell) for cell in row))
    shown.print(table)
