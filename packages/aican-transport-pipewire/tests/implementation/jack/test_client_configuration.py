import os
from pathlib import Path

import pytest
from aican_transport_pipewire.domain.configuration import adapted
from aican_transport_pipewire.implementation.jack.client_configuration import SHIPPED, VARIABLE, private_configuration


def named() -> str:
    return Path(os.environ[VARIABLE]).read_text(encoding="utf-8")


def named_twice() -> list[str]:
    with private_configuration(SHIPPED):
        first = named()
    with private_configuration(SHIPPED):
        return [first, named()]


def test_the_private_configuration_is_the_shipped_one_adapted_with_a_group_of_its_own() -> None:
    with private_configuration(SHIPPED):
        group = Path(os.environ[VARIABLE]).parent.name
        own = named()
    assert own == adapted(SHIPPED.read_text(encoding="utf-8"), group)


def test_two_private_configurations_share_no_group() -> None:
    first, second = named_twice()
    assert first != second


def refused(configuration: Path) -> None:
    with private_configuration(configuration):
        pass


def test_a_configuration_without_jack_properties_is_refused(tmp_path: Path) -> None:
    configuration = tmp_path / "jack.conf"
    _ = configuration.write_text("context.properties = {\n}\n", encoding="utf-8")
    with pytest.raises(OSError, match="holds no"):
        refused(configuration)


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
