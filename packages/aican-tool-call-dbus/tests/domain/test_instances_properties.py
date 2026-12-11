from aican_tool_call_dbus.domain.actions import known
from aican_tool_call_dbus.domain.instances import opening, presence_of
from hypothesis import given
from hypothesis import strategies as st

NAME = "org.mpris.MediaPlayer2.vlc"
URIS = st.lists(st.sampled_from(["https://radio.example/fip", "file:///home/me/song.ogg", "a:b"]), min_size=1).map(
    tuple[str, ...]
)
ACTIONS = st.lists(
    st.fixed_dictionaries(
        {
            "kind": st.sampled_from(["dbus-method", "desktop-launch"]),
            "destination": st.sampled_from([NAME, "org.example.other"]),
            "path": st.just("/org/mpris/MediaPlayer2"),
            "interface": st.sampled_from(["org.mpris.MediaPlayer2.Player", "org.freedesktop.Application"]),
            "member": st.sampled_from(["OpenUri", "Open", "Play"]),
            "signature": st.sampled_from(["s", "asa{sv}", ""]),
            "returns": st.sampled_from(["", "b"]),
        }
    ),
    max_size=4,
).map(tuple[dict[str, str], ...])
OWNER = ":1.4"
OWNERS = st.dictionaries(
    st.sampled_from([f"{NAME}.instance1", f"{NAME}.instance2", f"{NAME}.instance3"]), st.sampled_from([OWNER, ":1.9"])
).map(lambda owners: tuple(owners.items()))


@given(ACTIONS, URIS)
def test_an_opening_calls_an_accepted_method(actions: tuple[dict[str, str], ...], uris: tuple[str, ...]) -> None:
    call = opening(actions, uris)
    assert call is None or call.method in [known(action) for action in actions]


@given(OWNERS)
def test_a_name_held_by_the_owner_of_the_tool_is_never_a_stray(owners: tuple[tuple[str, str], ...]) -> None:
    strays = presence_of(NAME, owners, owner=OWNER).strays
    assert not set(strays) & {name for name, owner in owners if owner == OWNER}
