from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar

from pydantic import Base64UrlBytes, BaseModel, ConfigDict

from aican_transport_livekit.domain.envelope import Phone
from aican_transport_livekit.implementation.disk.files import kept, write_private

if TYPE_CHECKING:
    from pathlib import Path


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
        stored = _Phones(phones=tuple(_stored(phone) for phone in phones))
        write_private(self.path, f"{stored.model_dump_json(indent=2)}\n".encode())


def phones_file(path: Path | None) -> PhonesFile:
    return PhonesFile(kept(path, "phones.json"))
