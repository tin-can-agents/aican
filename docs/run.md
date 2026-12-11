# Run

Accept or refuse in the terminal each declared tool neither accepted nor refused, as [Authorize your tools](configuration.md#authorize-your-tools) says:

```bash
uv run --project ~/path/to/aican aican tools allow
```

Then, from the folder you want the agent to work in, install the bridge as a service, a systemd user unit that starts with the machine, without waiting for you to log in:

```bash
uv run --project ~/path/to/aican --all-packages --extra cuda aican service install
systemctl --user start aican
```

From then on there is nothing to launch: the bridge joins the call and launches the agent by itself. `aican service stop` stops it until the machine starts again, `systemctl --user start aican` starts it at once, and `aican service uninstall` removes it. The unit keeps the paths of the installation, of that folder and of the settings file, and the `PATH` of the terminal, where the agent's command is found: install it again when one of them changes. Voxtral and Whisper stay loaded as long as it runs.

To run the bridge in a terminal instead, until Ctrl+C:

```bash
uv run --project ~/path/to/aican --all-packages --extra cuda aican service run
```

Each package declares how the bridge must be launched for its adapter, such as under `pw-jack` for the PipeWire transport or with the CUDA libraries for Whisper, and `aican service run` applies the declarations of the adapters your settings choose ([ADR-074](decisions/ADR-074-the-bridge-is-a-service-launched-as-the-packages-of-its-adapters-declare.md)): there is nothing to set.

`--config <file>`, before `service`, points at another settings file than `~/.config/aican/config.toml`. The bridge launches the agent that `[assistant.acp]` names, such as Claude Code through `claude-agent-acp`, and reaches it over ACP, as [The agent over ACP](configuration.md#the-agent-over-acp) says. It launches it at once, so that the session does not wait for the voice ([ADR-060](decisions/ADR-060-the-agent-starts-at-once-and-the-bridge-takes-nothing-heard-until-the-voice-is-ready.md)). The speech adapter, when it opens in the bridge, starts Voxtral in the background when its health does not answer, which takes about two minutes ([ADR-062](decisions/ADR-062-voxtral-starts-offline-from-a-locked-environment-and-its-unit-fails-when-it-dies.md)). Until Voxtral answers, the bridge takes nothing it hears: it plays the notice that the voice is starting, « Lancement du synthétiseur vocal en cours. », recorded at an earlier start, then the music of `hold_music.startup_source` if set; once Voxtral answers, it says « Prêt à démarrer. » and greets you. A first start, or a new voice, has no recording yet: only the startup music plays. A Voxtral at the address of another machine is neither started nor stopped. The bridge declares to the agent the MCP servers of the accepted tools and its own `voice` server, with the voice instructions of the configured language.

1. **Connect from the phone.** Once Whisper is loaded, the bridge's user appears in the channel; once Voxtral answers, you hear « Prêt à démarrer. » if it was loading, then the greeting, one of the presence acknowledgements such as « Je suis là. ». What you say before is dropped: say it again after the greeting.
2. **Talk.** The bridge answers the agent's permission requests itself, from the tools you accepted, and says when it refuses one; nothing is granted by voice.

While it runs:

- Wear headphones: otherwise the microphone hears the agent's voice, which cuts itself off each time it comes back. The bridge drops these words rather than sending them to the agent, but the reply still stops and then resumes its sentence from the start.
- Keep the machine awake; a laptop closing its lid goes to sleep.
- A tool you declared and neither accepted nor refused is named aloud after the greeting: run `aican tools allow` on the machine.
- Run one voice session at a time: two bridges with the same name on the server push each other off.

To end a conversation, say goodbye: the bridge says it, closes the agent's session and stops the agent's process ([ADR-011](decisions/ADR-011-a-goodbye-ends-the-agents-session.md)), then stays in the channel and waits, dropping what it hears. Hang up and call again, by leaving the Mumble server and coming back, or, without leaving it, run `aican service resume` on the machine: the bridge launches a new agent, for a new conversation, and greets you. With the PipeWire transport, where nobody arrives or leaves, `aican service resume` is the way back. It reaches the running bridge on the session bus, through its [local control](configuration.md#local-control), and, while an agent is on the line, only resumes a [paused listening](configuration.md#pause-the-listening).

Ctrl+C, or a SIGTERM sent to the bridge, ends it, and so does an agent that stops by itself. The next start then reloads the agent's last session from the agent's own disk, unless a goodbye closed it; work in progress when the bridge stopped is lost. The speech adapter stops the Voxtral it started, so that the GPU is free again; the next start loads it again ([ADR-060](decisions/ADR-060-the-agent-starts-at-once-and-the-bridge-takes-nothing-heard-until-the-voice-is-ready.md)). A Voxtral you started yourself keeps running. `[speech_synthesis.openai] launch = false` has the bridge start and stop nothing; a `url` elsewhere than `127.0.0.1:8123` on this machine does so by itself ([ADR-062](decisions/ADR-062-voxtral-starts-offline-from-a-locked-environment-and-its-unit-fails-when-it-dies.md)).

`packages/aican-speech-openai/src/aican_speech_openai/resources/voxtral.sh` takes `install`, `start`, `stop`, `release`, which stops only a Voxtral the bridge started, `status` and `logs`; it runs Voxtral with [vLLM](https://docs.vllm.ai) as a systemd user unit, started again three times at most in an hour when it fails, which is active only once Voxtral's health answers, so `start` returns when the voice is ready, fails as soon as vLLM's process ends before, or fails after ten minutes, and `start --no-block`, which the speech adapter uses, returns at once.
