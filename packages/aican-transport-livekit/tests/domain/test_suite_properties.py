from typing import Final

from aican_transport_livekit.domain.suite import Chosen, NoCommonSuite, Suite, chosen
from hypothesis import given
from hypothesis import strategies as st

IDENTIFIERS: Final = st.integers(min_value=0, max_value=0xFFFF)
VERSIONS: Final = st.integers(min_value=1, max_value=9)
SUITES: Final = st.dictionaries(
    VERSIONS, st.builds(Suite, kem=IDENTIFIERS, kdf=IDENTIFIERS, aead=IDENTIFIERS, signature=st.text())
)


def is_common(choice: Chosen | NoCommonSuite, suites: dict[int, Suite], offered: frozenset[int]) -> bool:
    match choice:
        case Chosen(version=version, suite=suite):
            return version in offered and suites[version] == suite
        case NoCommonSuite():
            return offered.isdisjoint(suites)


@given(suites=SUITES, offered=st.frozensets(VERSIONS))
def test_the_suite_chosen_is_one_both_sides_know(suites: dict[int, Suite], offered: frozenset[int]) -> None:
    assert is_common(chosen(suites, offered), suites, offered)
