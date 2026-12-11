# ADR-074 — The bridge is a service, launched as the packages of its adapters declare

**Date**: 2026-12-11
**Status**: proposed

## Context

The bridge launches the agent itself, over ACP ([ADR-029](ADR-029-the-assistant-is-reached-through-a-port-shaped-like-acp.md)): nothing starts an agent before it any more, and a voice session has no agent's terminal to type in or to look at. The maintainer accepted that change of usage on 2026-12-07 (#392) and wants the bridge to be a service, which starts with the machine and launches the agent.

Starting the bridge took a wrapper per adapter, which the person had to know: `scripts/with-cuda.sh`, for the CUDA libraries of Whisper ([ADR-004](ADR-004-cuda-libraries-from-pip.md)), and `pw-jack`, for the PipeWire transport. Both must be in place before the process starts: the dynamic linker reads `LD_LIBRARY_PATH` once, so neither can be done by the adapter that needs it. A service has nobody to type them, and the core knows neither PipeWire nor CUDA.

## Decision

- **A package declares how it must be launched.** It registers a `Launch` of the kernel's `launches` module in the entry point group `aican.launches`, under `<port>.<adapter>`: a command prefix, the words put before the bridge's command, and a function giving the environment variables to set from those already set. `aican-transport-pipewire` declares the prefix `pw-jack`, and `aican-transcriber-faster-whisper` the `LD_LIBRARY_PATH` of the CUDA libraries, when they are installed.
- **The core applies the declarations of the adapters chosen.** `aican service run` reads the settings file, loads the declarations, keeps those of the adapters the settings name, and replaces itself by the bridge: one process, which receives the signals. It names no package.
- **The adapters do not judge their settings before the launch.** An adapter may find its own launch missing, as the PipeWire transport does without `pw-jack`, so the launch only checks the sections the core owns; the bridge, once launched, checks everything, as before.
- **`aican service run` is typed by a person, in a terminal, and the bridge stays an internal executable**, as [ADR-068](ADR-068-one-aican-command-built-with-click-and-rich.md) sorts the commands.

## Consequences

- Neither `pw-jack` nor `scripts/with-cuda.sh` is typed to start the bridge any more. The script stays for what starts the bridge another way, such as `opentelemetry-instrument`.
- A reload that chooses an adapter launched another way takes effect only at the next start of the bridge.
- A package that declares a program which is not installed stops the launch with a message naming it.

## Alternatives considered

- **A setting for the prefix and the variables.** The person would still have to know them, which is what the declaration removes.
- **A method of the adapter.** The core would load every adapter's package and its port's contract to ask a question only two of them answer.
- **The launch written in the service's unit file.** The unit would be written again at each change of adapter, and a bridge run in a terminal would not have it.
- **The adapter starting the bridge again by itself.** The bridge would start twice, and an adapter would decide for the whole process.
