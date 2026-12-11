import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from platformdirs import user_state_path
from pydantic import Base64UrlBytes, BaseModel, ConfigDict

from aican_transport_livekit.domain.envelope import Phone


class _Model(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)


class _Phone(_Model):
    id: str
    name: str
    public_key: Base64UrlBytes
    suites: frozenset[int]


class _Phones(_Model):
    phones: tuple[_Phone, ...]


def _loaded(phone: _Phone) -> Phone:
    return Phone(id=phone.id, name=phone.name, public_key=phone.public_key, suites=phone.suites)


def _stored(phone: Phone) -> _Phone:
    return _Phone.model_construct(id=phone.id, name=phone.name, public_key=phone.public_key, suites=phone.suites)


@dataclass(frozen=True, slots=True)
class PhonesFile:
    path: Path

    def load(self) -> tuple[Phone, ...]:
        if not self.path.exists():
            return ()
        return tuple(_loaded(each) for each in _Phones.model_validate_json(self.path.read_bytes()).phones)

    def save(self, phones: tuple[Phone, ...], /) -> None:
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        stored = _Phones(phones=tuple(_stored(phone) for phone in phones))
        descriptor, draft = tempfile.mkstemp(dir=self.path.parent, prefix=".", suffix=".json")
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            _ = file.write(stored.model_dump_json(indent=2) + "\n")
        _ = Path(draft).replace(self.path)


def phones_file(path: Path | None) -> PhonesFile:
    return PhonesFile(path or user_state_path("aican") / "livekit" / "phones.json")
