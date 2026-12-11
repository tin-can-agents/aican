from aican_transport_pipewire.domain.configuration import SectionMissing, adapted
from hypothesis import given
from hypothesis import strategies as st

SECTION = "jack.properties = {"
ADDED = "\n    node.always-process = false\n    jack.default-as-system = true"


@given(st.text(alphabet="abc{}=\n "), st.text(), st.text())
def test_what_the_configuration_held_is_kept(before: str, after: str, group: str) -> None:
    assert adapted(before + SECTION + after, group) == before + SECTION + ADDED + f"\n    node.group = {group}" + after


@given(st.text(alphabet="abc{}=\n "))
def test_a_configuration_that_does_not_speak_of_jack_is_refused(configuration: str) -> None:
    assert isinstance(adapted(configuration, "aican-jack-1"), SectionMissing)
