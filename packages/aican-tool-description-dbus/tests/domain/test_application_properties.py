from aican_tool_description_dbus.domain.application import Application, presented
from hypothesis import given
from hypothesis import strategies as st

NO_LAUNCH: tuple[str, ...] = ()
APPLICATIONS = st.builds(
    Application,
    alias=st.text(),
    name=st.text(min_size=1),
    path=st.none(),
    descriptions=st.lists(st.text(min_size=1)).map(tuple[str, ...]),
    desktop=st.none() | st.text(min_size=1),
    launch=st.just(NO_LAUNCH),
)


@given(APPLICATIONS)
def test_an_application_is_always_presented_by_its_name(application: Application) -> None:
    assert application.name in presented(application, "").ways[0]


@given(APPLICATIONS)
def test_every_description_is_named_before_it_is_accepted(application: Application) -> None:
    ways = ", ".join(presented(application, "").ways)
    assert all(link in ways for link in application.descriptions)
