from aican_transport_livekit.domain.admission import Admission, claims

ADMISSION = Admission(room="home", identity="aican", issuer="key", lifetime=300)


def test_a_token_names_the_bridge_and_its_key_and_lasts_its_lifetime() -> None:
    admitted = claims(ADMISSION, 1000)
    assert {name: value for name, value in admitted.items() if name != "video"} == {
        "iss": "key",
        "sub": "aican",
        "nbf": 1000,
        "exp": 1300,
    }


def test_a_token_lets_the_bridge_speak_and_listen_in_one_room_only() -> None:
    assert claims(ADMISSION, 1000)["video"] == {
        "room": "home",
        "roomJoin": True,
        "canPublish": True,
        "canPublishSources": ["microphone"],
        "canPublishData": False,
        "canSubscribe": True,
        "canUpdateOwnMetadata": True,
    }
