# ADR-076 — Voxtral starts offline from a locked environment, and its unit fails when it dies

**Date**: 2026-12-06
**Status**: proposed, amends [ADR-042](ADR-042-the-launcher-waits-for-the-voice-before-starting-the-bridge.md) and [ADR-074](ADR-074-claude-code-starts-at-once-and-the-bridge-takes-nothing-heard-until-the-voice-is-ready.md): the unit's wait for the health stops as soon as vLLM's process ends, and Voxtral starts from a locked environment without the network

## Context

On 2026-12-06, a voice session started at 10:07:01 and never got a voice. `scripts/voxtral.sh` ran `uv run --no-project --python 3.12 --with "vllm==0.32.0" --with "vllm-omni==0.32.0" --with "mistral-common[audio]"`: an environment with no lock, which uv resolves again at each launch, asking pypi.org once its cache of the index, ten minutes, has expired. The machine had just woken from sleep, a WireGuard tunnel had come up with it and taken the DNS, and uv failed at 10:07:48: `Request failed after 3 retries in 47.1s`, `Failed to fetch: https://pypi.org/simple/vllm/`. The packages were all in uv's cache: the session of 09:46 had used them.

The unit then waited ten more minutes. Its `ExecStartPost` of [ADR-042](ADR-042-the-launcher-waits-for-the-voice-before-starting-the-bridge.md) runs `curl --retry-connrefused --retry-all-errors` against `/health` for up to `TimeoutStartSec`, and systemd does not end a start job whose main process exits while a `ExecStartPost` still runs: the journal logs `Main process exited, code=exited, status=2` at 10:07:48 and `start-post operation timed out` at 10:17:01. Meanwhile the bridge played its startup music, as [ADR-074](ADR-074-claude-code-starts-at-once-and-the-bridge-takes-nothing-heard-until-the-voice-is-ready.md) says, and nothing told the speaker that the voice would never come.

An analysis of the same morning measured that `UV_OFFLINE=1` starts the same command from the cache in 2.8 s, and that the model also needs `HF_HUB_OFFLINE=1`: without it, the Hugging Face hub is asked for the model's files at each start.

## Decision

Marc decided on 2026-12-06 that the start of Voxtral must not depend on the network, in two steps.

**Now, in the core, where the script is:**

- **The environment is locked.** `scripts/voxtral/` is a project of its own, with no package: its `pyproject.toml` pins `vllm`, `vllm-omni` and `mistral-common[audio]` to exact versions, and `requires-python` to 3.12, which vLLM 0.32.0 needs; its `uv.lock`, committed, pins every other package with its hashes. The lock reproduces the environment that served the sessions of 2026-12-06, with the same versions but for `protobuf` 7.36.1 where the unlocked resolution had taken 7.36.2.
- **The start is offline.** The unit runs `uv run --project scripts/voxtral --frozen --offline vllm serve …`, with `HF_HUB_OFFLINE=1`: uv neither resolves nor checks the index, and installs from its cache only; the hub reads the model from its cache only. A missing package or model fails at once, with the name of what is missing, instead of waiting for the network.
- **vLLM is given the model's folder, not its name.** Given `mistralai/Voxtral-4B-TTS-2603` with `HF_HUB_OFFLINE=1`, vLLM-Omni failed: `did not resolve to a registered Omni pipeline`. It reads the model's configuration without `--config-format`, so vLLM guesses the format by listing the repository's files through the hub's API, which offline returns nothing, and the Mistral format, `params.json` and `consolidated.safetensors`, goes unrecognised. `start` therefore first asks `hf download --quiet` for the model, offline, which prints the folder of its snapshot in the Hugging Face cache without downloading anything, and runs `vllm serve <folder> --served-model-name mistralai/Voxtral-4B-TTS-2603`: vLLM finds `params.json` in the folder and the clients keep asking for the model by its name. `--config-format mistral` is not needed with the folder: vLLM-Omni started without it. A model missing from the cache makes `start` fail before the unit exists, with a message that says to run `install`.
- **The network is used once, on purpose.** `scripts/voxtral.sh install` runs `uv sync --frozen` on the project and `hf download` for the model, with the network. It is run once after the installation, and again when an update of Aican changes the lock.
- **The unit fails as soon as vLLM's process ends.** `ExecStartPost` becomes a loop of `sh` that asks `/health` once a second, with `curl --max-time 2`, while `kill -0 $MAINPID` says the main process lives, and fails when it no longer does; `TimeoutStartSec`, ten minutes, still bounds a process that lives and never answers. systemd sets `$MAINPID` for the control processes of a service; this was checked with throwaway units of `systemd-run --user`: a server that answers after four seconds makes the unit active; a main process that exits after two, then six seconds fails the start job at that moment instead of at the timeout, where the command of ADR-042 waited for the whole budget; a process that lives without answering fails at the timeout.
- **The lock is checked.** A commit hook and the `files` job of the CI run `uv lock --check --project scripts/voxtral`, and validate the project's `pyproject.toml` as they do the root's.
- **The lock is updated on purpose.** Renovate reads the `pyproject.toml` and the `uv.lock` of the folder like the root's once it is installed on the organisation (#270); until then, an update is a pull request that changes the versions and runs `uv lock`. The user manages nothing: an update of Aican brings its lock, and `install` fetches it.

**Later, with the adapters of #242:** the start of Voxtral and its lock belong to the Voxtral adapter, a package of its own with its own dependencies, found through an entry point as the decisions of 2026-12-05 on #242 say. The core knows only the port of speech synthesis; someone who picks another adapter never installs vLLM. Today the script lives in the core's `scripts`, which contradicts these decisions; it moves with the adapter.

## Consequences

- A start no longer depends on PyPI, the DNS or a VPN, once `install` has run: a VPN that takes the DNS, a network that is down or slow, or a PyPI incident no longer stop the voice.
- A vLLM that cannot start fails its unit within seconds, and `scripts/voxtral.sh logs` says why, instead of ten minutes of silence. The bridge still says nothing of it: it keeps playing its startup music, as ADR-074 says.
- The versions of the voice change only through a commit, reviewed and checked, instead of at the first launch after an upstream release.
- Installing takes one more command, `scripts/voxtral.sh install`, and an update that changes the lock needs it again; without it, the start fails at once and its log names the missing package.
- `uv audit` is not run on this lock: it finds three known vulnerabilities in packages that vLLM 0.32.0 constrains, `accelerate` 1.12.0, with no fixed version, and `setuptools` 80.10.2, fixed in later majors. Checking it in CI would need a decision on these exceptions.
- The environment lives in `scripts/voxtral/.venv`, ignored by git like the root's.
- The ten-day delay of `exclude-newer` that the root's `pyproject.toml` sets is not set here: with it, the lock resolved older versions of about thirty packages than those that ran on 2026-12-06, a set never tried with vLLM. Renovate's `minimumReleaseAge` of ten days still applies to the updates it proposes.

## Alternatives considered

- **`UV_OFFLINE=1` on the same `--with` command.** It starts in 2.8 s from the cache, but without a lock: the versions are those the cache happens to hold, uv's cache can be cleaned, and a new machine resolves whatever PyPI serves that day.
- **`uv run --frozen` without `--offline`.** With a lock and an environment in step, uv does not ask the network either, but a missing package would be fetched at start time, which brings back the dependency on the network the incident showed.
- **A `requirements.txt` with hashes, from `uv pip compile`.** It locks as well, but `uv.lock` is the format the repository and Renovate already use for the root.
- **vLLM's container image.** It pins everything too, but it adds a container runtime with GPU access to the requirements, and the systemd user unit of ADR-042 would have to drive it.
- **Removing `--retry-all-errors` only.** curl would still retry refused connections, which is what a dead server gives, until `--retry-max-time`.
- **A readiness notification of systemd.** vLLM does not send `sd_notify`, as ADR-042 found.
- **`Restart=on-failure`.** It would restart a vLLM that crashed, but restarting a start that fails for a missing package or model only repeats the failure; it is left to study with the follow-ups below.

## Follow-ups

These are tracked on #282, not decided here: the bridge saying on the voice channel that Voxtral failed to start, with its own ADR; a check before the start that the caches hold the environment and the model and that the GPU has about 10 GB free; and `Restart=on-failure` for a vLLM that dies during a session.
