import hashlib
import secrets
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import httpx
from aican_audio_source.audio import AudioRefused
from pydantic import JsonValue, TypeAdapter, ValidationError

from aican_audio_source_subsonic.domain.protocol import Query, SubsonicRefused, signature

if TYPE_CHECKING:
    from collections.abc import Callable

    from aican_audio_source_subsonic.implementation.http.availability import Availability

CLIENT: Final = "aican"
JSON: Final = TypeAdapter[JsonValue](JsonValue)


def new_salt() -> str:
    return secrets.token_hex(8)


def token_of(password: str, salt: str) -> str:
    return hashlib.md5((password + salt).encode(), usedforsecurity=False).hexdigest()


@dataclass(frozen=True, slots=True, kw_only=True)
class SubsonicServer:
    url: str
    user: str
    password: str
    http: httpx.Client
    availability: Availability
    salt: Callable[[], str] = new_salt

    @property
    def host(self) -> str:
        return httpx.URL(self.url).host

    def endpoint(self, name: str) -> str:
        return f"{self.url.rstrip('/')}/rest/{name}"

    def signed(self, query: Query) -> Query:
        salt = self.salt()
        return (*signature(user=self.user, token=token_of(self.password, salt), salt=salt, client=CLIENT), *query)

    def _answer(self, name: str, query: Query) -> JsonValue | AudioRefused:
        try:
            response = self.http.get(self.endpoint(name), params=self.signed(query))
        except httpx.HTTPError as error:
            return AudioRefused(reason=f"{self.host} cannot be reached: {type(error).__name__}")
        if response.is_error:
            return AudioRefused(reason=f"{self.host} answered HTTP {response.status_code}")
        try:
            return JSON.validate_json(response.content)
        except ValidationError:
            return AudioRefused(reason=f"{self.host} answered something that is not JSON")

    def _read[T](
        self, name: str, query: Query, read: Callable[[object], tuple[T, ...] | SubsonicRefused]
    ) -> tuple[T, ...] | AudioRefused:
        answer = self._answer(name, query)
        if isinstance(answer, AudioRefused):
            return answer
        found = read(answer)
        return AudioRefused(reason=f"{self.host}: {found.reason}") if isinstance(found, SubsonicRefused) else found

    def asked[T](
        self, name: str, query: Query, read: Callable[[object], tuple[T, ...] | SubsonicRefused]
    ) -> tuple[T, ...] | AudioRefused:
        found = self._read(name, query, read)
        if isinstance(found, AudioRefused):
            self.availability.refused(found.reason)
        else:
            self.availability.answered()
        return found
