from hypothesis import given
from hypothesis import strategies as st

from aican.features.speaking.abilities.announce.domain.confirmations import (
    Confirmation,
    Confirmations,
    confirmation_for,
    every_confirmation,
)

SENTENCES = st.text(min_size=1, max_size=10)
NAMES = st.sampled_from(["HassMediaPause", "HassMediaUnpause", "stop", "quit", "speak_louder"])
CHANNELS = st.sampled_from(["programs", "alarm", "notification"])
CONFIRMATIONS = st.builds(
    Confirmations,
    general=SENTENCES,
    by_order=st.dictionaries(
        NAMES,
        st.builds(
            Confirmation,
            sentence=SENTENCES,
            on_channel=st.dictionaries(CHANNELS, SENTENCES),
            at_limit=st.none() | SENTENCES,
        ),
    ),
)


@given(confirmations=CONFIRMATIONS, order=st.none() | NAMES, channel=st.none() | CHANNELS, at_limit=st.booleans())
def test_every_confirmation_said_is_voiced_at_startup(
    *, confirmations: Confirmations, order: str | None, channel: str | None, at_limit: bool
) -> None:
    assert confirmation_for(confirmations, order, channel, at_limit=at_limit) in every_confirmation(confirmations)
