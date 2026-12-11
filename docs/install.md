# Requirements and install

## Requirements

- Linux with an NVIDIA GPU able to hold Voxtral and Whisper together, about 14 GB of video memory.
- [uv](https://docs.astral.sh/uv/). It brings Python 3.14 and, with the `cuda` extra, the CUDA libraries Whisper needs on the GPU.
- A Mumble server, version 1.5 or later. Voice reaches the bridge through the server's TLS connection, which [pymumble-rev](https://github.com/AidenOfficial/PyMumble) requires.
- A Mumble app on the phone, such as [Mumla](https://mumla-app.gitlab.io/) on Android.
- An agent that speaks the [Agent Client Protocol](https://agentclientprotocol.com) v1 and takes MCP servers over ACP or over HTTP, such as Claude Code through `claude-agent-acp`, which `npx` runs, logged in to Claude Code, as [The agent over ACP](configuration.md#the-agent-over-acp) shows.
- [PipeWire](https://pipewire.org/) with its `pw-record` tool, and `setpriv` from util-linux, only to bring the sound of your own programs into the call; without them, the bridge logs that the sound cannot be captured and goes on.
- [Graphviz](https://graphviz.org/), only to draw the architecture diagram.

## Install

```bash
uv sync --all-packages --extra cuda
```

The Mumble transport and the speech synthesis are packages of their own, `aican-transport-mumble` and `aican-speech-openai`, which the bridge finds by their names through their entry points ([ADR-063](decisions/ADR-063-each-port-has-a-contract-package-and-adapters-are-packages-found-through-their-entry-points.md)). `uv sync` installs them with the development group; without a clone, install them beside the bridge. So are the acknowledgements, `aican-acknowledgement-router` and `aican-acknowledgement-claude-code`. So is the assistant, `aican-assistant-acp`. The WebRTC echo canceller that [cancels the echo](configuration.md#cancel-the-echo) is one too, `aican-input-processor-livekit`, which brings LiveKit's SDK, about 30 MB, and pyroomacoustics with SciPy, about 40 MB. The audio sources of the hold music and of `play` are packages too, `aican-audio-source-file`, `-folder`, `-playlist`, `-stream`, `-subsonic` and `-none`, and so are their players, `aican-player-builtin` and `aican-player-mpris`, installed the same way: without the one a section names, the bridge refuses the file and lists the adapters installed.

`aican-transport-pipewire` talks through this machine's microphone and speakers instead, with no server nor phone, on Linux: choose it with `transport.adapter = "pipewire"`. It needs `pipewire-jack`, loaded in place of JACK's library, which `aican service run` does by itself by launching the bridge under `pw-jack`, or with the loader configuration the package ships in `/usr/share/doc/pipewire/examples/ld.so.conf.d`. The adapter opens its client with a configuration of its own, the shipped `/usr/share/pipewire/jack.conf` with two properties added, so the JACK settings of the system and of your session (`jack.conf` and `jack.conf.d` under `/etc/pipewire` and `~/.config/pipewire`) do not apply to Aican.

Left unnamed, the microphone and the speakers are the system's default ones, followed as you change them, through PipeWire's `pw-metadata` (`pipewire-bin`) and `setpriv`.

With loudspeakers, load PipeWire's [`module-echo-cancel`](https://docs.pipewire.org/page_module_echo_cancel.html) and name its source and sink in `transport.pipewire.capture` and `transport.pipewire.playback`.

`aican-transport-livekit` carries the call over a [LiveKit](https://livekit.io/) server, encrypted end to end ([ADR-078](decisions/ADR-078-livekit-carries-the-call-encrypted-end-to-end-and-nothing-in-clear.md)). It cannot be used yet: it refuses to start without a paired phone to share the key of the call with, and no phone can be paired yet. `aican transport livekit phones` will list the paired phones, and `aican transport livekit revoke <id>` revokes a lost one: the next call gives it no key.

`uv sync` installs the client of Voxtral, `aican-speech-openai`, never its server. Voxtral runs in an environment of its own, outside the workspace, locked in `packages/aican-speech-openai/src/aican_speech_openai/resources/uv.lock`, which ships in the package with its script, with vLLM 0.32.0 and Python 3.12; the environment lives in `$XDG_DATA_HOME/aican/voxtral`, `~/.local/share/aican/voxtral` by default. Install it, and download the model, about 8 GB, once, with the network:

```bash
packages/aican-speech-openai/src/aican_speech_openai/resources/voxtral.sh install
```

Voxtral then starts without the network: from the environment the lock describes, with uv offline, and from the model's folder in the Hugging Face cache, with `HF_HUB_OFFLINE=1` ([ADR-062](decisions/ADR-062-voxtral-starts-offline-from-a-locked-environment-and-its-unit-fails-when-it-dies.md)). Run `install` again after an update of Aican that changes the lock, and once after the update that moved the environment to the data folder: until then, Voxtral does not start and its log names the missing package.

The `cuda` extra of `aican-transcriber-faster-whisper` brings cuBLAS and cuDNN for CUDA 12, about a gigabyte, which `aican service run` points Whisper at, as [Run](run.md) starts the bridge ([ADR-004](decisions/ADR-004-cuda-libraries-from-pip.md)). Without it, `uv sync` installs no NVIDIA package: Whisper then runs on the CPU, or on the GPU with the CUDA libraries of the system.

The telemetry, the recording, the outputs of the agent and the error reports are packages too, which `uv sync` installs with the development group: `aican-telemetry-sink-opentelemetry`, with OpenTelemetry's SDK and its file exporter, to [keep traces and metrics on the machine](configuration.md#read-the-traces-and-metrics); `aican-recording-files` and `aican-recording-none`; `aican-agent-output-file` and `aican-agent-output-socket`, to [read what the agent says and does](configuration.md#read-what-the-agent-says-and-does); and `aican-error-reporter-sentry`, with Sentry's SDK, to [report errors](configuration.md#report-errors-to-sentry). `uv sync --extra otel` adds zero-code instrumentation and the OTLP and Prometheus exporters, to [export traces, metrics and the log](configuration.md#export-traces-metrics-and-the-log) to a collector instead, when [its variables are set](configuration.md#one-tool-per-signal).
