import os
from pathlib import Path

import pytest
from aican_transport_pipewire.client_configuration import (
    SHIPPED,
    VARIABLE,
    adapted,
    private_configuration,
)


def named() -> str:
    return Path(os.environ[VARIABLE]).read_text(encoding="utf-8")


def test_the_private_configuration_is_the_shipped_one_with_two_properties_added() -> None:
    with private_configuration(SHIPPED):
        own = named().replace("\n    loop.cancel = false", "").replace("\n    jack.default-as-system = true", "")
    assert own == SHIPPED.read_text(encoding="utf-8")


def test_each_property_is_set_in_its_section() -> None:
    assert adapted("context.properties = {\n}\njack.properties = {\n}\n") == (
        "context.properties = {\n    loop.cancel = false\n}\n"
        "jack.properties = {\n    jack.default-as-system = true\n}\n"
    )


@pytest.mark.parametrize("shipped", ["jack.properties = {\n}\n", "context.properties = {\n}\n"])
def test_a_configuration_without_one_of_the_sections_is_refused(shipped: str) -> None:
    with pytest.raises(OSError, match="holds no"):
        _ = adapted(shipped)


def test_a_variable_that_was_unset_is_unset_again(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(VARIABLE, raising=False)
    with private_configuration(SHIPPED):
        pass
    assert VARIABLE not in os.environ


def test_a_variable_that_was_set_gets_its_value_back(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(VARIABLE, "mine.conf")
    with private_configuration(SHIPPED):
        pass
    assert os.environ[VARIABLE] == "mine.conf"


def fail_inside() -> None:
    with private_configuration(SHIPPED):
        raise RuntimeError


def test_the_variable_gets_its_value_back_after_a_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(VARIABLE, "mine.conf")
    with pytest.raises(RuntimeError):
        fail_inside()
    assert os.environ[VARIABLE] == "mine.conf"


def test_the_private_file_is_removed_once_left() -> None:
    with private_configuration(SHIPPED):
        private = Path(os.environ[VARIABLE])
    assert not private.exists()
