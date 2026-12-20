# ADR-074 — The bridge is a service, launched as the packages of its adapters declare

**Date**: 2026-12-11, amended 2026-12-20
**Status**: accepted; amended on 2026-12-20: accepted, as built, and the restart delay and limit of the unit are left to the unit file

## Context

The bridge launches the agent itself, over ACP ([ADR-029](ADR-029-the-assistant-is-reached-through-a-port-shaped-like-acp.md)): nothing starts an agent before it any more, and a voice session has no agent's terminal to type in or to look at. The maintainer accepted that change of usage on 2026-12-07 (#392) and wants the bridge to be a service, which starts with the machine and launches the agent.

Starting the bridge took a wrapper per adapter, which the person had to know: a script, for the CUDA libraries of Whisper ([ADR-004](ADR-004-cuda-libraries-from-pip.md)), and `pw-jack`, for the PipeWire transport. Both must be in place before the process starts: the dynamic linker reads `LD_LIBRARY_PATH` once, so neither can be done by the adapter that needs it. A service has nobody to type them, and the core knows neither PipeWire nor CUDA.

## Decision

- **A package declares how it must be launched.** It registers a `Launch` of the kernel's `launches` module in the entry point group `aican.launches`, under `<port>.<adapter>`: a command prefix, the words put before the bridge's command, and a function giving the environment variables to set from those already set. `aican-transport-pipewire` declares the prefix `pw-jack`, and `aican-transcriber-faster-whisper` the `LD_LIBRARY_PATH` of the CUDA libraries, when they are installed.
- **ONNX Runtime is launched with its telemetry off.** Its official builds send usage events to Microsoft by default, on Linux too. The four packages that load it, `aican-voice-detector-silero`, `aican-turn-detector-smart-turn`, `aican-encoder-onnx` and `aican-transcriber-faster-whisper`, whose voice filter runs on it, declare `ORT_DISABLE_TELEMETRY=1`, the variable its [privacy notice](https://github.com/microsoft/onnxruntime/blob/main/docs/Privacy.md) documents, which must be there before it is loaded. A value the person set wins.
- **The core applies the declarations of the adapters chosen.** `aican service run` reads the settings file, loads the declarations, keeps those of the adapters the settings name, and replaces itself by the bridge: one process, which receives the signals. It names no package. The bridge keeps, in `AICAN_LAUNCHED_FROM`, the environment it was launched from, and a launch starts from that one when it is there, so that launching the bridge again never stacks the same variables twice.
- **The bridge is launched for every transport it may switch to.** A launch, such as `pw-jack`, holds for the life of the process, so a bridge launched for Mumble alone could never take PipeWire. `[transport] allowed` lists the transport adapters the bridge is launched for, the adapter chosen among them, else the file is refused; absent, it holds the adapter chosen alone. `aican service run` applies the declarations of each of them. The person names the transports they use and nothing of how each is launched.
- **The adapters do not judge their settings before the launch.** An adapter may find its own launch missing, as the PipeWire transport does without `pw-jack`, so the launch only checks the sections the core owns; the bridge, once launched, checks everything, as before.
- **The service is a systemd user unit, `aican.service`.** It ships in the `resources/` of the `aican` package and runs `aican service run`, so that a service and a terminal launch the bridge the same way. `aican service install`, run from the folder the agent works in, checks the settings, writes the unit in the user's systemd folder with the paths of the installation, that folder and the `PATH` of the terminal, where the agent's command is found, then enables it and the user's lingering, so that it starts with the machine, without a login. `aican service stop` stops it until the machine starts again; `aican service uninstall` stops it, disables it and removes the unit. Each runs `systemctl --user` and `loginctl`.
- **systemd starts again a bridge that ended**, after a delay, whatever ended it, such as an agent that stopped, and gives up after a few starts in a short time, such as on refused settings, as `aican.service` sets them. Stopping the service sends its SIGTERM to the bridge alone, which closes its agent itself.
- **The change of usage.** A voice session no longer has a terminal: nobody types into the session the bridge speaks with, nor sees it. A tool is accepted by `aican tools allow`, run by hand at any time.
- **`aican service run` is typed by a person, in a terminal, and the bridge stays an internal executable**, as [ADR-068](ADR-068-one-aican-command-built-with-click-and-rich.md) sorts the commands.

## Consequences

- Neither `pw-jack` nor a script for CUDA is typed to start the bridge any more. What starts the bridge another way, such as `opentelemetry-instrument`, goes through `scripts/as-launched.sh`, which sets the variables the installed packages declare and names none of them.
- A reload that chooses a transport outside those the bridge was launched for is refused, the running one kept, and the log says so; a change of `[transport] allowed` itself is taken at the next start of the bridge or when it next goes to sleep. A reload that chooses another adapter launched another way, for another port, takes effect at the next start of the bridge, or at its next sleep, which launches it again from the settings file.
- The declarations of a transport allowed apply even while another carries the call: `pw-jack` only changes the library that a JACK client loads, which no other transport uses.
- The service starts with the machine, asleep (#414): it holds its engines in memory only while someone talks to it.
- The unit holds paths: moving the installation, the folder of the agent or the settings file takes `aican service install` again, and so does a new `PATH`.
- `uninstall` leaves the user's lingering on, since it may keep other services running; `loginctl disable-linger` turns it off.
- A package that declares a program which is not installed stops the launch with a message naming it.

## Alternatives considered

- **`onnxruntime.disable_telemetry_events()`.** It only holds back non-essential events, and its notice says an initialization event may already have been sent.
- **A system unit.** It would start before any login too, but as root's to install, outside the user's session bus, PipeWire and Voxtral's own user unit.
- **An XDG autostart entry.** It only starts with a desktop session, which the machine of a remote voice call may not have.
- **A setting for the prefix and the variables.** The person would still have to know them, which is what the declaration removes.
- **A method of the adapter.** The core would load every adapter's package and its port's contract to ask a question only two of them answer.
- **The declarations of every transport installed.** The person could not keep a transport installed but out of use, such as one whose program is missing, from stopping the launch.
- **The loader configuration that `pipewire-jack` ships**, which makes its library the system's. It changes every program of the machine, which is not the bridge's to decide.
- **Loading PipeWire's JACK library by its path from inside the adapter.** Its path depends on the distribution, and the adapter's checks have already loaded the system's library by then.
- **The launch written in the service's unit file.** The unit would be written again at each change of adapter, and a bridge run in a terminal would not have it.
- **Applying the declarations again to the environment the bridge inherited.** `pw-jack` and the CUDA libraries both put their folders before those of `LD_LIBRARY_PATH`, which would grow at each launch.
- **The adapter starting the bridge again by itself.** The bridge would start twice, and an adapter would decide for the whole process.
