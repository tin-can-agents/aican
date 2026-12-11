# ADR-062 — Voxtral starts offline from a locked environment, and its unit fails when it dies

**Date**: 2026-12-06, amended 2026-12-10 and 2026-12-11
**Status**: proposed; amended on 2026-12-07 (#332): the script and its lock moved into the folder of the Voxtral adapter, which starts and stops the server itself; amended on 2026-12-08 (#397): the script and its locked project ship in the resources of the adapter's module, and the environment lives in the user's data folder; amends [ADR-033](ADR-033-the-voice-server-is-ready-when-its-health-answers-and-a-lost-voice-is-said.md) and [ADR-060](ADR-060-the-agent-starts-at-once-and-the-bridge-takes-nothing-heard-until-the-voice-is-ready.md): the unit's wait for the health stops as soon as vLLM's process ends, and Voxtral starts from a locked environment without the network

## Context

On 2026-12-06, a voice session never got a voice. `scripts/voxtral.sh` ran vLLM through `uv run --no-project --with …`: an environment with no lock, which uv resolves again at each launch, asking pypi.org once its cache of the index has expired. The machine had just woken from sleep, a WireGuard tunnel had come up with it and taken the DNS, and uv failed to fetch the index, although the packages were all in uv's cache from the session before.

The unit then waited until its start timed out. Its `ExecStartPost` of [ADR-033](ADR-033-the-voice-server-is-ready-when-its-health-answers-and-a-lost-voice-is-said.md) retries `/health` for up to `TimeoutStartSec`, and systemd does not end a start job whose main process exits while a `ExecStartPost` still runs. Meanwhile the bridge played its startup music, as [ADR-060](ADR-060-the-agent-starts-at-once-and-the-bridge-takes-nothing-heard-until-the-voice-is-ready.md) says, and nothing told the speaker that the voice would never come.

An analysis of the same morning found that uv offline starts the same command from the cache within seconds, and that the Hugging Face hub, unless told it is offline too, is asked for the model's files at each start.

## Decision

Marc decided on 2026-12-06 that the start of Voxtral must not depend on the network, in two steps.

**The start and its lock belong to the Voxtral adapter** (#332), since the core knows only the port of speech synthesis ([ADR-027](ADR-027-every-brick-of-the-voice-chain-is-swappable-behind-a-port.md)): they are in `resources/` of the module of `aican-speech-openai`, the client of Voxtral, and ship in its wheel; the adapter finds the script through `importlib.resources`, so an installed package launches the server as a clone does. The server is a locked project of its own, outside the workspace: installing the bridge or the client never installs vLLM, which only `voxtral.sh install` fetches.

**The adapter starts and stops its server** (#332), decided by Marc on 2026-12-07, so that nothing outside the adapter knows the engine:

- **A setting of the adapter's table, `launch`,** says whether the server is to be started here or runs apart. Unset, it follows the `url`: true for the address the script serves on this machine, false for any other, which starts nothing.
- **Opening the adapter does not wait.** When `launch` holds and the health does not answer at that moment, the script queues the transient user unit of [ADR-033](ADR-033-the-voice-server-is-ready-when-its-health-answers-and-a-lost-voice-is-said.md) without waiting for it; the readiness the adapter publishes says when the voice answers. A script that fails is published as a problem.
- **The unit says who started it.** The adapter has the unit described as started by Aican, and releases it only when it carries that description: a server started by hand or by anything else is used and never stopped. The mark stays with the unit, so a server a killed bridge left behind is taken back by the next bridge that launches one, and released at its end.
- **The server sleeps with the bridge** (#414), which closes the adapter, and so releases the server, once nobody is there, and opens it again when it wakes.
- **The server is released by the last instance that uses it.** The adapter counts the instances open on that address in the process, whatever their `launch`: a rebuilt instance on the same server keeps it, and a reload to another server releases it only once the old instance leaves, after the switch.
- **A termination closes the adapters.** A SIGTERM, from whoever stops the bridge, killed it before it closed anything, so a Voxtral it started stayed up. The bridge now takes SIGTERM as the end of what it serves, and goes on closing. Measured on 2026-12-07 through `uv run`: the release ran 3 times out of 3 with it, never without it.

**How it starts:**

- **The environment is locked.** `packages/aican-speech-openai/src/aican_speech_openai/resources/` is a project of its own, with no package: its `pyproject.toml` pins vLLM and what it serves the voice with, and its `uv.lock`, committed, pins every other package with its hashes. The lock reproduces the environment that served the sessions of 2026-12-06.
- **The start is offline.** The unit runs vLLM from the locked project with uv frozen and offline, and the Hugging Face hub offline: uv neither resolves nor checks the index, and installs from its cache only; the hub reads the model from its cache only. A missing package or model fails at once instead of waiting for the network.
- **vLLM is given the model's folder, not its name.** Offline, vLLM guesses the format of a model given by name by listing its repository's files through the hub's API, which returns nothing, so the Mistral format goes unrecognised. `start` therefore asks the hub, offline, for the folder of the model in its cache, serves that folder, and keeps the model's name for the clients. A model missing from the cache makes `start` fail before the unit exists.
- **The environment lives with the user's data.** `voxtral.sh` sets `UV_PROJECT_ENVIRONMENT` to `$XDG_DATA_HOME/aican/voxtral`, `~/.local/share/aican/voxtral` by default, for `install`, for the offline lookup of the model and for the unit, since the folder of an installed package may not be the user's to write and each update of the package replaces it.
- **The network is used once, on purpose.** An `install` command of `voxtral.sh` syncs the locked environment and downloads the model, with the network, once after the installation and again when an update of Aican changes the lock.
- **The unit fails as soon as vLLM's process ends.** `ExecStartPost` asks `/health` only while `$MAINPID`, which systemd sets for the control processes of a service, still lives, and fails when it no longer does; `TimeoutStartSec` still bounds a process that lives and never answers. Throwaway units of `systemd-run --user` checked the three cases: a server that answers, a main process that exits, and one that lives without answering.
- **The start is checked first.** Before the unit exists, `start` fails with what to do when the environment or the model is missing from the caches, as above, or when no GPU has the free memory the model needs, as `nvidia-smi` tells; without `nvidia-smi`, nothing is checked. A unit still stopping is waited for, so that it has given its memory back.
- **A server that crashes is started again, a few times at most.** The unit has `Restart=on-failure`, with a start limit: a vLLM that crashes during a session comes back, and one that cannot start stops for good after a few quick failures, which the bridge then says (#309).
- **The lock is checked.** A commit hook and the CI check that the lock is in step with the project's `pyproject.toml`, and validate it as they do the root's.
- **The lock is updated on purpose.** Renovate reads the `pyproject.toml` and the `uv.lock` of the folder like the root's once it is installed on the organisation (#270); until then, an update is a pull request that changes the versions and runs `uv lock`. The user manages nothing: an update of Aican brings its lock, and `install` fetches it.

## Consequences

- The script and its locked project are in the wheel, with the script's executable mode, so an installed package launches the server as a clone does; a package that cannot run it says that the server could not be started, and `launch = false` suits it.
- A reload that points the adapter at a local server that does not answer yet is refused, as before, since the new voice is tried at once; the server it started is released.
- Two bridges on one machine each count their own instances, so the end of one still stops the server the other uses.
- A start no longer depends on PyPI, the DNS or a VPN, once `install` has run: a VPN that takes the DNS, a network that is down or slow, or a PyPI incident no longer stop the voice.
- A vLLM that cannot start fails its unit within seconds, and `voxtral.sh logs` says why, instead of a silence as long as the start's timeout.
- The versions of the voice change only through a commit, reviewed and checked, instead of at the first launch after an upstream release.
- Installing takes one more command, and an update that changes the lock needs it again; without it, the start fails at once.
- `uv audit` is not run on this lock: it finds known vulnerabilities in packages whose versions vLLM constrains. Checking it in CI would need a decision on these exceptions.
- The environment lives in `$XDG_DATA_HOME/aican/voxtral`, outside the repository and the installed package: an environment synced before 2026-12-08 in the package's folder is no longer used, and `voxtral.sh install` must run once more.
- The delay of `exclude-newer` that the root's `pyproject.toml` sets is not set here: with it, the lock resolved older versions of many packages than those that ran on 2026-12-06, a set never tried with vLLM. Renovate's `minimumReleaseAge` still applies to the updates it proposes.

## Alternatives considered

- **The launcher starting and stopping the server**, as first built: a script of the core would name an engine and read a setting of its adapter.
- **A process the adapter runs and supervises itself.** The user unit of systemd already starts, stops, logs and collects it.
- **A watcher that stops the unit when the bridge dies**, even by SIGKILL: one more process to keep, where the next start takes the server back.
- **A `launch` that is false unless set.** Every existing local configuration would lose its voice until edited.
- **The script and its lock left in the `scripts` of the core**, as first built: the core would hold what only one adapter needs.
- **The script and its lock in a `server` folder beside the package's sources**, as built on 2026-12-07: they did not ship in the wheel, so only a clone could launch the server.
- **The environment in the folder of the script**, as uv makes it by default: inside an installed package it is not the user's to write, and an update of the package would drop it.
- **vLLM as a dependency or an extra of the adapter's package.** The server needs another Python and packages that do not fit the bridge's, and the client would no longer be installed without it.
- **`UV_OFFLINE=1` on the same `--with` command.** It starts from the cache, but without a lock: the versions are those the cache happens to hold, uv's cache can be cleaned, and a new machine resolves whatever PyPI serves that day.
- **`uv run --frozen` without `--offline`.** With a lock and an environment in step, uv does not ask the network either, but a missing package would be fetched at start time, which brings back the dependency on the network the incident showed.
- **A `requirements.txt` with hashes, from `uv pip compile`.** It locks as well, but `uv.lock` is the format the repository and Renovate already use for the root.
- **vLLM's container image.** It pins everything too, but it adds a container runtime with GPU access to the requirements, and the systemd user unit of ADR-033 would have to drive it.
- **Removing `--retry-all-errors` only.** curl would still retry refused connections, which is what a dead server gives, until `--retry-max-time`.
- **A readiness notification of systemd.** vLLM does not send `sd_notify`, as ADR-033 found.
- **`Restart=on-failure` without a limit.** A start that fails for a missing package or model would be repeated for ever.
