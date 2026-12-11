import jwt
import pytest
from aican_transport_livekit.domain.admission import Admission, claims
from aican_transport_livekit.implementation.jwt.token import Minter

OPAQUE = "0123456789abcdef0123456789abcdef"
ADMISSION = Admission(room="home", identity="aican", issuer="key", lifetime=300)


def now() -> float:
    return 1000.9


def minter() -> Minter:
    return Minter(admission=ADMISSION, secret=OPAQUE, wall_clock=now)


def test_a_token_holds_the_claims_of_its_admission() -> None:
    assert jwt.decode(
        minter()(), OPAQUE, algorithms=["HS256"], options={"verify_exp": False, "verify_nbf": False}
    ) == claims(ADMISSION, 1000)


def test_a_token_is_signed_with_the_secret() -> None:
    with pytest.raises(jwt.InvalidSignatureError):
        _ = jwt.decode(minter()(), OPAQUE[::-1], algorithms=["HS256"])


def test_a_token_is_minted_for_now() -> None:
    token = Minter(admission=ADMISSION, secret=OPAQUE)()
    assert "exp" in jwt.decode(token, OPAQUE, algorithms=["HS256"])


def test_the_secret_is_never_shown() -> None:
    assert OPAQUE not in repr(minter())
