# ADR-086 — Each event has a severity, and those below a minimum are dropped

**Date**: 2026-12-19
**Status**: accepted

## Context

The OpenTelemetry adapter of [ADR-018](ADR-018-traces-and-metrics-kept-in-local-files-by-default.md) writes an event, an OpenTelemetry log record, for each utterance forwarded, each acknowledgement played or chosen, and each reminder of text the agent left unsaid. Each one was emitted at `INFO`, and each one was kept, in the files or over OTLP. Three of them hold the words the person said, word for word, and the reminder holds the text the agent wrote, word for word. Every run thus kept a transcript of the person, whether or not anybody wanted one, and a collector set up for the traces received it too.

The [log data model](https://opentelemetry.io/docs/specs/otel/logs/data-model/#field-severitynumber) gives each record a `SeverityNumber`, from `TRACE` (1 to 4) through `DEBUG` (5 to 8), `INFO` (9 to 12), `WARN` (13 to 16) and `ERROR` (17 to 20) to `FATAL` (21 to 24), and a `SeverityText`. The [Logs SDK specification](https://opentelemetry.io/docs/specs/otel/logs/sdk/#loggerconfig) gives a `LoggerConfig` a `minimum_severity`: a record below it is dropped, a record of unspecified severity is not. On 2026-12-19, that part of the specification is still in development. The Python SDK the bridge locks, 1.45.3, has no such parameter; 1.46.0 adds `minimum_severity` to `_LoggerConfig`, a private class set through a private configurator, and applies it in `Logger.enabled()` only, not in `emit`. The declarative configuration package of the Python project ignores a logger's `minimum_severity` with a warning saying the Python SDK does not support it. With an OTLP endpoint, the providers are the globals that `opentelemetry-instrument` builds, out of the adapter's reach.

## Decision

- Each event has the severity its content calls for, a pure function of the adapter's domain ([ADR-043](ADR-043-the-domain-is-pure-and-tools-hold-it.md)): an event that holds the person's words word for word is a `TRACE`, one that holds the agent's text word for word a `DEBUG`. The record carries it as `severity_number`, the lowest number of its range, and `severity_text`, its short name in capitals. An event added later takes its severity in the same function.
- `minimum_severity` in `[telemetry.opentelemetry]`, one of the specification's short names in lower case, drops every event below it. Its default is `"info"`, so that no event that holds words is kept until the person asks for it. It applies with the semantics of the specification's `LoggerConfig.minimum_severity`, in the adapter, before the record is emitted, so it holds for the files and for OTLP alike.
- The setting reloads like every key of `[telemetry]`: a new telemetry is opened with it before the old one closes.
- The traces and the metrics have no severity and are never dropped: they hold durations and counts, no words.
- When the Python SDK makes `minimum_severity` public, and applies it on the globals that `opentelemetry-instrument` builds, the adapter hands the setting to it and drops its own filter.

## Consequences

- A run with the default settings keeps no word of the person and no text of the agent in the telemetry; the log, its own file, is unchanged.
- The person who wants the corpus of what was said sets `minimum_severity = "trace"`, and `"debug"` keeps the reminders without the words said. The commands of the configuration guide that read the events need it.
- The filter is code of the adapter that a future SDK makes redundant; it is one comparison of a pure function, tested and mutation-tested like the rest of the domain.
- A tool reading the files, or a collector, can filter on `severityNumber` as on any OpenTelemetry log record.

## Alternatives considered

- **The private `_LoggerConfig` of SDK 1.46.0**: the specification's mechanism, but private, in development, refused by the type checker's `reportPrivateUsage`, applied only through `Logger.enabled()`, which `emit` does not call, and unreachable on the providers `opentelemetry-instrument` builds.
- **The declarative configuration file of OpenTelemetry**: it names `minimum_severity` for a logger, but the Python implementation ignores it.
- **A filter processor in a collector**: the standard place to drop records on their way out, but the files are written without a collector ([ADR-018](ADR-018-traces-and-metrics-kept-in-local-files-by-default.md)), and the words would still leave the bridge.
- **`OTEL_LOGS_EXPORTER=none`**: standard, but all or nothing, it applies only through `opentelemetry-instrument`, and it would also drop the events that hold no words that later ones may be.
- **A setting per event**: finer, but a list to keep in step with each new event, where the severity scale of OpenTelemetry already orders them.
- **The events kept at `INFO`, and the words left out of them**: nothing to set, but the corpus of what was said, which the events exist for, could no longer be built.
