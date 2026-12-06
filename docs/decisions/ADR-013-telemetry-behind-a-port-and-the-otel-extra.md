# ADR-013 — Telemetry behind a port and the otel extra, errors through the log

**Date**: 2026-11-13
**Status**: accepted

## Context

Every analysis of a run, such as the one in #30, rebuilt each turn by hand from the timing lines of the log. [OpenTelemetry](https://opentelemetry.io/docs/languages/python/) is the open standard for traces, metrics and logs, exported over OTLP to any backend; #39 asked for one trace per turn, latency metrics and the log, optional at install and at run.

Two ways make telemetry optional in Python:

- depend on `opentelemetry-api` always: its tracer and meter do nothing until an SDK is configured, which is the usual practice of libraries and apps;
- keep every OpenTelemetry import behind an extra, with a port in the core and an adapter that does nothing by default.

On 2026-11-13, `opentelemetry-instrumentation-logging` was tried with the bridge's `dictConfig` (#40): it wraps `dictConfig`, so its handler joins the ones the bridge sets, and a record was both exported and written to the local file. The log thus needs no code.

## Decision

- Turn taking reports what happened through a `Telemetry` port of `hold_conversation`, called with each finished turn and each counted event. A pure domain, `turn_trace`, folds the timestamped events and commands of turn taking into turns: a turn runs from the end of the speaker's voice until their next words are forwarded, with a step for each transcription, the settle, the wait for Claude's first reply, each synthesis and each playback, cut at an interruption.
- The OpenTelemetry adapter, the only code that imports `opentelemetry`, creates the spans after the fact with their own start and end times, and records the durations, the counts and the audio stalls the Mumble library reports.
- The telemetry is a port with its contract in a package, `aican-telemetry-sink`, and the OpenTelemetry adapter in another, `aican-telemetry-sink-opentelemetry`, which declares what it imports and loads it only when it opens. It is the default telemetry: without an OTLP endpoint and without an exporter chosen, it writes the traces, metrics and events to local files; with an `OTEL_EXPORTER_OTLP_*ENDPOINT` variable or an `OTEL_*_EXPORTER` other than `none`, a check of its own, it exports them and writes no file. To export, the providers and exporters come from zero-code instrumentation, `opentelemetry-instrument`, which also exports the log, rather than from code in the bridge.
- The collector is each user's choice: the bridge names none. One collector can route each signal to its own tool.
- The tools keep the environment variables of their own specifications, `OTEL_*` and `SENTRY_*`, which their SDKs read, instead of sections of `config.toml` the bridge would translate: `scripts/claude-voice.sh` reads them from one file, `~/.config/aican/environment`, passes them to the bridge only, and adds the extras and `opentelemetry-instrument` they need. This follows the usual Twelve-Factor split: the application's settings in its file, deployment settings and secrets in the environment.
- An error nobody expected is logged with its traceback before the entry point exits, instead of reaching only stderr, which Claude Code reads and the log never kept.
- A frozen event loop is caught by the same module: a task re-arms `faulthandler.dump_traceback_later` several times per `hang_after`, so a loop that stops turning longer gets the stack of every thread written without being stopped, and logged at `WARNING` when it resumes. Short freezes are left to asyncio's standard debug mode, `PYTHONASYNCIODEBUG=1`, which reports every step holding the loop more than 0.1 s but slows everything, so it stays off by default.
- A crash outside Python, which raises no exception, is written by the standard library's `faulthandler` to a `.crash` file next to the log, since it needs a file descriptor and cannot go through `logging`; the next start logs that dump at `ERROR`, so it reaches the same handlers and Sentry, then empties the file.
- Errors reach Sentry through its own SDK, in a package of its own, `aican-error-reporter-sentry`, behind the error reporting port: the bridge enters every error reporter installed, in no section of its file, and each decides from the environment whether it reports; the Sentry one initializes its SDK only when `SENTRY_DSN` is set, and leaves it running until the process ends, so that the last error is sent: its logging integration turns each record at `ERROR` or above into an event. Breadcrumbs and the local variables of frames are turned off, since both would carry what the speaker said and Claude's replies.

## Consequences

- The `otel` extra holds only what the export needs; the core imports nothing of OpenTelemetry and names no vendor, in line with [ADR-005](ADR-005-features-and-abilities-on-a-hexagonal-core.md) and the study of #33.
- The adapters load their engine by its name when they open, so no exception to Ruff's `PLC0415` is needed for them.
- A turn is reported when the next words are forwarded, or when the conversation ends, so the trace of the last turn of a session killed abruptly is lost.
- The OpenTelemetry SDK is a dependency of the adapter's package, which is tested with in-memory exporters.

## Alternatives considered

- **`opentelemetry-api` always**: less code and the common practice, but a dependency of every install and a vendor's name in the core, for a feature most runs leave off.
- **Spans opened and closed live in each ability**: would spread the instrumentation over hearing, conversation and speaking, which may not import each other; the events turn taking already sees carry every timestamp needed.
- **Errors to Sentry over OTLP**: Sentry accepts OTLP, but whether an exported log record becomes an issue, grouped and alerted on like the SDK's events, was not checked.
- **Sections `[otel]` and `[sentry]` in `config.toml`**: one file for everything, but code to translate each option, a gap with each tool's documentation, and `opentelemetry-instrument` reads its variables before the bridge starts, so a section could not set them all.
- **Configuring the SDK in the bridge**: duplicates what `opentelemetry-instrument` reads from the standard `OTEL_*` variables.
