import re
from collections.abc import Callable
from dataclasses import dataclass, field

import httpx
import pytest
from aican_audio_source.audio import AudioRefused
from aican_audio_source_subsonic.domain.protocol import Song, SubsonicRefused
from aican_audio_source_subsonic.implementation.http.availability import Availability
from aican_audio_source_subsonic.implementation.http.server import SubsonicServer, new_salt, token_of

URL = "https://navidrome.example.org"
WORD = "sesame"
SONG = Song(id="s1", title="So What", artist=None)


@dataclass
class Told:
    events: list[str] = field(default_factory=list)

    def availability(self) -> Availability:
        return Availability(ready=lambda: self.events.append("ready"), failed=self.events.append)


@dataclass
class Asked:
    urls: list[httpx.URL] = field(default_factory=list)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.urls.append(request.url)
        return httpx.Response(200, json={})


def unreachable(request: httpx.Request) -> httpx.Response:
    message = "connection refused"
    raise httpx.ConnectError(message, request=request)


def server(handler: Callable[[httpx.Request], httpx.Response], told: Told | None = None) -> SubsonicServer:
    return SubsonicServer(
        url=f"{URL}/",
        user="marc",
        password=WORD,
        http=httpx.Client(transport=httpx.MockTransport(handler)),
        availability=(told or Told()).availability(),
        salt=lambda: "c19b2d",
    )


def answering(response: httpx.Response) -> Callable[[httpx.Request], httpx.Response]:
    return lambda _request: response


def one_song(_body: object) -> tuple[Song, ...] | SubsonicRefused:
    return (SONG,)


def no_answer(_body: object) -> tuple[Song, ...] | SubsonicRefused:
    return SubsonicRefused(reason="wrong password")


def refusal(handler: Callable[[httpx.Request], httpx.Response]) -> str:
    match server(handler).asked("ping", (), one_song):
        case AudioRefused(reason=reason):
            return reason
        case found:
            pytest.fail(f"{found} was found")


def test_the_token_is_the_md5_of_the_password_and_the_salt() -> None:
    assert token_of(WORD, "c19b2d") == "26719a1196d2a940705a59634eb18eab"


def test_a_salt_is_sixteen_random_hexadecimal_digits() -> None:
    assert re.fullmatch(r"[0-9a-f]{16}", new_salt())


def test_a_request_is_made_to_the_endpoint_with_its_query() -> None:
    asked = Asked()
    _ = server(asked).asked("getAlbum", (("id", "a1"),), one_song)
    assert (asked.urls[0].path, asked.urls[0].params["id"]) == ("/rest/getAlbum", "a1")


def test_a_request_carries_a_token_rather_than_the_password() -> None:
    asked = Asked()
    _ = server(asked).asked("ping", (), one_song)
    assert asked.urls[0].params["t"] == token_of(WORD, "c19b2d")
    assert WORD not in str(asked.urls[0])


def test_an_answer_gives_what_is_read_in_it() -> None:
    assert server(Asked()).asked("ping", (), one_song) == (SONG,)


def test_an_answer_that_refuses_is_refused_with_the_name_of_the_server() -> None:
    assert server(Asked()).asked("ping", (), no_answer) == AudioRefused(reason="navidrome.example.org: wrong password")


def test_an_http_error_is_refused() -> None:
    assert refusal(answering(httpx.Response(502))) == "navidrome.example.org answered HTTP 502"


def test_an_answer_that_is_not_json_is_refused() -> None:
    assert refusal(answering(httpx.Response(200, text="<html>"))).endswith("answered something that is not JSON")


def test_a_server_that_cannot_be_reached_is_refused() -> None:
    assert refusal(unreachable) == "navidrome.example.org cannot be reached: ConnectError"


def test_an_answer_tells_that_the_server_is_ready() -> None:
    told = Told()
    _ = server(Asked(), told).asked("ping", (), one_song)
    assert told.events == ["ready"]


def test_a_refusal_tells_that_the_server_failed() -> None:
    told = Told()
    _ = server(unreachable, told).asked("ping", (), one_song)
    assert told.events == ["navidrome.example.org cannot be reached: ConnectError"]
