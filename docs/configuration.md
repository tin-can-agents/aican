# Configure

The bridge reads `~/.config/aican/config.toml`; `--config` points at another file. Each step of the voice chain has its own section, which names the adapter that fills it with `adapter`; the adapter's own settings sit in a sub-section named after it, and what holds whatever the adapter stays in the step's section, such as `[transport]` with `adapter = "mumble"` and `[transport.mumble]` ([ADR-027](decisions/ADR-027-every-brick-of-the-voice-chain-is-swappable-behind-a-port.md)). Variables named `AICAN_<KEY>`, or `AICAN_<SECTION>__<KEY>` for a key inside a section, one `__` per level, such as `AICAN_TRANSPORT__MUMBLE__PASSWORD`, override the file. An unknown key, a sub-section of an adapter the step did not choose, or a missing value stops the bridge at start: every section is checked before anything starts, and the bridge lists every problem of the file at once, section by section, each with the key it is about ([ADR-027](decisions/ADR-027-every-brick-of-the-voice-chain-is-swappable-behind-a-port.md)). Start from [`config.example.toml`](../config.example.toml) and keep the file readable by you only, since it holds the server password:

```bash
mkdir -p ~/.config/aican
cp config.example.toml ~/.config/aican/config.toml
chmod 600 ~/.config/aican/config.toml
```

Every key, its default and what it does are described in the settings themselves, and the documentation is generated from the schemas they produce, one per section with the common settings of its step and those of each adapter, assembled into one document, so it cannot fall out of step with the code ([ADR-041](decisions/ADR-041-only-the-adapters-that-declare-a-tool-import-it.md)). It is never committed: write it with

```bash
scripts/settings-doc.sh settings.md
```

or download it as the `settings` artifact of any run of the Checks workflow.

## Choose when your turn ends

By default, your words reach the agent once you have kept silent for `end_of_turn.settle` ([ADR-012](decisions/ADR-012-words-wait-for-the-speakers-silence-before-reaching-claude.md)). Rules tried before it can choose another silence from what the bridge heard, such as a longer one when your sentence seems unfinished:

```toml
[end_of_turn]
adapter = "smart_turn"
settle = 2.0
combine = "first_wins"

[[end_of_turn.rules]]
silence = 1.2
turn_probability = 0.5
complete_text = true
```

Here the words wait 1.2 s when Smart Turn judged the sentence finished above 0.5 and its transcription ends as a whole sentence does, 2.0 s otherwise. A reload applies the rules from the next wait, so they can be tried during a conversation. They only choose how long the words wait once transcribed: `end_of_turn.silence` and the detector's settings, such as Smart Turn's `turn_threshold`, still decide when a sentence is transcribed, so no rule ends a turn sooner than that.

## What the hold music plays

`hold_music.adapter` names the source of the hold music: `playlist`, the default, `file`, `folder`, `stream`, `subsonic` or `none`. Each has its own table, and several may be filled at once, of which only the one named is used:

```toml
[hold_music]
adapter = "playlist"
mode = "in_order"

[hold_music.folder]
directories = ["~/Music"]

[hold_music.playlist]
path = "~/Music/jazz.m3u"

[hold_music.stream]
url = "https://icecast.example.org/jazz"
```

`mode`, `shuffled` by default or `in_order`, and `repeat` hold for every source but a live stream. Each wait starts at the next track; when the source holds a single one, it goes on from where the last wait left it, until the bridge restarts or sleeps.

What you ask by voice to listen to comes from the source of `[listening]`, in the same form, read in order and once by default. Without one, it comes from that of the hold music, so that a library is named once for both:

```toml
[listening]
adapter = "subsonic"

[listening.subsonic]
url = "https://navidrome.example.org"
user = "marc"
```

Its password is then read from `AICAN_LISTENING__SUBSONIC__PASSWORD`.

The music is played in the call, by the player built in, or by a media player of yours that speaks [MPRIS](https://specifications.freedesktop.org/mpris-spec/latest/), such as VLC started with `cvlc --control dbus`:

```toml
[player]
adapter = "mpris"

[player.mpris]
name = "vlc"
```

`name` is what follows `org.mpris.MediaPlayer2.` in the player's name on the session bus. The bridge gives it one track at a time and stops it at the end of the hold; its sound comes into the call as that of [your other programs](how-it-works.md) does, so it must be pointed at the bridge's output. An MPRIS player may publish the address it plays in its metadata, which any program of your session can read: with a Subsonic server, that address carries a token of your account.

## Hold music from a Subsonic server

Navidrome, and any other server of the [Subsonic API](https://www.subsonic.org/pages/api.jsp), can give the hold music: the bridge plays the `playlist` named there or, without one, asks `getRandomSongs` for a batch of songs, plays each from its `stream`, and asks for another batch when it runs out; each hold starts at the next song ([ADR-044](decisions/ADR-044-hold-music-from-a-live-stream-or-a-subsonic-server-falls-silent-when-they-fail.md)).

```toml
[hold_music]
adapter = "subsonic"

[hold_music.subsonic]
url = "https://navidrome.example.org"
user = "marc"
genre = "Jazz"
stream_format = "opus"
```

The password is best kept out of `config.toml`, in a variable of the bridge's environment, set by whatever starts it, as for the [tools' variables](#one-tool-per-signal):

```bash
AICAN_HOLD_MUSIC__SUBSONIC__PASSWORD=…
```

It never travels: each request carries a token, the MD5 of the password and of a salt drawn afresh, as the Subsonic API asks, and the log names a song by its artist and title, never by its address. A server out of reach, an HTTP error, a wrong password or an empty library leaves the hold silent and is logged as `hold music silent`.

## Acknowledgements written by Claude

The acknowledgement can be written by a small Claude model rather than drawn from the router's sentences, as a trial ([ADR-057](decisions/ADR-057-claude-code-may-write-the-acknowledgement-and-the-router-stays-its-fallback.md)):

```toml
[acknowledgement]
adapter = "claude_code"
fallback = "router"

[acknowledgement.claude_code]
wait = 0.6
model = "haiku"
```

`wait` and `routed` were keys of `[acknowledgement]` itself: left there, they are refused with a message that says where they went.

The bridge runs Claude Code, the `claude` program as installed and logged in to your Claude subscription, as a process that stays open and reads one message per line, `--input-format stream-json`, with no tool, no MCP server, no hook, no slash command, no saved session and no thinking, in an empty folder, with only `HOME`, `PATH`, the user, the locale, `XDG_CONFIG_HOME`, `XDG_RUNTIME_DIR` and `CLAUDE_CONFIG_DIR` of its environment. A session that would be paid by an API key rather than the subscription, as its first message tells, is refused. The bridge reads no key nor token, and gives none. A spare session is always started and warmed by a first message, the language's `warm_up`; each session writes `acknowledgement.claude_code.turns` acknowledgements, 5 by default, and is then replaced by the spare. A new session has `acknowledgement.claude_code.warm_up_timeout` seconds to start and answer its warm-up, and a warm one `acknowledgement.claude_code.timeout` seconds for each acknowledgement, 15 by default for both: past it, the session is ended and replaced.

As soon as a piece of what you said is transcribed, its words are sent to the model, with the instructions of the language's `[phrasing]` table; its sentence is checked, then voiced. When your words are ready to reach Claude, they wait at most `acknowledgement.claude_code.wait` seconds for that sentence; the router's sentence plays instead when it comes later, when no session is warm, when Claude Code fails, or when the sentence breaks a rule: empty, markup the voice cannot say or a second line, the sentence played just before, or a pattern of the language's `forbidden` list, such as a commitment with « on », a stop or a goodbye announced, or a word about the model itself; its length is never refused, and the prompt only asks for a short one. The routes of `acknowledgement.claude_code.routed`, stop and end by default, always keep the router's sentence. `acknowledgement.fallback` names the adapter that speaks when the model's sentence does not, the router by default; below, the router stands for it. The router still decides alone whether your words ask to stop, whether they bring hold music and whether a short word approves, and only French has a `[phrasing]` table: in another language the router says every acknowledgement. Each acknowledgement is reported as a `aican.acknowledgement.chosen` [event](#events), with its source and delays.

The section reloads while the bridge runs: changing it starts new sessions, and the router answers until they are warm; going back to `router` ends them.

## The agent over ACP

The bridge launches its agent itself and reaches it over the [Agent Client Protocol](https://agentclientprotocol.com) v1 ([ADR-029](decisions/ADR-029-the-assistant-is-reached-through-a-port-shaped-like-acp.md)). `acp` is the default assistant, but names no agent of its own: without a `command` in `[assistant.acp]`, the bridge refuses to start and says `acp.command: Field required`. For instance, with Claude Code through `claude-agent-acp`, pinned and restricted to ACP v1:

```toml
[assistant]
adapter = "acp"

[assistant.acp]
command = "npx"
args = ["--yes", "@agentclientprotocol/claude-agent-acp@0.115.1"]
environment = { CLAUDE_AGENT_ACP_PROTOCOL = "v1" }
tool_meta = { "anthropic/alwaysLoad" = true }
```

The agent does not inherit the bridge's environment: it gets `HOME`, `LOGNAME`, `PATH`, `SHELL`, `TERM` and `USER`, the variables named in `inherited`, `XDG_RUNTIME_DIR` and `DISPLAY` by default, taken from the bridge's own environment when it has them, and those of `environment`, which win over an inherited one of the same name. The log names no value. `SSH_AUTH_SOCK` is left out on purpose, since it lets the agent use your SSH keys, to push or to sign, with no question asked; to give it, name it, and start the bridge where an SSH agent runs, such as a terminal of your desktop session, since a variable the bridge does not have is not passed. A change takes effect at the next start of the bridge:

```toml
[assistant.acp]
inherited = ["XDG_RUNTIME_DIR", "DISPLAY", "SSH_AUTH_SOCK"]
```

What the agent's own session needs goes in `[assistant.acp.session_meta]`, which the bridge sends as it is in the `_meta` of the requests that open, reload or resume the session. Its keys belong to each agent: the bridge reads none of them and sets none by default, so a voice session that must not fill up says so here. `claude-agent-acp` takes the settings of the session it opens under `claudeCode.options.settings`, with the names of Claude Code's `settings.json`, over your own Claude Code settings for that session only. For instance, to compact the conversation on its own, which a session reached only by voice needs since nothing can free it from a distance:

```toml
[assistant.acp.session_meta.claudeCode.options.settings]
autoCompactEnabled = true
autoCompactWindow = 200000
```

Left empty, nothing is sent. A key named after a parameter of these requests, such as `system_prompt`, is refused at start. A change takes effect at the next start of the bridge, since the session is opened only then.

Start the bridge as [Run](run.md) says, from the folder the agent works in, after `aican tools allow`. The bridge declares the accepted tools' MCP servers to the agent and answers its permission requests itself: a tool of an accepted server, or an accepted command alone or with arguments and without any shell operator, is granted; anything else is refused, and the bridge says so, naming the tool, so that you can declare and accept it in the terminal. Nothing is granted by voice. Stopped and started again, the bridge reloads the agent's last session from the agent's own disk, whose id it keeps in `session_file`, and says none of the replayed history; when there is none to reload, or the agent cannot reload it, a new session starts and the bridge says so once the voice is ready, but for the new session of a call after a goodbye. Work in progress when the bridge stops is lost with the agent's process. The agent's subagents, which `claude-agent-acp` announces as child sessions, are the board's agents, with their latest action, a shell command, a search, a page fetched or a web search named without its text, address or query, and their last message, never said aloud; the agent's own tool calls are not on the board. The bridge serves the agent its own MCP server, `voice`: the voice instructions, and the tools `reply`, `end_session`, `board`, `play` and `stop_clip`, which it allows without asking, and only `reply` after a stop. After your words, until the agent has spoken through `reply` or `end_session`, the bridge refuses it every other tool, and cancels its turn and prompts it again with your words if it uses one, as [How it works](how-it-works.md#speak-before-acting) says. It serves it over the ACP connection itself (MCP-over-ACP) to an agent that advertises `mcpCapabilities.acp`, as `claude-agent-acp` and `codex-acp` do. To an agent that does not but advertises `mcpCapabilities.http`, such as Gemini CLI, Qwen Code or OpenCode, it serves the same server over HTTP on `127.0.0.1`, on a port the system picks, with a token of its own each time the agent starts, which the agent sends in the `Authorization` header the bridge declares; the log says `the bridge's own tools are served to the agent at http://127.0.0.1:<port>/mcp`, and `a request to the bridge's own tools carried a wrong token and was refused` for a request without that token. The server closes once the agent has ended; a SIGTERM received while it serves stops it first, within about a second, then ends the bridge as any termination does, which the log says with `termination asked: the bridge ends`. An agent that advertises neither is refused at start, the log saying `the agent takes no MCP server over ACP or over HTTP`. Only what the agent sends through `reply`, `play` or `end_session` is said, never the text it writes: when a turn ends with text written and nothing said, or far less said than written, the bridge prompts the agent once more, asking it to say it or to end its turn without text. A goodbye through `end_session` is said, then the bridge asks you to confirm, and only once you say yes, within `confirm_end_within` seconds, closes the agent's session, forgets its id and stops its process; anything else keeps the session going. `tool_meta` adds hints to the `_meta` of these tools, such as Claude Code's `anthropic/alwaysLoad`, which keeps it from deferring them.

## Reload the settings

Most settings change while the bridge runs, without restarting it or the agent's session ([ADR-045](decisions/ADR-045-the-bridge-reloads-its-free-settings-on-sighup.md), [ADR-047](decisions/ADR-047-a-reload-rebuilds-the-voice-the-music-and-the-files-between-turns.md)). Edit `config.toml`, then:

```bash
uv run aican settings reload
```

It sends `SIGHUP`, the standard signal for a reload, to the bridge named by its PID file, `$XDG_RUNTIME_DIR/aican/bridge.pid`, which the bridge writes at start and removes when it ends; `kill -HUP` on that process does the same, but not `pkill -HUP`, which also reaches `uv`. Saving the file does nothing by itself: a file is read only when you ask, never half written. The bridge reads it again in the background and validates it whole; a file that cannot be read, is not TOML or holds an invalid value keeps the running settings, and the log says why. Otherwise these apply from the next frame, utterance or wait, while the conversation goes on:

- the thresholds and durations of `[voice_activity]`;
- `end_of_turn.silence`, `end_of_turn.settle`, `end_of_turn.combine` and each rule of `end_of_turn.rules`;
- `reference_delay` of the transport's table, such as `[transport.mumble]`, and `input_processing.jitter`, and `every`, `window`, `longest`, `strength` and `agreement` of `[input_processing.follow]`, which keep the delay followed;
- `lowered`, `drop`, `fade`, `quiet` and `rise` of `[ducking]`, and `tool_sound.held`;
- the `gain` and `during_pause` of each channel of `[channels]`, from the next frame, the sound already queued included;
- the `ceiling` of `[master]`;
- the effects of every channel but the voice, such as `[channels.clip.effects.ffmpeg]`, from the next piece of sound it receives;
- `auto` and `undo` of each tool already declared;
- `hold_music.delay`, `assistant.acp.unanswered_after`, `understanding.threshold`, `understanding.end_least_words`, `understanding.end_least_confidence` and `understanding.answered_most_words`, from the next sentence.
- `assistant.acp.unsaid_ratio` and `assistant.acp.unsaid_floor`, from the next answer of the agent.

A wait already under way, such as the settle after your words, keeps the length it started with. These are rebuilt, and taken between turns, once nothing is said, heard or held:

- the voice: `speech_synthesis.cache_directory` and everything in `[speech_synthesis.openai]`, the address of the server included, and the effects of its channel, `[channels.voice.effects.ffmpeg]`. Any of them opens a new instance of the speech adapter beside the running one, with its own connection, which says it is ready once it has voiced a sentence: when it cannot, as with a model Voxtral does not serve, the running voice stays and the log gives its reason. Otherwise, when the new voice is not the running one, every acknowledgement and announcement is voiced again in the background, from the cache when it already holds them; the old voice says the replies and the old clips play until the whole set is ready, and only then is the cache pruned of the old voice's clips, so switching back voices them again, and the new instance takes over. A change that leaves the voice as it is, such as a timeout, takes over at once;
- the hold music, outside of turn taking: `hold_music.adapter`, its tables, `mode`, `repeat`, `fade_in` and `fade_out`; the new music is made ready at once and the next hold starts it, while a hold under way ends with the one it started; one that cannot be read gives silence, as at start. `[hold_music.startup]`, `[listening]` and `[player]` need a restart;
- the voice detector, the end of turn and the speech recognizer, each as a whole section: a change to `[voice_activity]`, `[end_of_turn]` or `[speech_recognition]`, its `adapter` or its table (`voice_activity.silero.voice_probability`, the `short_pause`, `unfinished_silence` and `turn_threshold` of Smart Turn, the model of Whisper) loads the new adapter while the old one goes on listening or transcribing, then swaps it in. One that cannot start, for a model that does not download or a `short_pause` that is not shorter than `silence`, leaves the whole section as it was, and the log says why;
- `input_processing.adapter` and the adapter's table, such as `[input_processing.livekit]`, whose processor is rebuilt while the old one keeps processing: a new canceller learns the echo anew;
- `[logging]` and `log_retention`, at once: a section `dictConfig` refuses keeps the running logging, and the log says why;
- `[telemetry]`, its `adapter` or its table, at once: a new telemetry is opened before the old one closes, and the new files also carry the voice, its effects, silence, settle and rules of the end of turn now running; one that cannot start leaves the running one;
- `[recording]`, its `adapter`, its table or its shared keys, at once, as a whole section: the takes still open are written when the old recording closes; one that cannot start leaves the running one;
- `hang_after`, at once;
- `[acknowledgement]`, at once: the router answers until the new Claude Code sessions are warm.

A rebuilt adapter takes the new requests at once, and the one it replaces drains ([ADR-047](decisions/ADR-047-a-reload-rebuilds-the-voice-the-music-and-the-files-between-turns.md)): a transcription, an acknowledgement or a tool call already under way ends on it, and the old voice and hold music stay as long as the conversation holds them. Once nothing holds it, its last calls have `drain_after` seconds; past them they are cut, the sentence being heard as nothing, the acknowledgement left unsaid or the order failed, and the log warns `the <port> replaced by a reload still ran <n> calls after <s> s: they are cut and it is closed`.

Every other setting that changed is named in the log as needing a restart, and keeps its running value until then: `language`, which the agent receives once in the instructions of the bridge's `voice` server; the speech server's `url`, `timeout` and `connect_timeout`; `clips.source`, listed to the agent once in the `play` tool's description; `log_file`; `drain_after`; a `first_audio_timeout` above the running `timeout`; Mumble and PipeWire. So does a whole section whose `adapter` changed, except the keys every adapter of the step shares, such as `settle` and `silence` of `[end_of_turn]` and `tool_sound.held`, which apply when the running adapter's settings still hold with them, and `[voice_activity]`, `[end_of_turn]`, `[speech_recognition]`, `[input_processing]`, `[understanding]`, `[tool_calls]`, `[acknowledgement]`, `[telemetry]` and `[recording]`, whose new adapter is built. A key set by a `AICAN_*` variable wins over the file at every reload, and the log names the variable when the file changes it.

The bridge is launched for the transports `transport.allowed` names, each as its package declares, such as under `pw-jack` for PipeWire ([ADR-074](decisions/ADR-074-the-bridge-is-a-service-launched-as-the-packages-of-its-adapters-declare.md)); absent, for the adapter chosen alone, which must always be among them. A reload that names a transport outside those the bridge was launched for refuses it and keeps the running one, and the log says `the transport <name> is refused`. A change of `transport.allowed` itself is taken at the next start, or when the bridge next goes to sleep.

While the bridge is awake, a reload that names another transport among those allowed opens it beside the running one ([ADR-047](decisions/ADR-047-a-reload-rebuilds-the-voice-the-music-and-the-files-between-turns.md)). Meanwhile the bridge says nothing new and forwards nothing; the sentence under way ends on the running transport, then the new one takes the call, listens to the people of its own table, delays the reference by its own `reference_delay`, has the echo followed anew, and says `transport_changed` of the language pack; the log says `the transport switched from <old> to <new>`. A transport that cannot open, for a table it refuses or an adapter no package registers, leaves the running one, and the bridge says `transport_failed` and logs `the transport <old> is kept, <new> cannot open: <reason>`; if the running one is lost meanwhile, the conversation waits for it to come back. A change of the table of the running transport needs a restart, but for `reference_delay`, which applies at once.

To use another transport for one session without editing the file, run `aican transport use <name>` during a voice session: the bridge switches as above, as if `transport.adapter` named it, and keeps it until the session ends, over every reload, even against `AICAN_TRANSPORT__ADAPTER`; it never writes it to the file, and the next session takes the file's again. The name must be among `transport.allowed`, which `aican transport list` shows, the default first. The command answers once the switch is over: `the bridge now uses the transport <name>, until the session ends`, or the reason it kept the running one, such as a transport that cannot open, which keeps nothing for the session; the log says `the transport <name> is chosen for this session`. While the bridge sleeps, its local control is off and the command fails.

To keep the transport for every next session too, add `--permanent`: `aican transport use <name> --permanent` asks the running bridge to switch as above and, only once it has switched or already ran on it, writes `transport.adapter` to the settings file the command reads, the one `--config` names, so pass the same `--config` as the bridge. Unlike firewalld's `--permanent`, which waits for a reload, it applies at once too. Only that value changes: the comments, the blank lines and the order of the file are kept, its mode stays, 600 for a file it creates, and a link is written through. No reload is asked, so the other changes waiting in the file still wait for `aican settings reload`. It answers `the bridge now uses the transport <name>, and <file> names it from now on`. A transport the bridge refuses or cannot open is not written. When no bridge answers, because it sleeps or is stopped, only the file is written, and the command answers `<file> names the transport <name> from now on, which the bridge takes when it next reads its settings; no running bridge was switched: <reason>`. `--permanent` is refused while `AICAN_TRANSPORT__ADAPTER` is set, since the variable wins over the file and what is written would never apply ([ADR-085](decisions/ADR-085-the-bridge-writes-transport-adapter-to-its-settings-file-only-on-request.md)).

While the bridge sleeps, a reload that changes `[transport]` starts it again at once, launched as `aican service run` launches it, so that a transport which needs another launch, such as PipeWire, is taken without waiting for a wake. Every other setting that needs a restart is taken when the bridge next goes to sleep.

## Authorize your tools

Each tool of `[[tools]]` is accepted or refused once, in the terminal, never by voice ([ADR-038](decisions/ADR-038-each-declared-tool-is-accepted-or-refused-in-the-terminal-before-the-voice-session-opens.md)). Run `aican tools allow`, at any time, which, in a terminal, asks about every declared tool neither accepted nor refused, one question each, answered `y` or `n`; without a terminal it decides nothing. Named tools are allowed or refused at once, without a question, and `aican tools list` shows each tool and its state, allowed, refused or pending:

```bash
uv run aican tools allow
uv run aican tools allow chrono
uv run aican tools deny chrono
uv run aican tools list
```

- Accepting a tool lets Claude and the bridge run it, and draws up its command sheet by running its description protocol; a tool declared only by its D-Bus name is never run nor started, its sheet comes from the descriptions it links, or else from its D-Bus introspection. Refusing it, or leaving it unanswered, runs nothing and draws up no sheet. A choice is kept and not asked about again.
- Naming a tool to `allow` or `deny` decides it again whatever was chosen: that is how a refusal is undone, or an acceptance withdrawn.
- At each start, a tool removed from `[[tools]]` loses its sheet and its access. An accepted tool declared another way is asked about again.
- When the file of an accepted tool's program changes, its sheet is drawn up again and compared with the commands accepted: the same commands, or fewer, ask nothing; a new command, or one whose parameters changed, is asked about, and refusing it refuses the tool. Drawing up the new sheet runs the new version under the earlier acceptance. The linked descriptions of a tool and its desktop entry are read at each start and count as its program: a change in them is compared the same way. A link that cannot be read, such as during a network failure, keeps the accepted sheet, and the start says why; pin a commit in the link to freeze a description. A console script whose package was upgraded, or a server started through `uvx`, `npx` or an interpreter, keeps the same file: run `aican tools refresh` after upgrading it.
- While a tool waits, neither accepted nor refused, the bridge names it aloud each time it greets you, and nothing serves it. One allowed while the bridge runs reaches the agent at the next call; its direct orders, at the next start of the bridge.
- The choices are kept in `authorizations.state.json`, next to the sheets: for each tool, accepted or refused, the declaration, the fingerprint of its program and the commands accepted with their parameters, tools with no sheet included.
- In a voice session, an accepted tool's MCP server is declared to the agent as `tool-<alias>`, letters and digits between dashes, and the bridge grants its tools when the agent asks, even after a stop; an accepted tool with a `dbus` name and no `mcp` server gets the bridge's own service under that name, `aican-serve-tool --alias <alias>`, which serves its accepted commands ([below](#an-application-on-d-bus)); an accepted `command` made of letters, digits and `._+/-` is granted when the agent asks to run it, alone or with arguments and without any shell operator. Nothing is written to the agent's own settings.

## Command sheets

A command sheet lists what the bridge may later run on one of your tools by itself, without a turn of Claude's (#130). It is drawn up when the tool is accepted. `aican tools refresh` draws up again the sheet of every accepted tool, or only of those named, says for each where its sheet went and which sources it tried, and asks about any new or changed command when it runs in a terminal. `--accept-new` or `--refuse-new` answers beforehand; without either and without a terminal, nothing new is allowed and such a tool is out of reach until it is accepted again. A tool that is not accepted is never run:

```bash
uv run aican tools refresh
uv run aican tools refresh VLC chrono
uv run aican tools refresh --accept-new chrono
```

No language model takes part: each source, a package of its own named in `command_sheets.sources`, such as `aican-tool-description-mcp`, reads a description the tool itself publishes in a standard format, and the keys of `[[tools]]` that declare it ([ADR-036](decisions/ADR-036-command-sheets-are-drawn-up-from-machine-readable-sources-only.md)).

| Source | Reads | Runs the tool only when |
|---|---|---|
| `mcp` | the `tools/list` of the tool's MCP server, with its tools' annotations | its `mcp` server is declared |
| `dbus` | the D-Bus introspection files the tool links in `dbus_description`, read at `dbus_path`, with their `tp:docstring` as descriptions, and the launch of its desktop entry; without links, the introspection of every object of the running application on the session bus | never: nothing is started nor asked to find out what an application offers; without links, the application must already be running |
| `cobra` | `<program> __complete`, the completion protocol of Go programs built with [cobra](https://cobra.dev) | the program is an ELF binary that holds cobra and its completion command |
| `argcomplete` | the completion of Python programs built with [argcomplete](https://github.com/kislyuk/argcomplete) | the script, or the module a console script runs, carries the `PYTHON_ARGCOMPLETE_OK` mark in its first 1024 bytes, as argcomplete itself requires |

A program is run without a shell, with a fixed argument list, from an empty temporary directory, its input closed, with only `PATH`, `HOME` and a neutral locale in its environment; it is killed with its children past its timeout, and an answer over 1 MiB is refused. Any other program is never run, not even with `--help`.

A sheet is a JSON file: it gives the `alias`, the `source` and every source `tried` with its outcome, and the `commands`, each with a `name`, a `title`, its `parameters`, the `action` that runs it and, when the source tells, `hints` such as `read_only`. A sheet an earlier version of aican drew up in another format serves nothing: the start says so, and `aican tools refresh` draws it up again. A tool no source describes gets no sheet, and loses the one it had: it has no direct orders, though Claude may still use it.

## An application on D-Bus

An application that publishes its actions on the session bus, such as a media player through [MPRIS](https://specifications.freedesktop.org/mpris-spec/latest/), is declared with the introspection files of the interfaces it implements, the object they live at and its desktop entry or the command that launches it, and is never started nor asked anything to draw up its sheet ([ADR-040](decisions/ADR-040-an-application-on-d-bus-is-described-by-the-files-it-publishes-and-served-by-the-bridge.md)):

```toml
[[tools]]
alias = "vlc"
desktop = "vlc"
dbus = "org.mpris.MediaPlayer2.vlc"
dbus_path = "/org/mpris/MediaPlayer2"
dbus_description = [
  "https://gitlab.freedesktop.org/mpris/mpris-spec/-/raw/84d2ccffdf/spec/org.mpris.MediaPlayer2.xml",
  "https://gitlab.freedesktop.org/mpris/mpris-spec/-/raw/84d2ccffdf/spec/org.mpris.MediaPlayer2.Player.xml",
]
```

- `dbus_description` takes https links or local paths, at most 1 MiB each; a link whose final address after redirections is not https is refused. An introspection file names interfaces, not the object that carries them, so `dbus_path` gives it; MPRIS puts it at `/org/mpris/MediaPlayer2`.
- `desktop` names the file `<desktop>.desktop` in the `applications` folder of `$XDG_DATA_HOME`, then of each `$XDG_DATA_DIRS`. Its `Exec` key tells whether the launch takes addresses (`%u`, `%U`) or files (`%f`, `%F`), one or several, or nothing; an entry whose `TryExec` program is not installed, hidden, or not an application gives no launch, and the start says so.
- `launch`, instead of `desktop`, declares the program and arguments that launch the application, such as `launch = ["cvlc", "--control", "dbus"]` for VLC without its window and with its MPRIS interface ([ADR-049](decisions/ADR-049-a-tool-may-declare-the-command-that-launches-it-and-every-launch-is-told-the-bridges-output.md)). The question in the terminal shows it, a change to it asks again, and its program's file counts in the fingerprint as a `command` does. Its launch takes any number of absolute paths or addresses, put after its arguments; a program that is not installed gives no launch, and the start says so. Declaring both `desktop` and `launch` is refused.
- The sheet holds a command for each method, a `Get` for each readable property and a `Set` for each writable one, and `launch`. It never changes while the bridge runs.
- In a voice session, `aican-serve-tool --alias <alias>` serves over MCP on stdio, through the adapter named in `[tool_server]`, `aican-tool-server-mcp` by default, the accepted commands of that sheet, and only those whose name and parameters `authorizations.state.json` attests; a tool refused, never chosen or declared another way serves nothing. A method or property is called on the session bus through a [dbus-fast](https://github.com/Bluetooth-Devices/dbus-fast) proxy built from the sheet, never by introspecting the application and never starting it through D-Bus activation, with each JSON value checked against its D-Bus type first. `launch` goes through the adapters listed in `[tool_launch]`: it runs `gio launch <entry> <targets>`, through `aican-tool-launch-gio`, or, for a declared `launch`, `setsid --fork` from util-linux, through `aican-tool-launch-setsid`, with the command followed by the targets, so that the program runs in a session of its own and outlives the service; both run without a shell and with their output kept off the MCP stream, each target an absolute path or an absolute URI with its scheme, never one starting with a dash; anything else is refused before anything runs. The call returns once the program is started, without waiting for it to end; a declared program not found on the `PATH` is refused first. Either way, the launch is given `PULSE_SINK`, the variable PulseAudio clients and PipeWire's PulseAudio server read for the output to play to, set to the output of the tool's `channel`, `tool_sound.pipewire.sink` followed by the channel, such as `aican.programs`, or the entry of `tool_sound.pipewire.targets` for that channel when there is one, so that the application's sound reaches the call on its channel; with `tool_sound.adapter = "none"` it is not set. An application started through D-Bus activation, or one already running that `gio launch` only asks to open the targets, keeps its own output. A tool runs once, under its declared `dbus` name ([ADR-056](decisions/ADR-056-a-tool-runs-once-and-a-launch-opens-its-targets-in-the-running-instance.md)): before either launch, the service asks the bus whether that name has an owner. If it has, nothing starts: the targets are opened in the running tool through MPRIS's `OpenUri` for one target, or `org.freedesktop.Application.Open`, when the accepted sheet holds it; without such a command, or without targets, `launch` answers that the tool already runs. After a start, `launch` answers `done` only once the name is taken, within `tool_calls.dbus.timeout`, and fails otherwise. Any `<name>.instance…` found on the bus is named in the answer, as running without the bridge driving it.

## A web service

A web service that publishes an OpenAPI description is a tool like the others, one `[[tools]]` table per service ([ADR-083](decisions/ADR-083-a-web-service-is-a-tool-served-by-fastmcp-from-its-openapi-description-and-its-secret-stays-in-the-bridge.md)):

```toml
[[tools]]
alias = "weather"

[tools.openapi]
description = "https://api.example.org/openapi.json"
address = "https://api.example.org/v1"
operations = ["GET /forecast/{city}", "POST /alerts"]
secret = { scheme = "ApiKey", variable = "WEATHER_KEY" }
```

- `description` is the OpenAPI 3 description, in JSON: an https link or a local path. It must give `address` among its servers, and each of `operations`, a method and a path written as it writes them. A declaration that does not fit draws up no sheet, and `aican tools allow` says what the description has instead.
- Claude is offered those operations and no other, and the service is called at that address only, following no redirection. Changing any of these asks you again in the terminal.
- `secret` names the variable that holds the service's key or token and the entry of `components.securitySchemes` it goes to, which must be an API key in a header or an HTTP bearer token. Never write the secret itself in the settings. Give it to the bridge's service, not to the agent, in a file only you can read:

```bash
install -m 600 /dev/null ~/.config/aican/secrets.env
$EDITOR ~/.config/aican/secrets.env
systemctl --user edit aican.service
```

with `WEATHER_KEY=…` in the file and, in the editor of the last command, `[Service]` then `EnvironmentFile=%h/.config/aican/secrets.env`; then restart the bridge. Claude reaches such a tool through the bridge, which alone holds the secret: it is in no sheet, log or command line, and a service that repeats it has it hidden from its answer. A missing variable makes the call fail with its name.

An operation that reads, a `GET`, always goes through Claude. Another may be a [direct order](#direct-orders) once `auto` sets its command to `true`, by the name it has in the sheet, such as `post_alerts`, and is said by the summary the description gives it.

## Direct orders

An order to one of your tools, such as « pause VLC », runs without a turn of Claude's ([ADR-054](decisions/ADR-054-the-bridge-runs-an-order-that-names-a-tool-from-its-accepted-sheet-recognised-with-hassil.md)). The bridge recognises:

- the alias then the title of an auto command that takes no argument, such as « VLC stop » or « VLC play pause », in any case and punctuation: a D-Bus method, a tool of an MCP server or the command line of a program;
- the sentences of [Home Assistant's intents](https://github.com/OHF-Voice/intents) that name a tool, matched with [hassil](https://github.com/OHF-Voice/hassil), for the intents of the standard tables: pause, resume, next, previous and volume on an MPRIS player;
- the language pack's `[orders]` sentences, `stop` for the MPRIS `Stop` and `quit` for its `Quit`, and those that name a channel for a pause, a resume or a stop, which win over Home Assistant's.

When the transcription spells an order with words that sound alike, « mais la musique en pose » for « mets la musique en pause », and nothing matches exactly, the bridge takes the closest sentence of the orders, with the same number of words, if it is at least `grammar.closeness` close, 0.82 by default, and if the bridge can undo the order or it moves the voice's level: a pause, a resume of a player, next, previous, a volume, louder or softer. A stop, a quit and the resume of the conversation keep the exact words. Set `closeness = 1.0` in `[grammar]` to keep the exact words only.

The sentences are matched by the grammar named in `[grammar]`, `aican-grammar-hassil` by default, and the running tools are followed by the watch named in `[tool_watch]`, `aican-tool-watch-dbus` by default. Neither starts without a tool it serves. The orders themselves are carried to your tools by the adapters listed in `[tool_calls]`: `aican-tool-call-dbus` on the session bus, `aican-tool-call-mcp` to an MCP server, `aican-tool-call-argv` to a program. One that runs none of your accepted commands starts nothing. Besides, and your words are compared with the routes by the encoder named in `[understanding]`, `aican-encoder-onnx` by default; both are installed like the other adapters.

Only auto commands run this way, and only among the accepted commands of accepted tools, as with `aican-serve-tool`. The standard a tool follows says which of its commands are auto by default: for an MPRIS media player, `Play`, `Pause`, `PlayPause`, `Stop`, `Next`, `Previous` and the volume, with nothing to configure. Any other command, `Quit` and any method said by its title included, is not run by the bridge: the words reach Claude as you said them, and Claude decides. A tool's `auto` table in `[[tools]]` changes that, command by command, each named as in its command sheet: `true`, the bridge runs it by itself; `false`, it goes to Claude as your words. A command left out of the table keeps its default, and a command has a single value, so it cannot be both:

```toml
[[tools]]
alias = "VLC"
dbus = "org.mpris.MediaPlayer2.vlc"

[tools.auto]
"org.mpris.MediaPlayer2.Quit" = true
"org.mpris.MediaPlayer2.Player.Stop" = false
```

A command that reads a value, a method that returns one, is never run by the bridge, even set to `true`: what it reads is for Claude to tell. A default set to `false` is no longer run by the bridge at all, not even to pause a tool while its channel is quiet.

A program or an MCP server follows no standard, so the bridge runs none of its commands by itself until `auto` says so:

```toml
[[tools]]
alias = "chrono"
mcp = { command = "stopwatchctl", args = ["mcp"] }

[tools.auto]
start_lap = true

[tools.orders]
"org.mpris.MediaPlayer2.Player.Pause" = "stop"
"org.mpris.MediaPlayer2.Player.Volume.Set" = { command = "set_volume", scale = 1.0 }
```

« Chrono start lap » then calls the tool `start_lap`. The server is started for the order, from the program and arguments you accepted, and stopped after it: it must not count on remembering anything between two orders, and its start, measured in seconds for some, is part of the wait. The tool is called only if the server still offers it with the parameters you accepted. A program is run without a shell, with the exact words of its sheet and nothing that you said, its input closed, in the bridge's own folder and environment; it has failed when it ends with another code than 0, or has not ended within `tool_calls.argv.timeout`, which kills it and what it started, so a program that keeps running in the foreground is not one to run this way. A tool that its MCP server says only reads goes to Claude, even set to `true`; a program says nothing of the kind, so leave to Claude those whose answer you want to hear.

The `orders` table makes such a tool take the orders of a standard, such as a pause, by the name of the standard's command: « mets chrono en pause » then calls `stop`, once `stop` is in `auto` too, and it is undone as the standard says, by the command declared for a play. `scale` is what the percentage heard is multiplied by, 0.01 for MPRIS. Without the table, these tools take an order only by their name and the title of the command. They are not watched, so an order without a name, which looks for what plays, never reaches them.

Once you stay silent, the bridge runs the order and says what it did, in the sentence of the language pack's `[confirmations]` for that type of order and the channel it aimed at: « Musique en pause. », « Musique relancée. », « Alarme arrêtée. » in French, « En pause. » for a pause of a tool named, and the general sentence, « C'est fait. », for a command called by its title that follows no standard. An order it cannot run, because the tool has no such accepted command or is not running, or because the call fails, reaches Claude as your words, after a note of the bridge giving the reason, so that Claude does it another way. Naming the tool wins over the stop route: « stop VLC » stops the player and leaves Claude's voice alone.

An order can be undone when its standard says how: for an MPRIS media player, a play undoes a pause and the other way round, previous undoes next and the other way round, and the volume goes back to the one read before. For a command that the standard does not say how to undo, or that follows none, the tool's `undo` table names the command that undoes it, both as in its command sheet:

```toml
[tools.auto]
"org.example.Light.On" = true
"org.example.Light.Off" = true

[tools.undo]
"org.example.Light.On" = "org.example.Light.Off"
```

The command that undoes must be accepted, take no value, and be one the bridge may run by itself; otherwise the order cannot be undone. A command that takes a value is undone only by the value read before, so a declared command never undoes it. A command that follows no standard always needs the name of its tool, even with a command that undoes it.

An order said without a name, such as « pause », « mets la musique en pause », « suivant » or « règle le volume à 30 % », is recognised from Home Assistant's sentences without a name, and only for an order that can be undone, as below: stop and quit always need the name ([ADR-055](decisions/ADR-055-an-order-without-a-name-reaches-the-tools-that-play-as-the-bridge-watches-them-on-the-session-bus.md)). The bridge watches, on the session bus, which accepted tools are running, under their own name or under an instance name below it such as `org.mpris.MediaPlayer2.vlc.instance4242`, and which of them play, from the MPRIS `PlaybackStatus`:

- « pause » pauses every tool that plays;
- « resume » plays again only the tools the bridge paused and that are still paused, whether the pause named them or not: after « mets musique en pause », the instance the pause reached, its own name when it runs, else the instance names below it;
- next, previous and the volume go to the tool that started playing last; when none plays, or when several played before the bridge started watching and none since, the order reaches Claude with the reason, and the bridge says nothing itself.

An order may name a channel instead of a tool, with the words of the language pack's `[channels]`: « pause la musique » pauses every tool declared on the `programs` channel that plays, « reprends la musique » plays again those the bridge paused there, and « arrête l'alarme » or « arrête la notification » stops the tools of the `alarm` or `notification` channel that play, whatever they are; the tools of the other channels are left alone. The name of a tool, when it is said too, wins: it narrows the order when two tools share a channel. An order that names a channel wins over the stop route, as one that names a tool does. A channel no tool is declared on, or where none plays, sends the order to Claude with the reason.

You may also ask the bridge to speak louder or softer, « parle plus fort » or « parle moins fort » in French, with the sentences `speak_louder` and `speak_softer` of the language pack's `[orders]`: the order aims at the voice's channel, needs no tool, and moves the voice by one `step` of `[channels.voice]`, never past its `ceiling` or its `floor`, all in decibels from its `gain`. The bridge then says « Voix plus forte. » or « Voix moins forte. », or « Voix déjà au plus fort. » or « Voix déjà au plus bas. » when the voice was already at its bound and stayed there, from the `at_limit` sentence of the type's table in `[confirmations]`. The music and the other channels keep their level. What you asked is kept in memory only: a reload of the settings keeps it, held within the new bounds, and the next start begins again from the `gain` of the file. « Monte le volume » stays an order to your players.

After a goodbye, while the bridge waits for a new call, one order is still taken from what it hears: asking to resume the conversation, « reprenons la discussion », « on reprend la discussion » or « reprends la conversation » in French, with the sentences `resume` of the language pack's `[orders]`. It needs no tool: the bridge says « On reprend. », the `[confirmations]` sentence of `resume`, then calls the line again as `aican session start` does, launches a new agent and greets you. Anything else heard meanwhile is still dropped, and a second order to resume before the new agent is there is dropped too. While an agent is on the line, the same words are no order: they reach it as your words, and before the voice is ready they are dropped as any words.

Words the stop route also takes stay a stop, even when Home Assistant reads them as a pause, as it does with « stop » alone in English, German or Dutch: they cut Claude's voice and reach Claude.

## Pause the listening

Say « pause d'écoute » to have the bridge stop listening for a while, and « reprends l'écoute » to have it listen again, alone in their sentence; two tones confirm each, down for the pause and up for the resume. The phrases of each language are in `[listening]` of its TOML file in [`languages/`](../src/aican/configuration/languages). `aican listening pause` and `aican listening resume` do the same from a terminal or a keyboard shortcut, and [a program](#local-control) with `Pause()` and `Resume()`. None brings a call back after a goodbye: `aican session start` does.

Meanwhile nothing you say reaches Claude nor is acknowledged or recorded, but an order that names one of your tools or a channel, such as « pause la musique », still runs. Claude goes on working, and what it has to say waits for the resume with the notifications; the hold music stops, and each channel does what its `during_pause` says. What you say meanwhile is written nowhere: neither in the bridge's log, nor in its traces and events, nor in the history; only the words of an order that ran go to the log ([ADR-080](decisions/ADR-080-the-listening-pauses-and-resumes-by-voice-and-on-the-session-bus.md)).

## Local control

Any program of yours drives the running bridge through D-Bus on your session bus ([ADR-046](decisions/ADR-046-the-users-programs-drive-the-bridge-on-the-session-bus-and-the-bridge-sets-the-priority-of-what-is-heard.md)): the bridge owns the name `io.github.tin_can_agents.Aican` and answers at `/io/github/tin_can_agents/Aican`, interface `io.github.tin_can_agents.Aican`, described in [`io.github.tin_can_agents.Aican.xml`](../packages/aican-local-control-dbus/src/aican_local_control_dbus/resources/io.github.tin_can_agents.Aican.xml). Any D-Bus tool calls it, such as `busctl` from systemd or `gdbus` from GLib:

```bash
busctl --user call io.github.tin_can_agents.Aican /io/github/tin_can_agents/Aican \
  io.github.tin_can_agents.Aican Cut
busctl --user call io.github.tin_can_agents.Aican /io/github/tin_can_agents/Aican \
  io.github.tin_can_agents.Aican Announce ss "Le thé est prêt." timer
busctl --user call io.github.tin_can_agents.Aican /io/github/tin_can_agents/Aican \
  io.github.tin_can_agents.Aican Resume
systemd-run --user --on-active=10min busctl --user call io.github.tin_can_agents.Aican \
  /io/github/tin_can_agents/Aican io.github.tin_can_agents.Aican Announce ss "Dix minutes." timer
```

| Method | Does | Fails with |
|---|---|---|
| `Cut()` | stops Claude's voice, what it still had to say, the synthesis under way, the clips, the hold music and the music you asked to listen to; cancels the agent's turn and refuses every permission it asks, but that of `reply` and those of the tools of the servers you accepted, until your next words; tells Claude what was cut. The notifications still waiting and the sound of your tools are kept | — |
| `Pause()` | pauses the listening: what is said reaches nobody, but an order that names a tool or a channel, and the replies and the notifications wait; does nothing until a call is taken. `aican listening pause` calls it | — |
| `Announce(s sentence, s kind)` | has the bridge say the sentence at the first pause, without cutting anything, and tells Claude the kind once it is said or never was | `.Error.UnknownKind`, a kind `local_control.notifications` does not name; `.Error.NothingToSay`, a sentence of spaces only; `.Error.TooLong`, over 300 characters once its spaces are joined |
| `ChooseTransport(s name) → (b already_on)` | switches the transport for the session, as `aican transport use` does, which calls it, and answers once the switch is over: `already_on` is true when the transport was in use | `.Error.Disallowed`, a transport `transport.allowed` does not name, its message naming those it names; `.Error.Kept`, a transport that could not open, its message saying why the running one is kept |
| `Resume()` | resumes a paused listening and says what waited; does nothing when it is not paused. `aican listening resume` calls it | — |

To bring a call back after a goodbye, or wake the bridge, a program runs `aican session start`: no method does it.

| Priority | Channel | When something higher sounds |
|---|---|---|
| 1 | `voice`: your voice, Claude's voice, and the notifications said | your voice cuts Claude's, as before; a notification waits for the first pause, and is never said past the delay of its kind |
| 2 | `alarm` | goes down under a voice, and back up, by the rule of `[ducking]` |
| 3 | `notification` | goes down under a voice or an alarm |
| 4 | `clip`, a clip Claude plays | pauses under any sound above it, and plays on from where it was; only a stop stops it |
| 5 | `programs`, the sound of your tools | goes down under every sound above it, and back up |
| 6 | `hold_music` | goes down under every sound above it, and back up |

- `local_control.notifications` names the kinds a program may ask for and the seconds each may wait for a pause: a `timer` a minute and a `task` ten by default. The program chooses neither the priority nor the delay.
- `local_control.uninterruptible` names those of these kinds whose sentence your words do not cut, such as an alarm or a warning before an irreversible action, for `local_control.uninterruptible_for` seconds from its start, 3 by default; what it still holds past them is cut as usual. What you say meanwhile is heard and reaches Claude, a `Cut()` still stops everything, and a reload applies both from the next notification:

```toml
[local_control]
notifications = { timer = 60.0, task = 600.0, warning = 60.0 }
uninterruptible = ["warning"]
```

- Only your own session reaches your session bus, so no other user's program reaches the bridge. Every call is logged with its caller.
- A second bridge finds the name taken and runs without local control; `local_control.adapter = "none"` takes no order on the session bus. The local control is a package too, `aican-local-control-dbus` by default or `aican-local-control-none`, installed like the others.
- On a server with no desktop, the session bus comes from the `dbus-user-session` package, and `loginctl enable-linger` keeps it, with your user services, once you log out. A bridge started outside systemd, such as from cron, has no `DBUS_SESSION_BUS_ADDRESS` unless you give it one, such as `unix:path=/run/user/$(id -u)/bus`: it starts, without local control and without watching your tools.
- The interface file can be linked as a tool's `dbus_description`, so that Claude, too, may cut the bridge or have it say something, once you accept it:

```toml
[[tools]]
alias = "bridge"
dbus = "io.github.tin_can_agents.Aican"
dbus_path = "/io/github/tin_can_agents/Aican"
dbus_description = ["https://raw.githubusercontent.com/tin-can-agents/aican/<commit>/packages/aican-local-control-dbus/src/aican_local_control_dbus/resources/io.github.tin_can_agents.Aican.xml"]
```

## Migrate from the settings by tool

An older `config.toml` has sections named after tools, such as `[mumble]`, and after functions, such as `[hearing]`. Each step now has its own section ([ADR-027](decisions/ADR-027-every-brick-of-the-voice-chain-is-swappable-behind-a-port.md)), and an older file stops the bridge at start on its first unknown key. Move each old section as follows; the keys keep their names unless said otherwise, and the keys not listed stay where they are: `language`, `log_file`, `log_retention`, `logging`, `hang_after` and `cache_directory`.

- `[mumble]` becomes `[transport.mumble]`, and its `speaker_certificate_hash` becomes the one entry of its `listened`, `listened = ["…"]`. `[transport]` has no default adapter any more: it names `adapter = "mumble"`.
- `[whisper]` becomes `[speech_recognition.faster_whisper]`.
- `[hearing]` splits in two:
  - `volume_threshold`, `longest`, `shortest_voice`, `preroll`, `barge_in` and `barge_window` go to `[voice_activity]`, and `voice_probability` to `[voice_activity.silero]`;
  - `silence` and `settle` go to `[end_of_turn]`;
  - `smart_turn = true` becomes `adapter = "smart_turn"` in `[end_of_turn]`, and `smart_turn = false` is removed;
  - `short_pause`, `unfinished_silence` and `turn_threshold` go to `[end_of_turn.smart_turn]` with Smart Turn chosen, and are removed otherwise, since that section is refused when Smart Turn is not the adapter.
- `voice_probability`, once in `[voice_activity]`, goes to `[voice_activity.silero]`: it is Silero's scale, which another detector would not share.
- `[speech]` splits in three: `gain` goes to `[channels.voice]` and `speed` to the effects of the voice's channel, as below; `url`, `model`, `voice`, `timeout` and `health` go to `[speech_synthesis.openai]`. A `speed` left in `[speech_synthesis]` is refused with a message that says where it went.
- `[post_processing]` becomes the effects of the voice's channel, and an older file that keeps it stops the bridge at start: `speed = 1.2` becomes `chain = [{ effect = "loudness" }, { effect = "speed", factor = 1.2 }]` in `[channels.voice.effects.ffmpeg]`, and a `[post_processing.compressor]` that is enabled becomes `{ effect = "compressor" }` after it in the list, with its keys but `enabled`. The acknowledgements and announcements are voiced again once.
- `speech_synthesis.gain` becomes `gain` in `[channels.voice]`, refused with a message that says so. It is no longer the same number: it now applies to a voice brought to -23 LUFS, without the curve that flattened its peaks. Start from 1; a Voxtral heard at a gain of 3 is as loud at 2.
- The top-level `cache_directory` becomes `cache_directory` in `[speech_synthesis]`; left at the root, it is refused with a message that says where it went.
- `[speech_synthesis.openai]` also takes two new keys, `connect_timeout` and `first_audio_timeout`, `5.0` and `10.0` by default, which may not exceed `timeout`: an older `timeout` below ten seconds now stops the start unless they are set no higher, and a `timeout` of zero, once accepted, is refused.
- `[understanding]` keeps `threshold`; `model` and `revision` go to `[understanding.onnx]`, and `stop_flag` is removed.
- `[claude]`, and the top-level `claude_pid`, `activity_socket` and `instructions_file`, are removed: the agent is named in `[assistant.acp]`, as [The agent over ACP](#the-agent-over-acp) says.
- `[hold_music]` keeps `delay`, `fade_in` and `fade_out`, and its `volume` becomes `gain` in `[channels.hold_music]`, refused with a message that says so; `file = "…"` becomes `path = "…"` in `[hold_music.file]`, the `file` adapter being the default.
- `[clips]` loses `volume`, which becomes `gain` in `[channels.clip]`, refused with a message that says so; `directories` goes to `[clips.source.folder]`. The older `largest` and `longest`, removed before ([ADR-032](decisions/ADR-032-claude-plays-clips-streamed-from-a-list-of-directories.md)), are still refused with a message that says what replaced them.
- The top-level `telemetry_directory` and `telemetry_retention` become `directory` and `retention` in `[telemetry.opentelemetry]`.
- `listened` of `[transport]` and `reference_delay` of `[input_processing]` go to the table of the transport chosen, such as `[transport.mumble]`; left where they were, they are refused as unknown keys.
- `target` of `[tool_sound.pipewire]` becomes the `programs` entry of `[tool_sound.pipewire.targets]`, refused with a message that says so, and the outputs the bridge creates are named after `sink` and their entry, `aican.programs` for the programs by default.

The variables follow the same paths: `AICAN_MUMBLE__PASSWORD` becomes `AICAN_TRANSPORT__MUMBLE__PASSWORD`, and `AICAN_SPEECH__URL` becomes `AICAN_SPEECH_SYNTHESIS__OPENAI__URL`. For example, with Smart Turn and hold music:

```toml
[hearing]
smart_turn = true
settle = 1.5
turn_threshold = 0.6

[hold_music]
file = "/home/user/Music/attente.ogg"
volume = 0.2
```

becomes:

```toml
[end_of_turn]
adapter = "smart_turn"
settle = 1.5

[end_of_turn.smart_turn]
turn_threshold = 0.6

[hold_music]
volume = 0.2

[hold_music.file]
path = "/home/user/Music/attente.ogg"
```

## One tool per signal

Each signal goes to the tool you choose, several at once if you like, and nothing leaves the machine unless you set one:

| Signal | Tool | Where to set it |
|---|---|---|
| The log | Any handler of Python's `logging`: file, journald, syslog | `[logging]` in `config.toml`, [below](#send-the-log-elsewhere) |
| Traces, metrics and events, kept on the machine | OTLP JSON Lines files next to the log, read with `jq` or loaded by any tool that reads OTLP | Nothing: the default, [below](#read-the-traces-and-metrics); `OTEL_SDK_DISABLED=true` turns it off |
| Traces, metrics, events, and the log again | An OpenTelemetry collector, which can route each signal to its own backend | `OTEL_*` variables in the bridge's environment, [below](#export-traces-metrics-and-the-log) |
| Metrics, read by Prometheus itself | [Prometheus](https://prometheus.io/), which scrapes `http://localhost:9464/metrics` | `OTEL_METRICS_EXPORTER=prometheus` in the bridge's environment, [below](#export-traces-metrics-and-the-log) |
| Errors | Sentry, or GlitchTip and Bugsink, free and self-hosted, which take the same SDK | `SENTRY_*` variables in the bridge's environment, [below](#report-errors-to-sentry) |

The bridge's own settings stay in `config.toml`. The tools keep the environment variables their own documentation gives, which their SDKs read from the bridge's environment: set them in the environment of whatever starts the bridge, a shell or a unit, and keep them out of the agent's own `environment` of `[assistant.acp]`. Exporting also needs the `otel` extra and `opentelemetry-instrument`, as [Export traces, metrics and the log](#export-traces-metrics-and-the-log) says. Keep a file that holds them readable by you only, since a DSN is a secret:

```bash
OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4317
SENTRY_DSN=https://key@o0.ingest.sentry.io/0
SENTRY_ENVIRONMENT=home
```

## Send the log elsewhere

The `[logging]` section replaces the default log with any setup of Python's [`logging`](https://docs.python.org/3/library/logging.html): loggers pick what is logged and at which level, handlers where it goes, formatters what a line looks like. `version = 1` and `disable_existing_loggers = false` are set for you, so the bridge's loggers, created before the section applies, keep logging. A section `dictConfig` refuses stops the bridge at start with `invalid [logging] section:` and the reason; at a [reload](#reload-the-settings), it keeps the running logging and logs the same reason.

To the systemd journal, through the `/dev/log` socket it listens on, with `httpx` quieted, as it is by default, since it would log the address of every request and what signs it, then read it with `journalctl -t aican -f`:

```toml
[logging.formatters.journal]
class = "aican.configuration.log_config.WholeTracebacks"
format = "%(levelname)s %(name)s %(message)s"

[logging.handlers.journal]
class = "logging.handlers.SysLogHandler"
address = "/dev/log"
formatter = "journal"
"." = { ident = "aican: " }

[logging.loggers.httpx]
level = "WARNING"

[logging.root]
level = "INFO"
handlers = ["journal"]
```

To a syslog server on the network, a handler with `address = ["logs.example.org", 514]` sends over UDP; add `socktype = "ext://socket.SOCK_STREAM"` for TCP, which connects at start, so an unreachable server stops the bridge. To keep the file as well, add a handler of class `aican.libraries.rotation.daily.DailyFile`, the default's, with its `filename` and the number of days `kept`, and list both handlers in `root`.

To an OpenTelemetry collector, see below: the log joins the traces and metrics there, and the section's handlers keep writing it.

## Read the traces and metrics

By default, without a container or a collector to run, the bridge writes its traces, metrics and events to `~/.local/state/aican/telemetry/`, next to the log ([ADR-018](decisions/ADR-018-traces-and-metrics-kept-in-local-files-by-default.md), [ADR-021](decisions/ADR-021-files-rotated-daily-and-kept-for-a-bounded-number-of-days.md)):

- `traces.jsonl`, one trace per turn, as described [below](#export-traces-metrics-and-the-log), written in batches every few seconds and when the bridge stops;
- `metrics.jsonl`, the bridge's metrics, cumulative since the start, written every minute and when the bridge stops; `OTEL_METRIC_EXPORT_INTERVAL`, in milliseconds, changes the pace;
- `logs.jsonl`, the [events](#events) of each utterance forwarded to Claude, each acknowledgement played and each reminder of text left unsaid, as OpenTelemetry log records, written in batches every few seconds and when the bridge stops.

Every line names the run's settings that shape a turn as resource attributes: `aican.language`, `aican.hearing.silence`, `aican.hearing.settle`, `aican.hearing.rules`, the rules of the end of turn as JSON, `aican.hearing.combine`, `aican.hearing.smart_turn`, `aican.hearing.turn_threshold`, `aican.whisper.model`, `aican.speech.model`, `aican.speech.voice`, `aican.speech.effects`, the effects of its channel as FFmpeg takes them, such as `atempo=1.2`, and `aican.assistant.command`, the command that launches the agent, so that runs with different settings can be told apart; after a reload that changes one of them, or the files' directory or retention, the lines that follow carry the values now running, and the metrics count again from zero. Exported over OTLP, the resource comes from `opentelemetry-instrument` instead, and `OTEL_RESOURCE_ATTRIBUTES` sets it.

Each line is one export request in the [OTLP JSON encoding](https://opentelemetry.io/docs/specs/otlp/#json-protobuf-encoding), the format of OpenTelemetry's [file exporter](https://opentelemetry.io/docs/specs/otel/protocol/file-exporter/), written by the official [`opentelemetry-exporter-otlp-json-file`](https://pypi.org/project/opentelemetry-exporter-otlp-json-file/). Each file is rotated at midnight, like the log, into a compressed copy named after its day, such as `traces.jsonl.2026-11-14.gz`, and only `telemetry.opentelemetry.retention` days are kept ([Keep the files](#keep-the-files)). The OpenTelemetry Collector's [`otlpjsonfile` receiver](https://github.com/open-telemetry/opentelemetry-collector-contrib/tree/main/receiver/otlpjsonfilereceiver) can replay them into any backend later.

The count and the median of each step, in seconds, over every turn kept:

```bash
zcat -f ~/.local/state/aican/telemetry/traces.jsonl* | jq -s -r '[.[].resourceSpans[].scopeSpans[].spans[] | {name, s: (((.endTimeUnixNano | tonumber) - (.startTimeUnixNano | tonumber)) / 1e9)}] | group_by(.name)[] | (map(.s) | sort) as $d | "\(.[0].name)\t\($d | length)\t\($d[($d | length) / 2 | floor])"'
```

The median response latency, the wait you hear:

```bash
zcat -f ~/.local/state/aican/telemetry/traces.jsonl* | jq -s '[.[].resourceSpans[].scopeSpans[].spans[] | select(.name == "turn") | .attributes[] | select(.key == "response.latency") | .value.doubleValue] | sort | .[length / 2 | floor]'
```

What was said and what the bridge understood, one line each, oldest first, once `minimum_severity` keeps the [events](#events) that hold it:

```bash
zcat -f $(ls -tr ~/.local/state/aican/telemetry/logs.jsonl*) | jq -r '.resourceLogs[].scopeLogs[].logRecords[] | select(.eventName == "aican.utterance.forwarded") | (.attributes | map({(.key): .value}) | add) as $a | [$a["aican.utterance.text"].stringValue, ($a["aican.route.name"].stringValue // $a["aican.route.fallback"].stringValue // "-")] | @tsv'
```

`OTEL_SDK_DISABLED=true`, the SDK's standard switch, in the [bridge's environment](#one-tool-per-signal) turns the files off; the bridge still creates them, empty.

### Events

Each utterance forwarded to Claude, each acknowledgement played, and each reminder of text the agent left unsaid, is one [OpenTelemetry log record](https://opentelemetry.io/docs/specs/otel/logs/data-model/) named by its `eventName`, timed by its `timeUnixNano`, and given the [severity](https://opentelemetry.io/docs/specs/otel/logs/data-model/#field-severitynumber) of OpenTelemetry its content calls for, in `severityNumber` and `severityText` ([ADR-086](decisions/ADR-086-each-event-has-a-severity-and-those-below-a-minimum-are-dropped.md)): an event that holds the words you said, word for word, is a `TRACE`, one that holds the text the agent wrote, word for word, a `DEBUG`. The bridge only reports them; reading them, to build a corpus of what was said or to tune the routes, is left to tools outside it.

`telemetry.opentelemetry.minimum_severity` drops every event below it, in the files and over OTLP alike, and is `"info"` by default, so that none of these events is kept until you ask for them. To keep them all:

```toml
[telemetry.opentelemetry]
minimum_severity = "trace"
```

`"debug"` keeps the reminders without your words. A change applies at once, like the rest of `[telemetry]` ([Reload the settings](#reload-the-settings)); the traces and metrics are never dropped.

- `aican.utterance.forwarded`, when the words reach Claude: `aican.utterance.text`, the transcription, pieces said with pauses joined; `aican.utterance.interrupted`, whether they cut Claude's voice; `aican.voice.end_time_unix_nano`, the end of the last voice; `aican.route.name`, the route taken, left out when none is; `aican.route.fallback`, when no route is taken, the pool the acknowledgement came from instead, `neutral` or `neutral_question`; `aican.route.ranking`, the three closest routes, closest first, each a `route` and its cosine `score`. The words are forwarded before their acknowledgement is chosen, so the sentence played is told by the next event.
- `aican.acknowledgement.played`, when an acknowledgement is played: `aican.acknowledgement.sentence` and the `aican.utterance.text` it answers.
- `aican.acknowledgement.chosen`, with `acknowledgement.adapter = "claude_code"`, when the acknowledgement is chosen: the `aican.utterance.text`; `aican.acknowledgement.source`, `phrased` when the model wrote it or `routed` when the router gave it; `aican.acknowledgement.reason`, why the router gave it, such as `late`, `no phrase`, `markup`, `forbidden`, `unvoiced` or `kept by the router`; `aican.acknowledgement.sentence`, left out when none plays; and, in seconds, `aican.acknowledgement.wait.duration`, how long your words waited for it, `aican.acknowledgement.phrasing.duration`, how long the model took, and `aican.acknowledgement.voicing.duration`, how long its voice took, each left out when that step did not happen or had not ended.
- `aican.reminder.unsaid`, when a turn that wrote far more than it said is reminded to say it: `aican.reminder.said.characters` and `aican.reminder.written.characters`, the characters said aloud and written in the turn; `aican.reminder.ratio` and `aican.reminder.floor`, the threshold it crossed, more than `ratio` times as many characters written as said, and more than `floor` written once anything was said; `aican.reminder.text`, the whole text written in the turn, word for word. The reminder itself is logged as before; the event adds nothing to the log.

With `minimum_severity` at `"trace"`, these files hold what you said, and with `"debug"` or below what the agent wrote, word for word. They stay on the machine, in the XDG state directory, which backups usually leave out, unless you back it up yourself; `telemetry.opentelemetry.retention` bounds how long they are kept. With an OTLP endpoint set, the events kept go to the collector with the traces, and with them your words.

## Keep the files

The log and the files of `telemetry.opentelemetry.directory` are rotated each day at midnight, local time, by the standard library's [`TimedRotatingFileHandler`](https://docs.python.org/3/library/logging.handlers.html#timedrotatingfilehandler): the day's file is compressed with gzip into a copy named after its day, and a new file starts ([ADR-021](decisions/ADR-021-files-rotated-daily-and-kept-for-a-bounded-number-of-days.md)). A bridge stopped at midnight rotates at its first line of the next day it runs. `zcat -f` reads the compressed copies and the current file alike.

`log_retention` and `telemetry.opentelemetry.retention` set how many compressed days are kept, 30 by default, and `recording.retention` how many days of [recordings](#record-what-the-bridge-hears-and-plays), 7 by default: at each rotation, the oldest beyond that number are deleted. The count is of days the bridge ran, not of calendar days, so a bridge left unused for a week keeps its last 30 days of use. To keep everything, ask for it in words, since nothing then bounds the disk taken:

```toml
log_retention = "forever"

[telemetry.opentelemetry]
retention = "forever"
```

## Record what the bridge hears and plays

The bridge can keep the audio it hears from the speaker and the audio it sends, as WAV files, to listen again to a turn that went wrong or to measure how late its own voice comes back through the phone's microphone ([ADR-042](decisions/ADR-042-the-audio-heard-and-played-is-kept-by-a-sink-the-settings-plug-in.md)). It is off by default, and then nothing is plugged in and nothing is written. Turn it on in its own section:

```toml
[recording]
adapter = "files"
retention = 7
silence = 1.5
longest = 300.0
patience = 0.5
jitter = 0.06

[recording.files]
directory = "~/.local/state/aican/recordings"
heard = true
played = true
```

`heard` keeps what the transport receives from the speaker, before voice detection, so the sounds it dismisses are there too; `played` keeps what the bridge sends, mixed: its voice, the acknowledgements, the clips, the hold music and the tools' sound. Each stream is cut into takes, a take ending after `silence` seconds without sound, 1.5 by default, checked every `patience` seconds, or once it lasts `longest` seconds, five minutes by default, and each take is one WAV file, 16-bit mono at 48 kHz, named after the moment it started, to the millisecond, and its stream, in a folder per day: `2026-11-30/221503.120-heard.wav`, `2026-11-30/221503.904-played.wav`. Both streams are timed on the bridge's clock, and a pause inside a take keeps its length in the file, while a sound late by no more than `jitter`, 60 ms by default, follows the previous one, so a take played and its echo heard can be laid side by side. The log tells each take kept, `kept 221503.120-heard.wav: 3.2 s, longest gap 40 ms`.

The folders are made readable by you only, since they hold your voice. After each take, the days beyond `retention` are deleted, counted as for the log; `"forever"` keeps everything, at about 350 MB an hour of each stream. The audio never goes to the telemetry nor to Sentry. Neither listening nor speaking knows of the recording: the entry point taps the frames the transport receives and the frames the player sends, and hands a copy to it.

## Read what the agent says and does

Set `history = true` in `[agent_output]`, and the bridge keeps what you said to the agent, what it wrote and what it did, one file per conversation, in `~/.local/state/aican/history` ([ADR-082](decisions/ADR-082-what-the-agent-says-and-does-is-kept-a-few-days-and-sent-to-the-outputs-the-user-sets-up.md)). It is off by default, and nothing is then written. Each line is one message of ACP in JSON, a `session/update` notification, with its moment and the agent's working folder in `_meta`: the text the agent wrote, its tool calls with their commands and their results, and its replies said aloud, which are its calls to the `reply` tool. To read the last conversation again, with what was said and written:

```bash
cd ~/.local/state/aican/history
jq -r '.params.update | select(.content.text?) | "\(.sessionUpdate): \(.content.text)"' "$(ls -t | head -1)"
```

These files hold whatever the agent read and ran, secrets included, unlike the log. They are readable by you only, and each message is deleted after `agent_output.retention` days, 7 by default. `aican history clear` deletes them all at once, while the bridge runs or not; it leaves alone the agent's own transcripts, such as those Claude Code keeps in `~/.claude`.

The same messages can be sent elsewhere as they come, by the outputs you name, with the history or without it; none is by default, and a change needs a restart:

```toml
[agent_output]
adapters = ["file", "socket"]
history = true
retention = 7

[agent_output.file]
path = "~/said.jsonl"

[agent_output.socket]
path = "/run/user/1000/aican/agent-output.sock"
```

`file` appends each message to a file, which the bridge never purges. `socket` streams them on a Unix socket, at the path above when `[agent_output.socket]` gives none, to as many of your programs as connect to it, such as `socat -u UNIX-CONNECT:$XDG_RUNTIME_DIR/aican/agent-output.sock -`. Each gets the current conversation from its start, then what comes; without the history, only what comes. It may also send requests, one JSON-RPC object per line: `{"id": 1, "method": "session/list"}` lists the conversations kept, and `{"id": 2, "method": "session/load", "params": {"sessionId": "…"}}` tells one of them again, ended by the answer to the request. Only your account can connect, and nothing is open to the network. A program that reads too slowly is disconnected and can connect again; neither it nor an output that fails is ever heard in the call.

## Cancel the echo

Without headphones, the phone's microphone picks up what the bridge plays, its voice, the hold music, the clips and the sound of your programs, and sends it back some time later; voice detection then takes it for your voice, and cuts the reply. The bridge can take that echo out of what it hears before voice detection, with WebRTC's echo canceller through [LiveKit's Python SDK](https://github.com/livekit/python-sdks), the adapter of the package `aican-input-processor-livekit` ([ADR-052](decisions/ADR-052-the-sound-heard-goes-through-an-input-processing-stage-and-cancelling-the-echo-is-its-first-adapter.md)). It is off by default:

```toml
[transport.mumble]
reference_delay = 0.5

[input_processing]
adapter = "livekit"
jitter = 0.06

[input_processing.livekit]
stream_delay = 0.18
delay_estimator = "pyroomacoustics"

[input_processing.follow]
every = 0.25
window = 1.0
longest = 2.0
strength = 0.15
agreement = 0.05
```

Each sound heard is handed, as its reference, what the bridge played `reference_delay` seconds before it, a key of the table of the transport chosen since the delay of the echo depends on the transport, silence where it played nothing; both are laid on the bridge's clock as the [recording](#record-what-the-bridge-hears-and-plays) lays them, a sound late by no more than `jitter` following the previous one. WebRTC is told that the echo comes `stream_delay` seconds after that reference, at most 0.5 s, the most it takes, and finds the rest itself: `reference_delay` and `stream_delay` together are the whole delay of the echo, a median of about 0.68 s in the takes of 2026-11-30, not yet measured on a mobile network. All three apply at a [reload](#reload-the-settings); a new `stream_delay` builds a new canceller.

That delay changes: each time the phone starts playing again after a silence, and slowly while it plays, as the phone's clock drifts from the bridge's; it ranged from 0.55 to 1.25 s on 2026-11-30, and WebRTC loses the echo some 0.2 s away from the delay it is told. So the bridge follows it: every `every` seconds, in a worker thread, it correlates the last `window` seconds heard, before any processing, with what it played over them and up to `longest` seconds before, with the GCC-PHAT of [pyroomacoustics](https://github.com/LCAV/pyroomacoustics). An estimate whose peak reaches `strength` is trusted; once two in a row agree within `agreement` and differ from the delay followed by more, the reference moves to the new delay less `stream_delay`, and the log says `the echo now comes … ms after it was played`. The following starts from `reference_delay` and `stream_delay` added; `delay_estimator = "none"` keeps that delay fixed. To measure the delay on another network, turn the recording on: it keeps the sound as it was heard, before the echo is taken out, and a take heard while the bridge spoke, set beside the take played, shows how late the echo comes. Without that package, the settings are refused at start, since no adapter named `livekit` is installed. Nothing filters the words afterwards: what the cancellation lets through reaches Claude as your words.

## Export traces, metrics and the log

Nothing leaves the machine by default. With the `otel` extra installed and an OTLP endpoint set, the bridge exports instead of writing the files, to the collector of your choice:

- **one trace per turn**: a `turn` span from the end of your voice until your next words reach Claude, with a span for each step: `end of turn`, from the end of your voice until the bridge judges your sentence finished, then `transcription` by Whisper, for each piece of what you said, `settle` before your words are pushed, `claude` until its first reply, for each sentence its `first audio`, until the first piece of its voice, then its `synthesis` or `failed synthesis`, until the whole voice arrived or failed, both with the sentence's `rank` in the turn, from 0 for the first, and its length in `characters`, the synthesis with its `audio.duration` in seconds once some voice arrived, and each `playback`, from the first piece of a sentence to the end of its voice, cut where you interrupted; the turn tells whether it was `interrupted` and, once Claude's voice played, its `response.latency`, in seconds from the end of your last voice to the first sound of the reply, acknowledgements aside;
- **metrics**: `aican.turn.duration` and `aican.step.duration` by step, in seconds; `aican.response.latency`, the same response latency as the turns'; `aican.events`, the interruptions and the sounds dismissed as too short; `aican.audio.stall.duration`, the gaps in your audio reaching the bridge;
- **the process and the machine**: memory, CPU, threads, open files, garbage collection, and the machine's CPU, memory, disks and network, from OpenTelemetry's [system metrics instrumentation](https://opentelemetry-python-contrib.readthedocs.io/en/latest/instrumentation/system_metrics/system_metrics.html);
- **the [events](#events)** of each utterance forwarded and each acknowledgement played, as OTLP logs, so `OTEL_LOGS_EXPORTER=none` drops them too;
- **the log**, alongside the handlers of `[logging]` or the default log, which keep writing.

The bridge exports only when `OTEL_EXPORTER_OTLP_ENDPOINT`, or `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` or `OTEL_EXPORTER_OTLP_METRICS_ENDPOINT`, is set, or when `OTEL_TRACES_EXPORTER`, `OTEL_METRICS_EXPORTER` or `OTEL_LOGS_EXPORTER` names an exporter other than `none` ([ADR-013](decisions/ADR-013-telemetry-behind-a-port-and-the-otel-extra.md)); it then writes no file. The SDK, the exporters and the log handler come from [zero-code instrumentation](https://opentelemetry.io/docs/zero-code/python/): with an endpoint among the [tools' variables](#one-tool-per-signal), start the bridge with the `otel` extra and under `opentelemetry-instrument`, naming the service; `scripts/as-launched.sh` sets the variables the installed packages declare for their launch, which `aican service run` otherwise sets:

```bash
OTEL_SERVICE_NAME=aican ~/path/to/aican/scripts/as-launched.sh uv run --project ~/path/to/aican --all-packages --extra cuda --extra otel opentelemetry-instrument aican-bridge
```

For Prometheus to scrape the metrics without a collector, choose its exporter and turn off the signals with nowhere to go, since `opentelemetry-instrument` otherwise sends them over OTLP to `localhost:4317`; `OTEL_EXPORTER_PROMETHEUS_HOST` and `OTEL_EXPORTER_PROMETHEUS_PORT` move the endpoint:

```bash
OTEL_METRICS_EXPORTER=prometheus
OTEL_TRACES_EXPORTER=none
OTEL_LOGS_EXPORTER=none
```

## Report errors to Sentry

An error nobody expected stops the bridge, and is first written to the log with its traceback, as `stopped on an unexpected error`, so it reaches every handler of `[logging]`. The default formatter writes every level of nested exception groups, where Python's stops at ten, so the error at the bottom of the bridge's task groups is never cut off; a formatter of `[logging]` keeps that with `class = "aican.configuration.log_config.WholeTracebacks"`, as in the example above. With `aican-error-reporter-sentry` installed and `SENTRY_DSN` set, the [Sentry SDK](https://docs.sentry.io/platforms/python/) also sends every line logged at `ERROR` or above, with its traceback, as a Sentry event; `SENTRY_ENVIRONMENT` and `SENTRY_RELEASE` are read as usual.

A crash outside Python, in Whisper's CTranslate2, ONNX Runtime or the CUDA driver, raises no exception: [`faulthandler`](https://docs.python.org/3/library/faulthandler.html) writes the stack of every thread to `aican.crash`, next to the log, and the next start logs it at `ERROR` as `the previous run crashed outside Python`, so it reaches the log's handlers and Sentry too.

A bridge frozen without crashing is caught too: a task of the event loop beats several times per `hang_after`, and a watcher in a worker thread checks those beats as often; once the loop has missed them for longer than `hang_after`, the watcher writes the stack of every thread to the `.crash` file, without stopping the bridge, and the loop logs it at `WARNING` as `the bridge was blocked for over … s` once it resumes. The stacks are those of the moment the watcher noticed, up to a quarter of `hang_after` after the loop froze.

Nothing said reaches Sentry: the bridge turns off breadcrumbs, which would carry the lines logged before the error, transcripts and replies included, and the local variables of the traceback's frames.

## Add a language

The bridge speaks Arabic, Dutch, English, French, German, Hindi, Italian, Portuguese and Spanish, the nine languages Voxtral has voices for. Each one is two files in [`languages/`](../src/aican/configuration/languages), named after its ISO 639-1 code:

- `<code>.toml`: the ISO 639-1 code given to the speech recognizer, the default voice, the tool descriptions, the Whisper hallucinations to drop, the words of approval that do not cut the bridge, the `reply_openings`, the acknowledgements the bridge removes from the start of the agent's reply when a punctuation mark follows them at once, written as plain phrases and never as patterns, and the `reply_conjunctions` removed with them, such as « mais » in « Tu as raison, mais », both required, and the sixteen routes with their examples, acknowledgements and the thresholds of those that ask a closer match than `understanding.threshold`, as its description lists them; the presence route, marked `greets`, also gives the greeting, one of its sentences drawn at each start; the presence, thanks and compliment routes, marked `answers`, bring no hold music, since their acknowledgement fully answers them, and cancel the agent's turn when it plays first, but only for words of at most `understanding.answered_most_words` words: longer ones go to the agent as any others; the end route, marked `ends`, takes only a sentence of at least `understanding.end_least_words` words, heard with a confidence of at least `understanding.end_least_confidence`. A test asks for at least 15 examples per route, and for the same routes, in the same order, as French.
- `<code>.md`: the instructions the agent is given, through the bridge's `voice` server.

The acknowledgements of every language follow the same principles, which the speaker reviewed by ear in French:

- **Prudence**: an acknowledgement never commits to more than its route is sure of, such as an outcome or work done. In doubt, the neutral pool answers, with formulas that only say the message arrived and fit any message.
- **One formula per acknowledgement**, except a patience formula paired with an action, such as « Un instant, je regarde. », which tells both that the bridge heard and what comes next.
- **A sentence may belong to several routes**, such as « Je vérifie. » for a problem and for a question; the bridge never plays the same sentence twice in a row, whatever the route.
- **The greeting is drawn from the presence route**, since it answers the same need as « tu m'entends ? », and the first acknowledgement never repeats it.
- **« OK. » stays out of every pool**: Voxtral derails on it, and a test keeps it out.
- **Written, not translated**: as a speaker of the language would say them in a casual exchange, in about as many sentences per route as French, in the familiar register, as French uses « tu », in the gender of the voice the language is spoken with, in one variety per language, such as the Spanish of Spain, the Portuguese of Brazil or the light Modern Standard Arabic understood across the Arab world, and with the idioms of the language for the backchannels, thanks and stops rather than the French ones.

Only the French acknowledgements have been reviewed by a native speaker; the other languages were checked against the router and the tests alone.

To add one:

1. Add its code to `Language` in [`settings.py`](../src/aican/configuration/settings.py) and to `LANGUAGES` in `tests/configuration/test_language.py`.
2. Copy `en.toml` and `en.md` to `<code>.toml` and `<code>.md` and translate them; write the acknowledgements as a speaker of the language would say them, following the principles above, rather than word for word.
3. Add `tests/configuration/test_language_<code>.py`, after the other ones, with real sentences of that language for the routes and for words about stopping that must not stop.
4. Add `<code>.toml`, `<code>.md` and `*_<code>.py` to `[tool.typos.type.localized]` in `pyproject.toml`, so typos checks their names but not their content.
5. Try it with someone who speaks it, read the `understood '…' as <route> (<score>)` lines, and adjust the examples and the route thresholds.

Sentences are cut on Western punctuation, the Arabic question mark, the Devanagari full stop and the CJK marks, so Chinese and Japanese replies are already voiced one sentence at a time. A language Voxtral does not voice needs another speech server with the OpenAI speech API, such as [Kokoro-FastAPI](https://github.com/remsky/Kokoro-FastAPI): point `speech_synthesis.openai.url`, `speech_synthesis.openai.model` and `speech_synthesis.openai.voice` at it, and set `speech_synthesis.openai.health` to its health route, or leave it empty if it has none.

## The server certificate

The bridge trusts one certificate only: the server's, pinned like a known SSH host. It refuses anything older than TLS 1.2, and skips the host name check that a self-signed Murmur certificate cannot pass. Export the certificate once, and again whenever the server generates a new one:

```bash
openssl s_client -connect voice.example.org:64738 </dev/null 2>/dev/null \
  | openssl x509 -outform PEM > ~/.config/aican/server.pem
```

## The speaker's certificate

A Mumble user name proves nothing: anyone with the server password can take it. The Mumble transport names each person by the hash of the client certificate their app holds, and the bridge listens to the people listed in `listened` of `[transport.mumble]`; each transport's table holds its own `listened`, in the identifiers that transport gives. Left empty, it listens to everyone and warns at start. To find your hash, start the bridge with a hash that is not yours, connect from your phone and say something: the bridge ignores you and logs the hash to copy into `listened`.

```
ignored a transmission from 'you', speaker 6f0b58787b96ff978ba512c74a1c3ca4aabab441
```

```toml
[transport]
adapter = "mumble"

[transport.mumble]
listened = ["6f0b58787b96ff978ba512c74a1c3ca4aabab441"]
```
