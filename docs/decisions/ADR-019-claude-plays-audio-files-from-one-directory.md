# ADR-019 — Claude plays audio files from one directory

**Date**: 2026-11-14, amended 2026-12-10 and 2026-12-20
**Status**: accepted; amended on 2026-12-20: a clip comes from the folders of the clips' audio source, has no bound on its size or length, is checked on the call and decoded as it plays

## Context

The speaker has no screen, so a sound Claude produces or finds, such as samples of the speech at several speeds to compare, can only be described. The agent reaches the bridge through the tools of its `voice` MCP server (`reply`, `end_session`, `board`), and the bridge already decodes an audio file with FFmpeg, through faster-whisper's `decode_audio`, for the hold music ([ADR-014](ADR-014-the-assistant-tells-when-it-works.md)).

Two concerns shape how a file can be played:

- Its place in the conversation. A file played straight into the loudspeaker would talk over Claude's voice, ignore the speaker's interruptions and fight the hold music, rules that turn taking already settles for the sentences of a reply.
- What Claude may name. The path comes from Claude, after a transcription that may be wrong, and the bridge reads any file the user can read. Played to the speaker, a wrong file is at worst noise; a file that is not audio, or one of an hour, must not be read to its end before it plays.

## Decision

The bridge's `voice` server gets a fourth tool, `play`, with an absolute `path` and an optional `label`, a few words said before the file. The bridge allows it without asking, like the others, since it only speaks.

The bridge reads only a file the clips' audio source of `[clips.source]` accepts: the `folder` adapter takes a resolved path, links followed, inside one of the `directories` of its table, with an audio suffix. When Claude calls the tool, the source looks the file up and FFmpeg decodes its first sound, in a thread, so a refusal answers the call with its reason and Claude can fix it; the tool's description names the folders, and the instructions tell Claude to have a file copied into one of them first. The file has no bound on its size or length: it is decoded as it plays, a short lead ahead of what is heard, never whole.

An accepted file becomes a `Recording` in turn taking, carrying its path, queued with the sentences: the label's sentences, then the recording. Its voice is the recording itself, so the shell skips the speech server for it, and the rules of a sentence hold for it, as the scenarios of `tests/features/conversation/domain/turn_taking.feature` set out.

Decoding lives in the shared audio package, `aican-audio`, which the clips, the hold music and the players use.

## Consequences

- One mechanism plays Claude's voice and its files: no second path into the loudspeaker to keep in step with interruptions and the hold music.
- A file outside the folders, linked from them or reached with `..`, is refused, and so is anything FFmpeg cannot decode: the bridge never plays another file the user can read. The suffix list keeps out most videos, whose sound FFmpeg would otherwise decode.
- A clip of an hour plays as well as one of a second: only the lead ahead of what is heard is held in memory.
- A file that turns out unreadable past its first sound is cut where it fails, after the call has answered.

## Alternatives considered

- **Any path the user can read**: simplest, but a confused agent or a misheard name could play, or probe the existence of, any file; refusing outside the chosen folders costs only a copy.
- **Writing the file straight to the loudspeaker**: it would overlap Claude's voice and escape interruptions, the rules [ADR-012](ADR-012-words-wait-for-the-speakers-silence-before-reaching-claude.md) and the turn taking scenarios hold.
- **Checking nothing before the recording's turn comes**: the call would return before the file was checked, and a refusal would only reach the log, never Claude.
- **Decoding the whole file on the call**: a refusal would be surer, but a long file would hold the call and the memory, and needed a bound on its size and length.
- **A Mumble client playing the file on its own**: a second user on the server, outside turn taking, for no gain.
