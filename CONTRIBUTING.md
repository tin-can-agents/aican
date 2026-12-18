# Contributing

## 📑 Table of Contents

- 📦 [Prerequisites](#prerequisites)
- 🚀 [Set up the development environment](#set-up)
- 🎙️ [Run the bridge on your machine](#run)
- 🛠️ [Available commands](#commands)
- 🤝 [Propose a change](#propose-a-change)

<h2 id="prerequisites">📦 Prerequisites</h2>

To work on the code and run the tests:

- Linux
- [Git](https://git-scm.com/)
- [uv](https://docs.astral.sh/uv/getting-started/installation/): it brings Python 3.14 and every development tool
- [mise](https://mise.jdx.dev/installing-mise.html): it brings the prek that the git hooks run, at the version of `mise.toml`
- [gitleaks](https://github.com/gitleaks/gitleaks#installing): the commit hook runs it and refuses the commit without it
- The system packages the tests need, which each member declares in `[tool.aican.tests]` of its `pyproject.toml`: `scripts/system-packages.sh` installs them with apt once the repository is cloned
- [ShellCheck](https://www.shellcheck.net/), recommended so that the commit hook also checks the workflows' `run:` blocks; without it, only CI does. On Debian and Ubuntu:

  ```bash
  sudo apt install shellcheck
  ```

To talk to an agent for real, also:

- An NVIDIA GPU able to hold Voxtral and Whisper together, about 14 GB of video memory, and about 25 GB of disk for Voxtral's environment and model, the CUDA libraries and Whisper
- A systemd user session, which runs Voxtral and the bridge
- [Claude Code](https://code.claude.com), logged in, and [Node.js](https://nodejs.org/), whose `npx` runs `claude-agent-acp`, the agent the example configuration names
- A [Mumble](https://www.mumble.info/) server, version 1.5 or later, that your phone and the machine both reach
- A Mumble app on your phone, such as [Mumla](https://mumla-app.gitlab.io/) on Android, and headphones

<h2 id="set-up">🚀 Set up the development environment</h2>

### 1. Clone the repository

```bash
git clone git@github.com:tin-can-agents/aican.git
cd aican
```

### 2. Install the dependencies

```bash
uv sync
scripts/system-packages.sh --install .
```

uv refuses package versions published less than ten days ago (`exclude-newer` in `pyproject.toml`). The script installs with apt the system packages the core and every member declare for their tests that dpkg does not list as installed, then runs the commands they declare in `prepare` to set the system up; `scripts/system-packages.sh .` only lists the packages.

### 3. Install the git hooks

```bash
mise exec -- prek install --hook-command 'mise exec -- prek'
```

They check each commit, each commit message and each push. The test suite and the environments of the packages run in the CI only.

Each hook launches prek through `mise exec`, which runs the version of `mise.toml` in the checkout or worktree of the commit, and installs it on first use. The hooks hold no path to a venv or to a version of prek: they work in every worktree, and keep working when Renovate upgrades prek in `mise.toml`, without installing them again.

`~/.local/bin` must be on the `PATH`, because some hooks run their tool through `uv run` ([ADR-008](docs/decisions/ADR-008-dev-tools-from-uv-and-official-hooks-pinned-with-their-version.md)).

### 4. Check that everything passes

```bash
uv run prek run --all-files
uv run pytest -n 4
```

The first command runs the commit checks over every file, the second the tests across four workers, with 100 % branch coverage. Neither needs a GPU, a Mumble server or an agent.

<h2 id="run">🎙️ Run the bridge on your machine</h2>

### 1. Add the CUDA libraries

```bash
uv sync --all-packages --extra cuda
```

They let Whisper run on the GPU, about a gigabyte.

### 2. Install Voxtral, the voice

```bash
packages/aican-speech-openai/src/aican_speech_openai/resources/voxtral.sh install
```

This builds Voxtral's own environment, with vLLM, and downloads its model, about 8 GB, once. The bridge then starts and stops Voxtral itself.

### 3. Configure the bridge

```bash
mkdir -p ~/.config/aican
cp config.example.toml ~/.config/aican/config.toml
chmod 600 ~/.config/aican/config.toml
```

In `~/.config/aican/config.toml`, set `language`, keep the agent of `[assistant.acp]` or name another, then the `host`, `password`, `username` and `server_certificate` of `[transport.mumble]`. Export the server's certificate, which the bridge pins, to that path:

```bash
openssl s_client -connect voice.example.org:64738 </dev/null 2>/dev/null \
  | openssl x509 -outform PEM > ~/.config/aican/server.pem
```

### 4. Start a voice session

Accept your tools in the terminal, then, from the folder you want the agent to work in, start the bridge, which launches the agent:

```bash
uv run --project ~/path/to/aican aican tools allow
uv run --project ~/path/to/aican --all-packages --extra cuda aican service run
```

`aican service install` instead of `run` makes it a service that starts with the machine, as [Run](docs/run.md) tells.

Connect your phone's Mumble app to the server, in the channel where the bridge's user appears: once the voice is ready, about two minutes at the first start, the bridge greets you.

### 5. Listen to you only

With `listened` of `[transport.mumble]` empty, the bridge listens to everyone on the server and warns at start. Put the hash of your phone's certificate there, as [The speaker's certificate](docs/configuration.md#the-speakers-certificate) explains.

[Run](docs/run.md) tells the rest of a session, [Configuration](docs/configuration.md) every other setting, and [Diagnose](docs/diagnose.md) what to look for when something stays silent.

<h2 id="commands">🛠️ Available commands</h2>

| Command | Role |
| --- | --- |
| `uv run prek run --all-files` | Runs the commit checks over every file: Ruff, basedpyright, the architecture rules, the spelling and the hygiene of the files |
| `uv run prek run --all-files --hook-stage pre-push` | Runs every check of a push: the commit checks and uv audit |
| `scripts/package-environments.sh packages/aican-audio/` | Runs one package alone in its own environment, with its deptry, its tests and the licences; with several folders, each in turn, naming at the end every one that failed; without a folder, every package and the whole workspace, as the CI does in lots |
| `uv run pytest -n 4` | Runs the tests across four workers, with their coverage, as the CI does |
| `uv run pytest -m integration --no-cov` | Runs the tests that load a real engine, which the CI runs in jobs of their own; they download the models |
| `uv run pytest -m contract --no-cov` | Runs the contract tests, on the external systems themselves, which the CI runs nightly; they need the servers the packages declare, Docker and the network |
| `uv run pytest tests/features/conversation --no-cov` | Runs only the tests concerned while working |
| `uv run mutmut run` | Injects faults into the domains of the core to check that the tests catch them |
| `scripts/settings-doc.sh settings.md` | Writes the documentation of every setting |
| `scripts/third-party-notices.sh` | Writes `LICENSE-THIRD-PARTY.txt`, the licences and notices of the packages the bridge depends on and of the models it downloads, which the package ships |
| `uv run pydeps src/aican` | Draws the dependencies between features and libraries in `docs/architecture.svg`, with [Graphviz](https://graphviz.org/) |

The Ruff, final newline and trailing whitespace hooks fix what they can: review the diff afterwards.

<h2 id="propose-a-change">🤝 Propose a change</h2>

[Develop](docs/develop.md) explains how to open an issue, propose a change, justify a rule change and get a pull request merged. [`AGENTS.md`](AGENTS.md) lists the rules the code and the tests follow, for people as much as for coding agents, and the [ADRs](docs/decisions) explain why the project is built the way it is.

To report a vulnerability, do not open an issue: follow the [security policy](SECURITY.md).
