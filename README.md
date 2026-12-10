# Aican

<h2 id="about">🪧 About</h2>

Aican lets you talk to a [Claude Code](https://code.claude.com) session from your phone, hands-free and without looking at a screen. You speak in a Mumble app; the bridge transcribes what you say, hands it to Claude Code as a [channel](https://code.claude.com/docs/en/channels-reference) message, and reads Claude's replies back into your headset. Everything but the Claude model itself runs on your own machines.

For example, away from your desk:

> **You**: "Can you find out why the tests fail on my branch?"<br/>
> **Aican**, at once: "Let me check.", then hold music while an agent reads the CI logs.<br/>
> **You**: "What's running?"<br/>
> **Claude**: "One task: it reads the logs of the last run."<br/>
> **Claude**, a little later: "A fixture is missing in the new test. Shall I add it?"

> [!NOTE]
> Aican is an early project: it is not published on PyPI yet, and it is not easy to install. It runs from a clone, on Linux with an NVIDIA GPU of about 14 GB, beside a Mumble server and Claude Code. The [contributing guide](CONTRIBUTING.md) walks through it.

## 📑 Table of Contents

- 🪧 [About](#about)
- ✨ [Features](#features)
- 📚 [Documentation](#documentation)
- 📦 [Repository contents](#contents)
- 🤗 [Contributing](#contributing)
- 📝 [License](#license)

<h2 id="features">✨ Features</h2>

- **A conversation by voice**: [Silero VAD](https://github.com/snakers4/silero-vad) hears when you speak, [Whisper](https://github.com/SYSTRAN/faster-whisper) transcribes you, and [Voxtral](https://huggingface.co/mistralai/Voxtral-4B-TTS-2603) speaks Claude's replies sentence by sentence.
- **Interruptions**: speaking over Claude cuts its voice, and "stop" also stops its work.
- **An answer at once**: a short acknowledgement as soon as you have spoken, then hold music while Claude works.
- **Work in the background**: Claude hands every task to background agents, so you keep talking, and tells you what runs when you ask.
- **Your tools by voice**: Claude plays audio files, and an order such as "pause VLC" reaches an application on D-Bus once you have accepted it in the terminal. The bridge runs by itself only the direct commands: by default play, pause, play/pause, stop, next, previous and the volume of a media player; a tool's `direct` declares another, such as quit, and its `not_direct` removes a default, as [Direct orders](docs/configuration.md#direct-orders) says. Anything else goes to Claude.
- **Your own programs**: a timer or a task can cut the bridge off or have it say a notification, and the sound of your programs comes into the call.
- **Other agents, as a trial**: the bridge can launch an agent itself over the [Agent Client Protocol](https://agentclientprotocol.com) and serve it its voice tools over MCP, on the ACP connection to an agent that takes MCP servers there, such as Claude Code's and Codex's ACP adapters, else on a local HTTP server protected by a token, such as for Gemini CLI or OpenCode, as [An agent over ACP](docs/configuration.md#an-agent-over-acp-as-a-trial) says.

<h2 id="documentation">📚 Documentation</h2>

- [How it works](docs/how-it-works.md): the path of a voice turn, with its diagrams
- [Requirements and install](docs/install.md)
- [Configuration](docs/configuration.md): the settings, the tools you authorize, the log, the telemetry and the languages
- [Run](docs/run.md): start a voice session and stop it
- [Diagnose](docs/diagnose.md): symptoms and the log lines that explain them
- [Architecture](docs/architecture.md): the tasks inside the bridge and the pipeline
- [Develop](docs/develop.md): the checks and the merging of a pull request
- [Limits](docs/limits.md): what the bridge does not do yet
- [Decisions](docs/decisions): the architecture decisions and the alternatives they set aside

<h2 id="contents">📦 Repository contents</h2>

- [src](src): the bridge, its features, entry points and configuration, with a [language pack](src/aican/configuration/languages) per language
- [packages](packages): the contract of each port and its adapters, each a package of its own
- [tests](tests): the tests, mirroring the sources, and the rules of the architecture
- [scripts](scripts): the launcher `claude-voice.sh` and the scripts of the checks
- [interfaces](interfaces): the D-Bus interface your programs drive the bridge through
- [config.example.toml](config.example.toml): the starting point of your configuration
- [docs](docs): the documentation and the decisions

<h2 id="contributing">🤗 Contributing</h2>

The [contributing guide](CONTRIBUTING.md) explains how to set up the project, test it and propose a change, [SECURITY.md](SECURITY.md) how to report a vulnerability privately, and [AGENTS.md](AGENTS.md) the rules of the code.

<h2 id="license">📝 License</h2>

[MIT](LICENSE). Voxtral, the speech model, has its own licence, which [forbids commercial use](docs/limits.md).

The package ships `LICENSE-THIRD-PARTY.txt`, the name, version, licence and notices of every package it depends on, and the licence of the models it downloads. `scripts/third-party-notices.sh` writes it, and it is attached as the `third-party-notices` artifact of every run of the Checks workflow.

Default hold music: “A cup of tea” by TAD, CC0, https://opengameart.org/content/lofi-compilation
