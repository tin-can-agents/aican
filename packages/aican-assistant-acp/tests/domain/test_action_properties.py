from typing import Final

from aican_assistant_acp.domain.action import SHOWN, Hidden, shown_action
from hypothesis import given
from hypothesis import strategies as st

MARKER: Final = "Zq7xMarker"
HIDDEN: Final = Hidden(command="runs a command", search="searches the files", web="browses the web")
HIDDEN_KINDS: Final = (
    st.none() | st.sampled_from(["execute", "search", "fetch"]) | st.text().filter(lambda kind: kind not in SHOWN)
)


@given(before=st.text(), after=st.text(), kind=HIDDEN_KINDS)
def test_no_part_of_a_hidden_title_is_shown(before: str, after: str, kind: str | None) -> None:
    assert MARKER not in shown_action(f"{before}{MARKER}{after}", kind, HIDDEN)


@given(first=st.text(), second=st.text(), kind=HIDDEN_KINDS)
def test_the_action_of_a_hidden_kind_does_not_depend_on_its_title(first: str, second: str, kind: str | None) -> None:
    assert shown_action(first, kind, HIDDEN) == shown_action(second, kind, HIDDEN)


@given(title=st.text(), kind=st.sampled_from(sorted(SHOWN)))
def test_a_kind_that_names_no_command_shows_its_title(title: str, kind: str) -> None:
    assert shown_action(title, kind, HIDDEN) == title
