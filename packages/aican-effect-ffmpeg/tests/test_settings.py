import pytest
from aican_effect_ffmpeg.domain.chain import Compression, Loudness, Speed
from aican_effect_ffmpeg.settings import CompressorSettings, FfmpegSettings
from pydantic import ValidationError

LOWEST = {"threshold": -60.0, "ratio": 1.0, "attack": 0.01, "release": 0.01, "makeup": 0.0}
HIGHEST = {"threshold": 0.0, "ratio": 20.0, "attack": 2000.0, "release": 9000.0, "makeup": 36.0}


def settings_of(*chain: dict[str, object]) -> FfmpegSettings:
    return FfmpegSettings.model_validate({"chain": list(chain)})


def test_the_chain_is_empty_by_default() -> None:
    assert FfmpegSettings().chain == ()


def test_the_chain_keeps_the_order_of_its_effects() -> None:
    settings = settings_of({"effect": "compressor"}, {"effect": "speed", "factor": 1.2})
    assert [type(each.link) for each in settings.chain] == [Compression, Speed]


def test_the_compressor_starts_from_settings_made_for_speech() -> None:
    assert settings_of({"effect": "compressor"}).chain[0].link == Compression(
        threshold=-20.0, ratio=3.0, attack=10.0, release=150.0, makeup=4.0
    )


def test_the_loudness_is_the_one_of_ebu_r128_by_default() -> None:
    assert settings_of({"effect": "loudness"}).chain[0].link == Loudness(target=-23.0)


@pytest.mark.parametrize("target", [-40.01, -9.99])
def test_a_loudness_out_of_its_bounds_is_refused(target: float) -> None:
    with pytest.raises(ValidationError, match="target"):
        _ = settings_of({"effect": "loudness", "target": target})


@pytest.mark.parametrize("target", [-40.0, -10.0])
def test_the_extreme_loudnesses_are_accepted(target: float) -> None:
    assert settings_of({"effect": "loudness", "target": target}).chain[0].link == Loudness(target=target)


@pytest.mark.parametrize("factor", [0.49, 2.01])
def test_a_speed_out_of_its_bounds_is_refused(factor: float) -> None:
    with pytest.raises(ValidationError, match="factor"):
        _ = settings_of({"effect": "speed", "factor": factor})


@pytest.mark.parametrize("factor", [0.5, 2.0])
def test_the_extreme_speeds_are_accepted(factor: float) -> None:
    assert settings_of({"effect": "speed", "factor": factor}).chain[0].link == Speed(factor=factor)


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        ("threshold", -60.01),
        ("threshold", 0.01),
        ("ratio", 0.99),
        ("ratio", 20.01),
        ("attack", 0.0),
        ("attack", 2000.01),
        ("release", 0.0),
        ("release", 9000.01),
        ("makeup", -0.01),
        ("makeup", 36.01),
    ],
)
def test_a_compressor_setting_ffmpeg_would_refuse_is_refused(setting: str, value: float) -> None:
    with pytest.raises(ValidationError, match=setting):
        _ = settings_of({"effect": "compressor", setting: value})


@pytest.mark.parametrize("bounds", [LOWEST, HIGHEST], ids=["lowest", "highest"])
def test_the_extreme_compressor_settings_are_accepted(bounds: dict[str, float]) -> None:
    settings = CompressorSettings.model_validate({"effect": "compressor", **bounds})
    assert settings.model_dump(exclude={"effect"}) == bounds
