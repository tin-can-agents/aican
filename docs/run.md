# Run

From the folder you want Claude Code to work in:

```bash
~/path/to/aican/scripts/claude-voice.sh
```

The launcher runs the bridge inside a Claude Code session, which the config names with `adapter = "claude_code"` in `[assistant]`: the default assistant is `acp`, which [launches its agent itself](configuration.md#an-agent-over-acp-as-a-trial).

The launcher first asks in the terminal about each declared tool neither accepted nor refused, as [Authorize your tools](configuration.md#authorize-your-tools) says. It then starts Claude Code at once, so that the confirmation below comes within seconds ([ADR-060](decisions/ADR-060-claude-code-starts-at-once-and-the-bridge-takes-nothing-heard-until-the-voice-is-ready.md)). The speech adapter, when it opens in the bridge, starts Voxtral in the background when its health does not answer, which takes about two minutes ([ADR-062](decisions/ADR-062-voxtral-starts-offline-from-a-locked-environment-and-its-unit-fails-when-it-dies.md)). Until Voxtral answers, the bridge takes nothing it hears: it plays the notice that the voice is starting, « Lancement du synthétiseur vocal en cours. », recorded at an earlier start, then the music of `hold_music.startup_source` if set; once Voxtral answers, it says « Prêt à démarrer. » and greets you. A first start, or a new voice, has no recording yet: only the startup music plays. A Voxtral at the address of another machine is neither started nor stopped. The launcher starts Claude Code with the `voice` channel, the MCP servers of the accepted tools and the hooks. `aican-assistant-launch` reads the config at launch and hands the assistant's section, the accepted tools, the refusals in the configured language and the log file to `aican-claude-settings`, from the Claude Code adapter's package, which registers the hooks with the socket and the stop flag of `[assistant.claude_code]`, along with the models of `assistant.claude_code.model` and `assistant.claude_code.subagent_model` when they are set, and the allow rules of the accepted tools: the hooks never read the config themselves, so that editing it under a running session cannot break them, and a change of these settings reaches them at the next launch. Arguments go to Claude Code, so `--resume <session>` works.

1. **Accept the warning.** Claude Code shows a full-screen warning about development channels at every start: choose *I am using this for local development*. Below the banner, `Channels (experimental) messages from server:voice` confirms the channel is registered.
2. **Connect from the phone.** Once Whisper is loaded, the bridge's user appears in the channel; once Voxtral answers, you hear « Prêt à démarrer. » if it was loading, then the greeting, one of the presence acknowledgements such as « Je suis là. ». What you say before is dropped: say it again after the greeting.
3. **Optionally, turn on Remote Control** with `/remote-control`. The voice does not need it, but it lets you see the session and answer permission prompts from the Claude app; without it, Claude waits silently when it needs a permission.

While it runs:

- Wear headphones: otherwise the microphone hears Claude, and its voice cuts itself off each time it comes back. The bridge drops these words rather than sending them to Claude, but the reply still stops and then resumes its sentence from the start.
- Keep the machine awake; a laptop closing its lid goes to sleep.
- Run one voice session at a time: two bridges with the same name on the server push each other off.

To stop, leave Claude Code with `/exit`, or say goodbye. The speech adapter stops the Voxtral it started, so that the GPU is free again; the next session loads it again ([ADR-060](decisions/ADR-060-claude-code-starts-at-once-and-the-bridge-takes-nothing-heard-until-the-voice-is-ready.md)). A Voxtral you started yourself keeps running. `[speech_synthesis.openai] launch = false` has the bridge start and stop nothing; a `url` elsewhere than `127.0.0.1:8123` on this machine does so by itself ([ADR-062](decisions/ADR-062-voxtral-starts-offline-from-a-locked-environment-and-its-unit-fails-when-it-dies.md)).

`packages/aican-speech-openai/src/aican_speech_openai/resources/voxtral.sh` takes `install`, `start`, `stop`, `release`, which stops only a Voxtral the bridge started, `status` and `logs`; it runs Voxtral with [vLLM](https://docs.vllm.ai) as a systemd user unit, which is active only once Voxtral's health answers, so `start` returns when the voice is ready, fails as soon as vLLM's process ends before, or fails after ten minutes, and `start --no-block`, which the speech adapter uses, returns at once.
