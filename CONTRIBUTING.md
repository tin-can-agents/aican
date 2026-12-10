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
- [gitleaks](https://github.com/gitleaks/gitleaks#installing): the commit hook runs it and refuses the commit without it
- The system packages the tests need, which each member declares in `[tool.aican.tests]` of its `pyproject.toml`: `scripts/system-packages.sh` installs them with apt once the repository is cloned
- [ShellCheck](https://www.shellcheck.net/), recommended so that the commit hook also checks the workflows' `run:` blocks; without it, only CI does. On Debian and Ubuntu:

  ```bash
  sudo apt install shellcheck
  ```

To talk to Claude Code for real, also:

- An NVIDIA GPU able to hold Voxtral and Whisper together, about 14 GB of video memory, and about 25 GB of disk for Voxtral's environment and model, the CUDA libraries and Whisper
- A systemd user session, which runs Voxtral, and [jq](https://jqlang.org/), which the launcher uses
- [Claude Code](https://code.claude.com), logged in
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

uv refuses package versions published less than ten days ago (`exclude-newer` in `pyproject.toml`). The script installs with apt the system packages the core and every member declare for their tests, then runs the commands they declare in `prepare` to set the system up; `scripts/system-packages.sh .` only lists the packages.

### 3. Install the git hooks

```bash
uv tool install prek==<version>
prek install
```

They check each commit, each commit message and each push. The test suite and the environments of the packages run in the CI only.

The first command installs prek once as a global tool, at the version locked in `uv.lock`: replace `<version>` with the `minimum_prek_version` of `.pre-commit-config.yaml`, which holds the same version. Run the second once, from the main checkout, never from a short-lived worktree: every worktree shares the hooks of `.git/hooks/`, and each hook keeps the absolute path of the `prek` that installed it. The global `prek` needs no venv and works in every worktree, whereas a `uv run prek install` from a worktree would point the hooks at a venv that disappears with it, and they would fail with `prek: not found`.

`~/.local/bin` must be on the `PATH`, because some hooks run their tool through `uv run`. The global version follows `uv.lock`: `minimum_prek_version` in `.pre-commit-config.yaml` holds the same version, and prek refuses to run when the global one is older. After each upgrade of prek, run `uv tool install --force prek==<version>` with the new version ([ADR-008](docs/decisions/ADR-008-dev-tools-from-uv-and-official-hooks-pinned-with-their-version.md)).

### 4. Check that everything passes

```bash
uv run prek run --all-files
uv run pytest -n 4
```

The first command runs the commit checks over every file, the second the whole test suite across four workers, with 100 % branch coverage. Neither needs a GPU, a Mumble server or Claude Code.

<h2 id="run">🎙️ Run the bridge on your machine</h2>

### 1. Add the CUDA libraries

```bash
uv sync --extra cuda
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

In `~/.config/aican/config.toml`, set `language`, then the `host`, `password`, `username` and `server_certificate` of `[transport.mumble]`. Export the server's certificate, which the bridge pins, to that path:

```bash
openssl s_client -connect voice.example.org:64738 </dev/null 2>/dev/null \
  | openssl x509 -outform PEM > ~/.config/aican/server.pem
```

### 4. Start a voice session

From the folder you want Claude Code to work in:

```bash
~/path/to/aican/scripts/claude-voice.sh
```

Claude Code shows a warning about development channels at every start: choose *I am using this for local development*. Connect your phone's Mumble app to the server, in the channel where the bridge's user appears: once the voice is ready, about two minutes at the first start, the bridge greets you.

### 5. Listen to you only

With `transport.listened` empty, the bridge listens to everyone on the server and warns at start. Put the hash of your phone's certificate there, as [The speaker's certificate](docs/configuration.md#the-speakers-certificate) explains.

[Run](docs/run.md) tells the rest of a session, [Configuration](docs/configuration.md) every other setting, and [Diagnose](docs/diagnose.md) what to look for when something stays silent.

<h2 id="commands">🛠️ Available commands</h2>

| Command | Role |
| --- | --- |
| `uv run prek run --all-files` | Runs the commit checks over every file: Ruff, basedpyright, the architecture rules, the spelling and the hygiene of the files |
| `uv run prek run --all-files --hook-stage pre-push` | Runs every check of a push: the commit checks and uv audit |
| `scripts/package-environments.sh packages/aican-audio/` | Runs one package alone in its own environment, with its deptry, its tests and the licences; with several folders, each in turn, naming at the end every one that failed; without a folder, every package and the whole workspace, as the CI does in lots |
| `uv run pytest -n 4` | Runs the whole test suite across four workers, with its coverage, as the CI does |
| `uv run pytest tests/features/conversation --no-cov` | Runs only the tests concerned while working |
| `uv run mutmut run` | Injects faults into the domains of the core to check that the tests catch them |
| `scripts/settings-doc.sh settings.md` | Writes the documentation of every setting |
| `scripts/third-party-notices.sh` | Writes `LICENSE-THIRD-PARTY.txt`, the licences and notices of the packages the bridge depends on and of the models it downloads, which the package ships |
| `uv run pydeps src/aican` | Draws the dependencies between features and libraries in `docs/architecture.svg`, with [Graphviz](https://graphviz.org/) |

The Ruff, final newline and trailing whitespace hooks fix what they can: review the diff afterwards.

<h2 id="propose-a-change">🤝 Propose a change</h2>

[Develop](docs/develop.md) explains how to open an issue, propose a change, justify a rule change and get a pull request merged. [`AGENTS.md`](AGENTS.md) lists the rules the code and the tests follow, for people as much as for coding agents, and the [ADRs](docs/decisions) explain why the project is built the way it is.

To report a vulnerability, do not open an issue: follow the [security policy](SECURITY.md).
