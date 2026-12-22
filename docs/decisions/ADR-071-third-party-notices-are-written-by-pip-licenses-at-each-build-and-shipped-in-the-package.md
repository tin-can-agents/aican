# ADR-071 — Third-party notices are written by pip-licenses at each build and shipped in the package

**Date**: 2026-12-10
**Status**: accepted

## Context

The package is published on PyPI under MIT ([ADR-031](ADR-031-published-on-pypi-by-trusted-publishing-with-cuda-as-an-extra.md)) and depends on projects under Apache-2.0, among them transformers, tokenizers, the Hugging Face hub, OpenTelemetry, hassil and the Home Assistant intents. Section 4 of Apache-2.0 asks whoever redistributes the work to keep its licence text and its NOTICE file, and a weak copyleft such as the LGPL of soxr asks for its notice too. The repository shipped no third-party notices: the CC BY-NC licence of the Voxtral model was only named in the README (#316).

[ADR-041](ADR-041-only-the-adapters-that-declare-a-tool-import-it.md) already checks the licences with pip-licenses, against the allow-list of `[tool.pip-licenses]`. pip-licenses also writes, for each installed distribution, its name, version and licence, and the full text of its licence and NOTICE files. On 2026-12-10 the file it writes for the whole workspace is about 800 KB, mostly the Apache-2.0 text repeated by each package, above the 500 KB that the large-file check of every commit allows. [ADR-006](ADR-006-generated-diagrams-never-committed.md) keeps any build output out of the repository.

No package tool sees a model that an adapter downloads at run time, such as Voxtral. Five dependencies ship no licence file in their wheel on 2026-12-10: Cython, ctranslate2, flatbuffers, opentelemetry-distro and tokenizers.

## Decision

- **pip-licenses writes the notices.** `scripts/third-party-notices.sh` builds the environment of the whole workspace from `uv.lock`, with every extra but `cuda`, which its package declares unchecked, without the development tools and without the members of the workspace, which are the project itself, and runs pip-licenses on it with `--from=mixed --format=plain-vertical --with-license-file --no-license-path --with-notice-file`. It runs outside the repository, so that the configuration of `[tool.pip-licenses]` leaves no package out of the notices. The script does nothing more than this call and one concatenation.
- **The models are written by hand.** `THIRD-PARTY-MODELS.txt`, committed at the root, names each model a package downloads, where it comes from and its licence, among them Voxtral under CC BY-NC 4.0. The script appends it to what pip-licenses writes.
- **Never committed.** The result, `LICENSE-THIRD-PARTY.txt`, is ignored by git. The `workspace` lot of the Checks workflow writes it on every run, after the licence check, and attaches it as the `third-party-notices` artifact; the Release workflow writes it just before `uv build`, then fails unless the sdist and the wheel hold it.
- **Shipped with the licence.** `license-files = ["LICENSE*"]` of the core takes `LICENSE` and `LICENSE-THIRD-PARTY.txt` into the sdist and into `.dist-info/licenses/` of the wheel. The glob matches `LICENSE` alone in a clone, so `uv sync` builds the core without the notices.
- **A dependency without a licence file** is listed with its name, version and licence, and `UNKNOWN` for its text: nothing is written by hand for it.
- **The `cuda` extra is left out on purpose.** Its NVIDIA libraries are proprietary, and they weigh about 1.4 GB. The package ships none of them: a person who asks for the extra downloads them from PyPI, under NVIDIA's licence. They are neither checked nor listed.

## Consequences

- The notices always match `uv.lock`: no committed file can fall behind it, and a pull request needs no step to refresh them.
- A new model downloaded by a package adds its lines to `THIRD-PARTY-MODELS.txt`; nothing checks that it does.
- A local `uv build` ships no notices unless `scripts/third-party-notices.sh` runs first; only the Release workflow publishes.
- The notices are not visible in the repository: they are read in the package, or in the artifact of any run of the Checks workflow.
- The npm packages of the Discord adapter (#285) are not covered yet.

## Alternatives considered

- **The notices committed, and CI failing when they differ from a fresh copy**, as #316 first proposed: about 800 KB of build output in the repository, against ADR-006, and an exception to the large-file check of every commit.
- **The Voxtral licence added by hand inside the generated file**: lost at each regeneration.
- **The licence texts of the five dependencies that ship none, written by hand**: a file to keep in step with each of their versions, for texts their authors do not distribute.
- **The `cuda` extra checked and listed**, with a declared list of its proprietary packages: 1.4 GB downloaded by each run of the CI, for packages the project does not distribute.
- **The model file shipped beside the notices, without concatenation**: two files for one notice.
- **licensecheck** and **liccheck**: they check licences but write no licence text. **cyclonedx-py** gathers the texts in a CycloneDX SBOM, a format for machines rather than a notices file. `uv` has no licence command yet (astral-sh/uv#8156), and its CycloneDX export holds no licence data (astral-sh/uv#21617). **REUSE** describes the repository's own files, not its dependencies. **ScanCode** scans source trees and is heavy for this need.
