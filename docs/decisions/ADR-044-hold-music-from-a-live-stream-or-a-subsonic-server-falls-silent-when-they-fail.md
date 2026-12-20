# ADR-044 — Hold music from a live stream or a Subsonic server falls silent when they fail

**Date**: 2026-11-30, amended 2026-12-10 and 2026-12-20
**Status**: accepted, details the audio sources of [ADR-027](ADR-027-every-brick-of-the-voice-chain-is-swappable-behind-a-port.md) for the hold music; amended on 2026-12-06 (#330): the sources are packages of their own; amended on 2026-12-20: the hold music reads only as far as its channel plays it, the core decodes a stream with the timeout its adapter gives, the bridge runs as a systemd service, and the hold music's gain is that of its channel

## Context

#75 asks for the hold music to come from a folder, an internet radio or Marc's Navidrome library, rather than from one file. #87 put a source port in the speaking feature's domain, shared by `play` and the hold music, with a file and a folder as its first adapters, chosen with `adapter` and its table in `[hold_music]` as ADR-027's settings by port say. Two things were still missing:

- The hold music decoded its source whole at startup and looped it in memory, about 23 MB for a four-minute track. A folder only ever gave the one track drawn at start, and a radio or a library cannot be decoded whole at all.
- No adapter reached the network. Icecast and Shoutcast serve a radio as a plain HTTP stream, which FFmpeg opens like a file. Navidrome implements the [Subsonic API](https://www.subsonic.org/pages/api.jsp), version 1.16.1 with [OpenSubsonic](https://opensubsonic.netlify.app/) extensions: `getRandomSongs` gives a batch of random songs, with optional `genre`, `fromYear`, `toYear` and `musicFolderId` filters, and `stream` gives a song's audio, transcoded on request with `format` and `maxBitRate`. Its token authentication sends `u`, a salt `s` and `t`, the MD5 of the password followed by the salt, with `v`, `c` and `f=json`.

A network source fails in ways a file does not: a server out of reach, one that accepts and never answers, an HTTP error, a wrong password, a stream that drops. None of these may end a conversation.

Checked on 2026-11-30:

- [py-opensonic](https://github.com/khers/py-opensonic), the maintained Python client of the OpenSubsonic API, is GPL-3.0 only and built on aiohttp. The bridge is MIT and speaks HTTP through httpx. py-sonic, the client it was forked from, is GPL too and no longer follows OpenSubsonic.
- OpenSubsonic's [API key extension](https://opensubsonic.netlify.app/docs/extensions/apikeyauth) would spare the password, but [Navidrome's page on the API](https://www.navidrome.org/docs/developers/subsonic-api) does not say it supports it, and every Subsonic server supports the token.

## Decision

- **The hold music decodes as it plays.** The player built in pulls frames from a track in a worker thread and reads only as far as its channel plays it, through the `queued` of the `Output` port of the player contract, a little ahead so that the fade out has music to fall over, and reads the next track of its source when one ends. A hold paused by the mix reads nothing more and plays on from where it was; a live audio keeps being read and dropped meanwhile, so that it stays live. Each hold starts at the next track, as the maintainer decided on 2026-12-08 (#401); when the source holds a single track, which is not live, the hold resumes it where the last one left it, as he decided on 2026-12-11.
- **A live audio is opened again at each hold.** A track says whether it is live. A live audio, and what was decoded ahead of it, is dropped when the hold fades out, and the next hold picks it again, rather than holding a connection open or reading it only to throw it away.
- **A failure leaves the rest of the hold silent.** A source that refuses or cannot be read ends the music of that hold, logged with the reason; the next hold tries again. A track that gives no sound, or is cut after its first sound, gives way to the next one, which is how a dropped radio is opened again within the hold and how a playlist outlives a missing file; three tracks in a row without sound end the music of the hold. Every failure of FFmpeg, network ones included, is a reason in the value that ends the track, and a Subsonic server that cannot be asked gives an `AudioRefused`, the values of [ADR-043](ADR-043-the-domain-is-pure-and-tools-hold-it.md). Since nothing is decoded at start, a source that cannot be read does not stop the bridge: it is found, and logged, at the first hold.
- **A stream is an adapter of the source port.** `AudioStream`, in the package `aican-audio-source-stream`, gives a track with an HTTP or HTTPS address, live, and the `timeout` of its settings, chosen with `adapter = "stream"` and `[hold_music.stream]`. The core decodes it through PyAV with the stream decoder of `aican-audio`, which bounds the opening and each read with that timeout and asks FFmpeg's HTTP protocol to reconnect a live stream that drops, within the same timeout. It is named in the log by its host and path only.
- **A Subsonic server is an adapter of the source port.** `SubsonicLibrary`, in the package `aican-audio-source-subsonic`, gives the songs of a playlist named in its settings or, without one, a batch from `getRandomSongs`, with the filters set, and another at each pass; each song is decoded from `stream`, not live, so a pause resumes it where it was. Asked for a name, it looks among the playlists, the albums, the artists and the genres of the server. Chosen with `adapter = "subsonic"` and `[hold_music.subsonic]`, it tells the bus when the server first gives songs and when a request fails, and says nothing otherwise.
- **httpx, not a client library**, for these endpoints, as for the speech server. The pure part, building the queries and reading the answers into songs and resources or a refusal returned as a value, is in the adapter's domain.
- **The token, never the password, and a salt for each request**, drawn from a cryptographic source of randomness. The address of a stream carries the token, so it is kept out of every reason the decoder gives, a song is logged by its artist and title, and the default log leaves out the requests that the HTTP client would log with their address.
- **The password comes from the environment.** It is a `SecretStr` that no setting shows, and like the Mumble password it is not required in `config.toml`: its environment variable, named after its section as for every setting, is merged with the rest of the section read from the file, as the configuration guide shows.
- **Spotify is set aside.** Its Web API controls playback but gives no audio, its Web Playback SDK plays only in a browser behind DRM, and its terms forbid recording or re-streaming its content.

## Consequences

- The memory of the hold music no longer grows with the length of a track, and a folder plays every one of its tracks.
- The first chunk of a stream or a song waits for its connection: a radio starts as late as its server answers, up to the timeout. Opening the source during `hold_music.delay`, as #75 suggests, is not done yet.
- Without music, a hold whose source is down stays silent rather than playing a default file, as #75 first proposed: `hold_music.file` no longer exists since the settings by port, and a fallback source would be a second source to configure.
- A song from Navidrome resumed after a long pause reads from a connection the server may have closed; it then fails after its first sound, and the next song plays.
- Loudness differs from one song to the next: ReplayGain tags, and OpenSubsonic's `replayGain` field, are not read yet, and the gain of the hold music's channel applies to every source alike.
- The password reaches the bridge's process environment, readable by the user's own processes, as the Mumble password already does.
- The tests serve a WAV file from a local HTTP server, leave a socket unanswered and fake the Subsonic server with httpx's `MockTransport`, so they need no network.

## Alternatives considered

- **py-opensonic as the Subsonic client**: its GPL-3.0 licence does not fit an MIT package, and it would bring aiohttp beside httpx for two endpoints.
- **The OpenSubsonic API key instead of the password**: it spares the password, but Navidrome's support for it is not documented, and the token works with every Subsonic server. It can become a second way to authenticate once a server shows it in `getOpenSubsonicExtensions`.
- **A password file**, such as a systemd credential: a standard alternative for the systemd service the bridge runs as, but the environment variable, which its unit may take from an `EnvironmentFile`, already keeps the password out of `config.toml`, as for Mumble.
- **Retrying a failed source within the hold, with a backoff**: a source that fails at once would be asked again and again for the length of a hold. FFmpeg's reconnection covers a stream that drops, and the next hold tries again.
- **Fetching the stream with httpx and handing PyAV a file object**: it would keep the token out of FFmpeg entirely, at the cost of a reader of our own between httpx and PyAV; FFmpeg's HTTP protocol, its reconnection and its timeouts are the standard way, and the token is kept out of the log instead.
- **Keeping a radio's connection open between holds**: the radio goes on without the listener, so resuming means either a stalled stream or audio read and thrown away.
