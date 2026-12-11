import ssl
from pathlib import Path
from typing import Final

import pytest
from aican_transport_mumble.implementation.mumble.tls import pinned_context

CHUNKS: Final = (
    "3082031d30820205a00302010202145699e8f5cc7e93bc59bf3caf1ad72cf5e8cdbc78300d06092a864886f70d01010b",
    "0500301d311b301906035504030c1254657374204d756d626c65205365727665723020170d3236313130393233353333",
    "385a180f32313236313031363233353333385a301d311b301906035504030c1254657374204d756d626c652053657276",
    "657230820122300d06092a864886f70d01010105000382010f003082010a0282010100fb15f57f39ac1e92242da0b25f",
    "0574b32ba16081097213bb2ea3526b108cb95b82d59513c1e12b2c22b7aeeb66bb900750b8283b04da33e52f5925bfcf",
    "86c720ab5cf51f025d1eaf3799418878779aed545b54647981e2a3798241c23d9e4100a93d1a6ff83960f57827c4c65f",
    "0c35960724ccca8abcc897eb71d22ff77a0279c92f74f6434edc70c4973b8842ff8705f3f4c26b54d9e4ea60edf7f93e",
    "70e64c31101a8b11380a3c1274c999018d0a2e1c3f9b9aa8c082f5f55a64a104ccb0af5a42619e8e6d8e4d08d428485b",
    "1322d5e02ee912776667f2e1f8bcf2cafab22ec1493d1e1974161687faea4fa601b54665f1336771f72f29c53373ca34",
    "ae6b990203010001a3533051301d0603551d0e04160414817d631f63b35c63adb7348650d0de35e08de6a2301f060355",
    "1d23041830168014817d631f63b35c63adb7348650d0de35e08de6a2300f0603551d130101ff040530030101ff300d06",
    "092a864886f70d01010b0500038201010039874ac6c3a5e084734fda80e91c21b2ac3169121fb6e80d64412de5c1835b",
    "b3d75e1638a21602b541022037754bd4f3b84304a2595ba0e65a95f95a072defa88df771a34e503d2f1b0a5e00a5edf3",
    "8200ed8c3a260696fddb18e7b20a1515b55d5a5a401fd09585e98846a9613fe604a9b9d917f8a968dd04b20f36d0e1b2",
    "f344d9e823cb37cbfc1e77211fac7f13b8c6b239a782de9cf7a3988800a094585b5cb5b5a3630df014de71ca31926ee5",
    "c8fac16912d9d887c51663e61c4c09369bbb9d3c0eebc0fdf305f533b5dd3ae3557dd9ea455c8f1c587997186f983765",
    "d43403e22e800b1191e96870139332b89a5de5e7c5c04a7c592d8567db420b80d7",
)
CERTIFICATE: Final = b"".join(bytes.fromhex(chunk) for chunk in CHUNKS)


@pytest.fixture
def server_certificate(tmp_path: Path) -> Path:
    path = tmp_path / "server.pem"
    _ = path.write_text(ssl.DER_cert_to_PEM_cert(CERTIFICATE), encoding="utf-8")
    return path


def test_the_server_certificate_is_required(server_certificate: Path) -> None:
    assert pinned_context(server_certificate).verify_mode == ssl.CERT_REQUIRED


def test_the_pinned_certificate_is_the_only_one_trusted(server_certificate: Path) -> None:
    assert pinned_context(server_certificate).get_ca_certs()[0]["subject"] == ((("commonName", "Test Mumble Server"),),)


def test_the_host_name_is_not_checked_because_the_certificate_itself_is_pinned(server_certificate: Path) -> None:
    assert not pinned_context(server_certificate).check_hostname


def test_protocols_older_than_tls_1_2_are_refused(server_certificate: Path) -> None:
    assert pinned_context(server_certificate).minimum_version == ssl.TLSVersion.TLSv1_2
