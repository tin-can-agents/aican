# Architecture

Inside the bridge, one task per stage passes events along; turn taking decides, the others carry out:

```mermaid
flowchart LR
    mumble["Mumble server"]
    subgraph bridge["Aican"]
        transport["Transport<br/>Mumble: pinned certificate,<br/>reconnection"]
        player["Player<br/>mixes its channels: the voice, an alarm, a notification, the clips, the programs' sound and the hold music,<br/>each at its gain, ducks each below the voice by its priority, keeps what was sent"]
        relay["Tools' sound<br/>tool sound adapter, whole samples, no silence"]
        processing["Input processing<br/>echo cancelled against what was played,<br/>only when the settings turn it on"]
        ears["Ears<br/>loudness, Silero VAD,<br/>Smart Turn"]
        whisper["Transcription<br/>faster-whisper"]
        stages["Text stages before the agent<br/>hallucinations, direct orders"]
        turns["Turn taking<br/>pure state machine"]
        understanding["Understanding<br/>MiniLM routes, stop"]
        assistant["Assistant<br/>ACP client, its voice MCP server"]
        board["Work board<br/>agents at work and finished"]
        replies["Text stages after the agent<br/>Markdown read as plain text, opening acknowledgement,<br/>sentences"]
        mouth["Voice<br/>speech synthesis"]
        telemetry["Telemetry<br/>OpenTelemetry"]
        recording["Recording<br/>takes split at silences,<br/>only when the settings turn it on"]
        history["History<br/>what the agent says and does,<br/>and its outputs"]
        orders["Local control<br/>D-Bus, session bus"]
    end
    agent["The agent<br/>launched over ACP"]
    voxtral["Voxtral"]
    files["traces.jsonl, metrics.jsonl, logs.jsonl<br/>by default"]
    collector["OTLP collector<br/>when an endpoint is set"]
    conversations["one JSON Lines file per conversation"]
    followers["a file or a Unix socket,<br/>when the settings name them"]
    wavs["YYYY-MM-DD/HHMMSS.mmm-heard.wav, -played.wav"]

    mumble -->|"speaker's audio"| transport -->|"frames, 48 kHz"| processing -->|"frames, the echo taken out"| ears
    player -->|"each frame sent, the reference"| processing
    ears -->|"utterance, dismissed sound"| whisper
    ears -->|"voice detected"| turns
    ears -->|"voice started, sentence ended"| player
    output["Aican outputs<br/>PipeWire, one per entry"] -->|"raw PCM, one stream per entry"| relay -->|"programs, alarm or notification channel"| player
    programs["Your programs"] -->|"Cut, Pause, Resume, Announce"| orders -->|"cut, pause and resume of the listening, notification of a known kind"| turns
    turns -->|"what a program did, in fixed sentences"| assistant
    player -->|"live channels hushed or heard again"| stages
    whisper -->|"text"| stages -->|"words, an order, or noise"| turns
    turns -->|"an order to resume, run only after a hang up"| stages -->|"resume: a new agent after a hang up"| assistant
    whisper -->|"a dismissed sound's text"| stages -->|"stop or not"| understanding
    turns -->|"forward"| understanding -->|"route, stop"| assistant <-->|"session/prompt, session/cancel,<br/>turns, child sessions, permissions"| agent
    agent -->|"reply, play, board tools<br/>MCP over ACP or HTTP"| assistant -->|"reply, recording"| replies -->|"sentences, recording"| turns
    assistant -->|"turns, agents at work"| board -->|"busy, idle, agents changed"| turns
    assistant -->|"reads for the board tool"| board
    turns -->|"synthesize"| mouth <-->|"HTTP"| voxtral
    mouth -->|"speech, length of each clip played"| turns
    turns -->|"play, announce, hold music, stop"| player -->|"each frame as it is sent"| transport -->|"bridge's audio"| mumble
    player -->|"what plays in turn paused, resumed"| turns
    turns -.->|"turns, counts"| telemetry
    transport -.->|"stalls"| telemetry
    telemetry -.->|"OTLP JSON Lines"| files
    telemetry -.->|"OTLP"| collector
    transport -.->|"frames heard, tapped before the input processing"| recording
    player -.->|"frames sent, tapped on the reference"| recording
    recording -.->|"WAV"| wavs
    assistant -->|"session/update, in order"| history -.->|"kept a few days,<br/>only when the settings turn it on"| conversations
    history -.->|"ACP messages, one per line"| followers
```

## The pipeline

Whatever its adapters, the bridge keeps one structure, its pipeline ([ADR-064](decisions/ADR-064-the-pipeline-is-the-structure-of-the-bridge.md)): the transport, the audio in, the stages before the agent, the agent, the stages after it and the audio out, which feeds the audio in back as the reference of the echo. Turn taking conducts it; side producers feed its output, and side channels cross it. `converse`, in [`voice.py`](../src/aican/entrypoints/voice.py), enters the adapters the settings choose through the factory of each port, composes these pieces in this order, then attaches the rest; it looks no adapter up by its name.

The text crosses two chains of one shape, one on each side of the agent. Before it, the words heard go through the text stages of understanding: the hallucinations of the language are dropped and the direct orders answer without the agent ([ADR-034](decisions/ADR-034-the-text-stages-before-the-agent-share-one-shape-and-none-of-them-filters-the-bridges-own-words.md)). After it, each reply is read as plain text, goes through the text stages of speaking, which today remove an opening acknowledgement the router already gave, and is cut into sentences ([ADR-084](decisions/ADR-084-the-agents-reply-goes-through-text-stages-and-the-first-removes-its-opening-acknowledgement.md)). Each chain is a fixed tuple of pure stages fed by the language pack, built in the entry points of its feature, [`understanding/text_stages.py`](../src/aican/entrypoints/understanding/text_stages.py) and [`speaking/text_stages.py`](../src/aican/entrypoints/speaking/text_stages.py).

```mermaid
flowchart LR
    subgraph pipeline["Pipeline"]
        transport["Transport"]
        audio_in["Audio in<br/>input processing"]
        before["Before the agent<br/>voice detection, end of turn, recognition,<br/>text stages: hallucinations, direct orders"]
        agent["Agent<br/>assistant port shaped like ACP"]
        replies["After the agent, on each reply<br/>text stages: Markdown, opening acknowledgement,<br/>then sentences"]
        after["After the agent, on each sentence<br/>speech synthesis and the effects of its channel"]
        audio_out["Audio out<br/>the player, its mix and its master"]
    end
    turns["Turn taking<br/>the conductor"]
    beside["Beside the agent<br/>understanding, acknowledgement, stop"]
    producers["Side producers<br/>hold and startup music, tools' sound,<br/>acknowledgements, announcements, notifications"]
    sides["Side channels<br/>telemetry, recording, history, local orders,<br/>tool watch, lifecycle of the voice"]

    transport -->|"frames heard"| audio_in -->|"frames"| before -->|"words, an order or noise"| turns
    turns -->|"prompt"| agent -->|"activity"| turns
    agent -->|"replies"| replies -->|"sentences"| turns
    turns -->|"sentences"| after -->|"voice"| audio_out -->|"each frame sent"| transport
    audio_out -->|"reference loop: what was played"| audio_in
    before -->|"words"| beside -->|"route, stop, acknowledgement"| turns
    producers -->|"channels of the mix"| audio_out
    sides -.->|"ports and events of the bus"| pipeline
```

The code is organised by ability, not by piece of the pipeline, since conversation touches every piece and control and recording cross it. Each piece maps to the features that hold it:

| Piece | Feature | Abilities and ports |
|---|---|---|
| Transport | none, a port of its own | the transport contract and its adapters |
| Audio in | hearing | `listen`: the input processing and the follow of the echo's delay |
| Before the agent | hearing, understanding, control | `listen`, `transcribe`, the text stages of understanding, `recognize_orders` |
| Beside the agent | understanding, speaking | `understand`, `acknowledge` |
| Agent | conversation | `hold_conversation` and the assistant port |
| After the agent | speaking | the text stages after the agent and the sentences for the ear, the speech synthesis port, `announce`, `play_clip` |
| Audio out | speaking | `mix`, `background`, `relay_tools` |
| Turn taking | conversation | the domain of turn taking |
| Side channels | conversation, recording, history, control | the telemetry port, `record`, `keep_history` and the agent output port, `take_orders`, `watch_tools` |

The code is split into features, on top of shared libraries; entry points only wire them together. The conversation reaches the agent through an assistant port shaped like the [Agent Client Protocol](https://agentclientprotocol.com) ([ADR-029](decisions/ADR-029-the-assistant-is-reached-through-a-port-shaped-like-acp.md)). Everything the bridge sends goes through one player, which mixes its channels as the transport pulls each frame and keeps that frame, timed, as the reference for echo cancellation ([ADR-030](decisions/ADR-030-the-transport-pulls-what-it-sends-from-one-player.md)).

```
src/aican/
  features/
    hearing/       lay what is heard against what was played and follow the delay of the echo, detect utterances, transcribe, filter hallucinations
    speaking/      sentences written for the ear, the one shape of the text stages after the agent and the stage that removes the opening acknowledgement of a reply, acknowledgements, from the router or written by a Claude model (Claude Code over stream-json), counts of tasks in progress, synthesis (OpenAI speech API, Voxtral by default) and the effects of the voice's channel, through an effect adapter (FFmpeg's atempo and acompressor), clips the agent plays, the player that mixes all the bridge sends and ducks every sound below the voice by its priority, the master that limits their sum (FFmpeg's alimiter through PyAV), the relay of that sound into the mix, taken from a tool sound adapter, in a package of its own (PipeWire's pw-record by default), the one background, the hold music by default, through a player adapter, in a package of its own, the audio source port that the clips and the background share and its adapters: a file, a folder, a live HTTP stream and a Subsonic server (httpx), with audio decoded frame by frame by FFmpeg through PyAV
    conversation/  turn taking, interruptions, turn traces and events, told to a telemetry adapter, the board of agents, the assistant port shaped like ACP
    understanding/ routes by meaning for acknowledgements and stops, through an encoder adapter, and the one shape of the text stages before the agent, which the filters of hearing and the direct orders of control take
    standby/       when the bridge sleeps and wakes
    recording/     what the bridge hears and plays, cut into takes at silences, which a recording adapter keeps; plugged in by the entry points only, when the adapter keeps something
    history/       what the agent says and does, kept one file per conversation for a few days when the settings turn it on, and followed by the outputs an agent output adapter gives
    control/       your tools: accepted or refused in the terminal before the session, the catalogue of their commands kept in their sheets, the orders said or given by your own programs, what the bridge knows of your running tools, and the service of an accepted tool. How a tool is described, called, launched, watched and presented to the agent is left to adapters, each in a package of its own
  libraries/
    rotation/      the name a [logging] section gives the daily file of the aican-rotation package
    user_unit/     a systemd user unit, installed, stopped and removed with systemctl and loginctl
    pid_file/      a PID file held with flock while its process runs, which tells a running process from a stale file
  resources/       the systemd unit of the service
  configuration/   settings (pydantic-settings), their sections, languages, default instructions, what a reloaded file changes, and the writing of transport.adapter to the file (tomlkit)
  entrypoints/     the aican command (service install, run, stop and uninstall, session start and stop, listening pause and resume, transport use and list, tools allow, deny, list, refresh, settings reload, and the commands adapters register), aican-bridge, aican-serve-tool, and the wiring of the bridge
    hearing/, understanding/, conversation/, speaking/, control/   the wiring of each feature to the adapters the settings choose
    commands/      the verbs of the aican command
```

The bridge is moving to adapters that live in packages of their own, found by name through their entry points, as [ADR-063](decisions/ADR-063-each-port-has-a-contract-package-and-adapters-are-packages-found-through-their-entry-points.md) decides. The packages sit in a uv workspace under `packages/`, each with its `src` and `tests`; the adapters move there one port at a time:

```
packages/
  aican-kernel/      the lifecycle of an adapter, its problems, and the bus of the lifecycle and settings events (anyio)
  aican-audio/       the PCM and WAV computations and the decoding of audio with PyAV, which the core and the adapters share (numpy, soxr)
  aican-assistant/             the contract of the assistant port: its protocols and messages, the key of [assistant], and the discovery of its adapters
  aican-assistant-acp/         an agent the bridge launches and reaches over ACP v1, registered as `acp`: the keys of [assistant.acp], the session reloaded at start or opened anew, its turns, its subagents' child sessions for the board, the permissions answered from the accepted tools, and the bridge's own MCP server served over ACP, or over HTTP on the loopback address with a token per session, with the reminder of a text or a background work's end left unsaid (the ACP and MCP SDKs, uvicorn)
  aican-transport/   the contract of the transport port: its protocols, frames, capabilities, the keys of [transport], and the discovery of its adapters
  aican-testing/     the fake loopback transport, the fake ACP agent and the conformance suites every adapter runs (pytest, pydantic)
  aican-tool-sound/            the contract of the tools' sound port: its protocols, the keys of [tool_sound], and the discovery of its adapters
  aican-tool-sound-pipewire/   the adapter that runs pw-record as an output of the bridge's own per entry, or takes the sound of an existing one
  aican-tool-sound-none/       the adapter that brings in no sound
  aican-local-control/         the contract of the local control port: its protocols, the keys of [local_control], and the discovery of its adapters
  aican-local-control-dbus/    the interface of the bridge on the session bus (dbus-fast)
  aican-local-control-none/    the adapter that takes no order
  aican-encoder/               the contract of the encoder port: its protocols, the key of [understanding], and the discovery of its adapters
  aican-encoder-onnx/          MiniLM on ONNX Runtime, downloaded from Hugging Face, registered as `onnx`
  aican-tool-call/             the contract of the tool calls port: its protocols, the key of [tool_calls], and the discovery of its adapters
  aican-tool-call-argv/        runs the fixed command line of a program, without a shell, registered as `argv`
  aican-tool-call-dbus/        carries the direct orders and the served commands on the session bus (dbus-fast), and declares the orders of MPRIS, registered as `dbus`
  aican-tool-call-mcp/         calls the tools of an MCP server on stdio (MCP SDK), registered as `mcp`
  aican-tool-description/      the contract of the tool description port: its protocols, what a source lists and says of a tool, the keys of [command_sheets], and the discovery of its adapters
  aican-tool-description-mcp/  the tools of an MCP server on stdio (MCP SDK), registered as `mcp`
  aican-tool-description-openapi/  the operations of a web service, from its OpenAPI description (FastMCP, HTTPX 2), and the MCP server that calls them, registered as `openapi`
  aican-tool-description-dbus/ what an application publishes on D-Bus, its linked descriptions (httpx) or its introspection (dbus-fast), and its launch, registered as `dbus`
  aican-tool-description-cobra/, -argcomplete/  the completion of a program built with cobra or argcomplete, registered as `cobra` and `argcomplete`
  aican-tool-launch/           the contract of the tool launch port: its protocols, the rule on targets, the key of [tool_launch], and the discovery of its adapters
  aican-tool-launch-gio/       launches an application from its desktop entry (gio launch), registered as `gio`
  aican-tool-launch-setsid/    starts the program a tool declares in a session of its own (setsid), registered as `setsid`
  aican-tool-server/           the contract of the tool server port: its protocols, the key of [tool_server], and the discovery of its adapters
  aican-tool-server-mcp/       presents the accepted commands of a tool to the assistant over MCP on stdio (MCP SDK), registered as `mcp`
  aican-tool-watch/            the contract of the tool watch port: its protocols, the key of [tool_watch], and the discovery of its adapters
  aican-tool-watch-dbus/       follows the tools on the session bus and what plays through MPRIS (dbus-fast)
  aican-grammar/               the contract of the grammar port: its protocols, its vocabulary, the key of [grammar], and the discovery of its adapters
  aican-grammar-hassil/        Home Assistant's sentences matched with hassil
  aican-speech/      the contract of the speech synthesis port: its protocols, the keys of [speech_synthesis], and the discovery of its adapters
  aican-speech-openai/  the speech synthesis adapter for servers with the OpenAI speech API, such as Voxtral: its health and its clip cache
  aican-effect/      the contract of the effect port: its protocols, the key of the effects of a channel, and the discovery of its adapters
  aican-effect-ffmpeg/  the effects of a channel, FFmpeg's filters in a chain, registered as `ffmpeg`
  aican-acknowledgement/              the contract of the acknowledgement port: its protocols, the keys of [acknowledgement] its adapters share, and the discovery of its adapters
  aican-acknowledgement-router/       the sentences of the route understood, voiced ahead in the bridge's voice, registered as `router`
  aican-acknowledgement-claude-code/  a sentence written by a Claude model through Claude Code, with a fallback behind it, registered as `claude_code`
  aican-audio-source/          the contract of the audio source port, read by the hold music and by `play`: its protocols, the tracks, the rule that matches a name and the discovery of its adapters
  aican-audio-source-file/     the adapter of one file, with the track shipped by default; -folder, -playlist, -stream, -subsonic and -none give the files of folders, the playlists M3U and PLS, a live stream, the songs of a Subsonic server and no audio
  aican-player/                the contract of the player port: its protocols, the track it plays and the discovery of its adapters
  aican-player-builtin/        the player built in, which plays in the call what FFmpeg decodes, registered as `builtin`
  aican-player-mpris/          a media player of yours driven over MPRIS on the session bus, registered as `mpris` (dbus-fast)
  aican-transport-mumble/  the Mumble transport, registered as `mumble`: pinned server certificate, reconnection, one speaker per certificate (pymumble-rev)
  aican-transport-livekit/      the LiveKit transport, registered as `livekit`: encrypted end to end, its key sealed for each paired phone under HPKE and signed by the bridge, refuses to start without one (livekit, cryptography, PyJWT)
  aican-transport-pipewire/     the adapter of this machine's microphone and speakers, through PipeWire's JACK interface
  aican-voice-detector/                    the contract of the voice detection port: its protocols, the key of [voice_activity] its adapters share, and the discovery of its adapters
  aican-voice-detector-silero/             Silero VAD on ONNX Runtime, registered as `silero`
  aican-turn-detector/                     the contract of the end of turn port: its protocols, the key of [end_of_turn] its adapters share, and the discovery of its adapters
  aican-turn-detector-smart-turn/          Pipecat's Smart Turn on ONNX Runtime, registered as `smart_turn`
  aican-turn-detector-silence/             the detector that judges nothing and leaves the silence to end a sentence, registered as `silence`
  aican-transcriber/                 the contract of the speech recognition port: its protocols, its transcript, the key of [speech_recognition] its adapters share, and the discovery of its adapters
  aican-transcriber-faster-whisper/  Whisper through faster-whisper, registered as `faster_whisper`
  aican-telemetry-sink/                the contract of the telemetry port: the reports of a turn, the key of [telemetry] and the discovery of its adapters
  aican-telemetry-sink-opentelemetry/  OpenTelemetry, written to local files or exported as the OTEL_* variables ask, registered as `opentelemetry`
  aican-recording/                     the contract of the recording port: takes, the keys of [recording] its adapters share, and the discovery of its adapters
  aican-recording-files/               one WAV file per take, a folder per day, kept for a number of days, registered as `files`
  aican-recording-none/                the recording that keeps nothing, the default, registered as `none`
  aican-agent-output/                  the contract of the agent output port: the feed an output follows, the keys of [agent_output], and the discovery of its adapters
  aican-agent-output-file/             appends what the agent says and does to a file, registered as `file`
  aican-agent-output-socket/           streams it over a Unix socket and tells an earlier conversation again, registered as `socket`
  aican-error-reporter/                the contract of the error reporting port and the discovery of its adapters
  aican-error-reporter-sentry/         the errors of the log sent to Sentry when SENTRY_DSN is set, registered as `sentry`
  aican-completion/                    reading the commands of a program from its own completion, which the cobra and argcomplete descriptions share
  aican-rotation/                      files rotated daily into gzip copies, kept a number of days (logging's TimedRotatingFileHandler), which the core's log and the telemetry share
```

Each feature holds code shared by its abilities, and each ability is a vertical slice:

```
features/<feature>/
  domain/                pure code shared by the abilities
  implementation/        adapters shared by several abilities
  abilities/<ability>/
    domain/              the ability's ports, as typing.Protocol, and its pure logic
    implementation/      the shell that carries out the domain's decisions, and the adapters only this ability uses
```

Turn taking is a pure state machine, `step(state, event) -> (state, commands)`, in [`turn_taking.py`](../src/aican/features/conversation/domain/turn_taking.py). Its rules are written as Gherkin scenarios in [`turn_taking.feature`](../tests/features/conversation/domain/turn_taking.feature), run by [pytest-bdd](https://pytest-bdd.readthedocs.io). Seven rules govern the imports:

1. Features never import each other; only the entry points assemble them.
2. An ability never imports another ability.
3. A feature's `domain` and `implementation` never import an ability.
4. A feature's `domain` imports only the standard library and the language extensions listed in `language-extensions` of `[tool.aican.architecture.imports]` of `pyproject.toml`, none today.
5. An ability's `domain` imports only what rule 4 allows, plus its feature's `domain`.
6. An ability's `implementation` imports only its own ability, its feature's `domain` and `implementation`, `aican.libraries` and outside packages.
7. Only entry points import an ability's `implementation`; a feature's `implementation` is also imported by the implementations of its abilities.

[import-linter](https://import-linter.readthedocs.io) contracts in [`pyproject.toml`](../pyproject.toml) check rules 1, 2, 3 and 7, and keep libraries below features; the allow lists of rules 4, 5 and 6 are checked by [`tests/architecture`](../tests/architecture) on the import graph built by [grimp](https://grimp.readthedocs.io). No `__init__.py` re-exports an ability: entry points import each ability's module directly. Across the packages of `packages/`, `tests/architecture` forbids each member those its role does not allow, even through another module, so the core never imports an adapter's package and finds it through its entry point.

Inside an ability's `implementation`, the module named after the ability is its shell, and the others are its adapters. Rule 6 is narrowed by [ADR-041](decisions/ADR-041-only-the-adapters-that-declare-a-tool-import-it.md): a shell imports only its domains, the pure audio computations `pcm` and `wav`, anyio and the reviewed modules of the standard library, never one that reaches disk, network or processes; each outside engine, such as faster-whisper or ONNX Runtime, is imported only by the adapters that declare it in its contract; numpy and soxr only by the `aican-audio` package and the adapters that declare them; PyAV only by the decoding and filtering of `aican-audio`; every other outside package a member declares only by the modules its own `protected` contract names; the Claude Code library only by its adapter. A model's identifiers come from the settings, and each test file is named after the source file it exercises. An exception is one line next to the rule it relaxes, and fails once it is no longer needed.

The diagram of the dependencies between these parts is drawn from the imports, never committed, so it cannot fall out of date:

```bash
uv run pydeps src/aican
```

It writes `docs/architecture.svg`.

The decisions behind this design, and the alternatives they set aside, are recorded in [`docs/decisions/`](decisions).
