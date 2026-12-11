from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Admission:
    room: str
    identity: str
    issuer: str
    lifetime: int


def claims(admission: Admission, now: int) -> dict[str, object]:
    return {
        "iss": admission.issuer,
        "sub": admission.identity,
        "nbf": now,
        "exp": now + admission.lifetime,
        "video": {
            "room": admission.room,
            "roomJoin": True,
            "canPublish": True,
            "canPublishSources": ["microphone"],
            "canPublishData": False,
            "canSubscribe": True,
            "canUpdateOwnMetadata": True,
        },
    }
