# How it works

```mermaid
flowchart LR
    phone["Mumble app<br/>on the phone"]
    server["Mumble server"]
    subgraph machine["Your machine, with an NVIDIA GPU"]
        claude["Claude Code session"]
        bridge["Aican<br/>Silero, Whisper, MiniLM"]
        voxtral["Voxtral<br/>vLLM, systemd user unit"]
        hook["aican-tool-hook<br/>PreToolUse hook"]
        accepted["Your accepted tools<br/>MCP servers on stdio"]
        service["aican-serve-tool<br/>one per accepted D-Bus tool"]
        app["An application on D-Bus,<br/>such as VLC through MPRIS"]
        flag[("stop flag")]
        spoken["aican-spoken-hook<br/>UserPromptSubmit, PostToolUse of reply, play, end_session,<br/>and Stop hooks"]
        spokenflag[("spoken and result flags")]
        activity["aican-activity-hook<br/>UserPromptSubmit, PreToolUse, Stop, StopFailure,<br/>SessionEnd, SubagentStart, SubagentStop hooks"]
        tools["Any program that plays sound,<br/>such as a music player"]
        output["Aican outputs, one per entry<br/>programs, alarm, notification<br/>pw-record, PipeWire outputs<br/>the bridge creates and removes"]
        programs["Your own programs,<br/>such as a systemd timer"]
        reload["aican settings reload"]
        pidfile[("PID file")]
        config[("config.toml")]
    end
    api["Anthropic API"]
    app["Claude app"]

    phone <-->|"voice, Opus over TLS"| server
    server <-->|"voice, Opus over TLS<br/>pinned certificate"| bridge
    claude -->|"starts, MCP over stdio"| bridge
    claude -->|"starts, MCP over stdio"| accepted
    claude -->|"starts, MCP over stdio"| service
    service -->|"accepted calls on the session bus,<br/>or the launch of its desktop entry or of its launch command"| app
    bridge -->|"channel message"| claude
    claude -->|"reply, board and play tools"| bridge
    bridge -->|"reads a file Claude asks to play"| clips[("clips directories")]
    bridge -.->|"what it hears and plays, as WAV takes,<br/>only when the settings turn it on"| recordings[("recordings directory")]
    bridge -->|"creates, removes"| flag
    claude -->|"before each tool"| hook -->|"reads"| flag
    claude -->|"when a turn opens, after the main agent speaks,<br/>at the end of a turn"| spoken -->|"creates, reads, removes"| spokenflag
    spoken -->|"blocks once a turn whose text was not said,<br/>or that the end of a work opened and that said nothing"| claude
    claude -->|"turn or agent starts or ends,<br/>an agent calls a tool"| activity -->|"busy, idle, agent started, acted or finished,<br/>JSON lines over a Unix socket"| bridge
    bridge -->|"HTTP, one sentence at a time"| voxtral
    tools -->|"plays to the output of its channel"| output -->|"raw PCM over a pipe, one per entry"| bridge
    programs -->|"Cut, Announce<br/>D-Bus on the session bus"| bridge
    bridge -->|"pause and resume of the tools of a hushed channel,<br/>MPRIS on the session bus"| app
    bridge -->|"writes, holds locked, removes"| pidfile
    reload -->|"reads"| pidfile
    reload -->|"SIGHUP"| bridge
    bridge -->|"reads again on SIGHUP"| config
    claude <-->|"HTTPS"| api
    app -.->|"Remote Control, optional"| claude
```

1. **Your Mumble app** sends your voice to a Mumble server.
2. **The bridge** listens to the people named in `transport.listened`, by the identifier the transport gives them: with Mumble, the hash of their client certificate. A sound counts as voice when it is loud enough and [Silero VAD](https://github.com/snakers4/silero-vad) recognises speech in it, or recognises it within `voice_activity.voice_lag` after it, since its score rises only once the vowel of a short word such as « stop » is already over; so a loud noise alone is neither transcribed nor taken for an interruption. Before that, with `livekit` as `input_processing.adapter`, WebRTC's echo canceller takes out of what is heard the bridge's own sound coming back through the phone's microphone, set against what the bridge played as long before as the echo comes back, a delay the bridge follows as it changes, so that its echo is not taken for your voice ([ADR-052](decisions/ADR-052-the-sound-heard-goes-through-an-input-processing-stage-and-cancelling-the-echo-is-its-first-adapter.md), [ADR-058](decisions/ADR-058-the-bridge-follows-the-delay-of-the-echo-with-gcc-phat-from-pyroomacoustics.md)). Silero's model, 2 MB, is downloaded from its repository at a pinned commit and checked against its SHA-256 on first start. About 0.8 s of silence ends a sentence; with `smart_turn` as `end_of_turn.adapter`, [Smart Turn](https://github.com/pipecat-ai/smart-turn) judges from the audio after a 0.2 s pause whether you have finished: it ends the sentence there when you have, and waits up to 2 s of silence when you have not.
3. **Whisper**, through [faster-whisper](https://github.com/SYSTRAN/faster-whisper) on the GPU, transcribes the sentence. The words are never compared with what the bridge said: words of yours that repeat a sentence of the bridge, such as an order it just confirmed, reach Claude or the tool they order like any other. Without headphones, the echo of the bridge's own voice is taken out of the sound before voice detection, by the [input processing](configuration.md#cancel-the-echo), and only there ([ADR-034](decisions/ADR-034-the-text-stages-before-the-agent-share-one-shape-and-none-of-them-filters-the-bridges-own-words.md)).
4. **The `voice` channel** pushes the text into the Claude Code session once you have kept silent for `end_of_turn.settle` since the end of your voice, 1.2 s by default: speaking again within it holds the words back, and the sentences said with pauses reach Claude as one message, so Claude neither hears nor answers half a thought ([ADR-012](decisions/ADR-012-words-wait-for-the-speakers-silence-before-reaching-claude.md)). With them, the bridge plays a short acknowledgement in Claude's voice, without waiting for Claude: none if Claude is still voicing or saying a reply, or if one already played since Claude last replied, otherwise one suited to what you said: a small multilingual model, MiniLM, turns your words into a vector of their meaning and compares it with the example sentences of fourteen routes set in one TOML file per language in [`languages/`](../src/aican/configuration/languages), such as a request, a question, a reported problem, an unfinished sentence, a compliment, a yes that launches an action or one that only agrees, or a stop; the closest route above its threshold gives one of its sentences, a neutral one that only says the message arrived plays when no route is close enough, or, when the words end with a question mark, one that only says the bridge looks into it, such as « Je regarde. », and the same sentence never plays twice in a row, even from two routes ([ADR-010](decisions/ADR-010-semantic-routing-chooses-the-acknowledgement-and-detects-a-stop.md)). The sentences are synthesized once, when Voxtral is ready, kept in memory, and cached on disk under `cache_directory`, so later starts do not voice them again. Your words reach Claude as soon as you stayed silent, never held back for the acknowledgement, which is chosen at the same time and never reaches Claude: the instructions tell Claude that the bridge acknowledges every message itself, so that it never acknowledges receipt. The acknowledgement and Claude's reply then race: one ready before any of the reply is heard plays, and the reply waits for its end; a reply heard first makes it useless, and it is dropped, as it is when you speak again or a program cuts the bridge off before it is ready. An announcement or a notification waits for it, so that it still comes first, and nothing is told to Claude when no acknowledgement can be made. Words the acknowledgement fully answers, presence, thanks and compliment, reach Claude too: when their acknowledgement plays before Claude replied, the bridge cancels Claude's turn, with ACP's `session/cancel`, and drops whatever Claude says until that turn is over; when Claude replied first, both are heard. Claude Code cannot cancel a turn, so with it only the reply is dropped. With `acknowledgement.adapter = "claude_code"`, a Claude model may write it instead, as [Acknowledgements written by Claude](configuration.md#acknowledgements-written-by-claude) says.
   When your words ask to stop, such as « stop », « laisse tomber » or « ne fais pas ça », the bridge creates the file `assistant.claude_code.stop_flag`, and the next sentence that does not ask to stop removes it. While it exists, `aican-tool-hook`, a `PreToolUse` hook the launcher registers, refuses Claude and its agents every tool but `reply`, `TaskStop`, `ToolSearch`, which loads `TaskStop` when Claude Code defers it, `SubagentHandback`, with which a stopped agent hands back what it did, and the tools of your accepted applications, so Claude stops from its next tool call; a tool already running still runs to its end ([ADR-050](decisions/ADR-050-a-stop-lets-taskstop-be-loaded-and-a-stopped-agent-hand-back.md)). The router hears the verb, not what it is aimed at, so « Tu peux l'arrêter, c'est bon », said of a video playing, is taken as a stop and acknowledged as one; your applications' tools stay allowed so that Claude can still stop the one you meant ([ADR-051](decisions/ADR-051-a-stop-spares-the-tools-of-the-users-applications.md)).
   Claude itself only talks and hands out work, so that you can keep talking while the work goes on ([ADR-015](decisions/ADR-015-the-main-agent-delegates-in-voice-sessions.md)): the instructions tell it to hand every task that is not instant to a background agent and end its turn at once, and the same hook enforces it. It refuses the main agent every tool but speaking (`reply`, `end_session`, `play`), starting and steering agents (`Agent`, `SendMessage`, `TaskStop`, `ListAgents`, `Workflow`, and the bridge's `board` and `stop_clip`), reading (`Read`, `Grep`, `Glob`), loading tools and skills (`ToolSearch`, `Skill`), scheduling (`ScheduleWakeup`, `CronCreate`, `CronList`, `CronDelete`) and the task list (`TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate`, `TodoWrite`), with a reason that tells it to delegate; the agents it starts keep every tool. Claude Code marks an agent's tool call with an `agent_id`, absent from the main agent's. This holds in every session the launcher starts, even when you type; to let Claude work by itself, start Claude Code without the launcher.
   Music fills the wait whenever Claude works and stays silent, without Claude having to say so ([ADR-014](decisions/ADR-014-claude-codes-hooks-tell-when-claude-works.md)). Claude works from the moment your words are pushed to it, or from a turn Claude Code starts on its own, such as a background agent reporting back, until Claude Code's `Stop` hook reports no agent left in the background, or `StopFailure` or `SessionEnd` runs, and on after that as long as the board below shows an agent at work, such as the subagents an ACP agent leaves running once its turn is done, until the last one finishes, the music coming back when one of them starts or resumes after that: shells and monitors left in the background do not count, so the music plays only while the board can show an agent at work: `aican-activity-hook`, which the launcher registers on those hooks and on `UserPromptSubmit`, tells the bridge over the Unix socket `assistant.claude_code.activity_socket`. The music starts `hold_music.delay`, 2 s by default, after any voice still playing ends, rises over `hold_music.fade_in`, waits while you speak, while your words wait to reach Claude, and after an acknowledgement or announcement until its end, and never starts twice. Once it plays, nothing but Claude being done with no agent left at work, or a cut, stops it: under a voice, yours or the bridge's, a clip or the sound of your programs, it goes down in the mix and comes back up after a quiet time, as the sound of your programs does, read only as far as it is heard, so that it resumes where it was ([ADR-053](decisions/ADR-053-every-sound-below-the-voice-goes-down-by-its-priority-in-the-mix-and-pauses-at-nothing.md)). When Claude is done it falls over `hold_music.fade_out`, and the next hold picks up the track where it left off. By default, it is a file shipped with the bridge, “A cup of tea” by TAD, looped; `hold_music.adapter` picks another, with its settings in `[hold_music.<adapter>]`, and `adapter = "none"` in `[hold_music]` plays no music at all. The music is read through the audio source port that `play` also uses, whose adapters are packages of their own, `aican-audio-source-file`, `-folder`, `-stream` and `-subsonic`, and decoded as it plays, a little ahead: a file loops at its end; a folder plays its tracks, subfolders included, in a shuffled order, reshuffled after each pass, the first of a pass never the last of the one before; a stream, an HTTP or HTTPS address such as an Icecast or Shoutcast radio in `[hold_music.stream]`, cannot be resumed, so it is opened at each hold and closed when the hold ends, gives up after `timeout`, 10 s by default, to open or to read, and is reconnected by FFmpeg within as long when it drops. A Subsonic server, such as Navidrome, gives songs drawn at random from its library, [set as below](configuration.md#hold-music-from-a-subsonic-server). A source that gives no audio, or a track that fails before any sound, leaves the rest of the hold silent and is logged as `hold music silent`; a track cut after its first sound gives way to the next one. After an interrupt with Escape, Claude Code runs no `Stop` hook, so the music goes on until you speak or the next turn ends. Words whose acknowledgement fully answers them, those of the routes marked `answers` in the language file, presence, thanks and compliment, such as « Tu m'entends ? » answered by « Je t'entends. », give Claude nothing to do, and bring no music, unless Claude was already at work, they were said in pieces, or you cut Claude off with them.
   Until one of Claude Code's hooks has told the bridge that Claude works or is done, the bridge cannot know that the session takes your words: Claude Code may still wait on its screen for a confirmation, such as the warning that `--dangerously-load-development-channels` shows at every launch, while the `voice` channel already runs. Words that reach such a session and get no hook within `assistant.claude_code.unanswered_after`, 10 s by default, stop the hold music and get the language file's `unanswered` sentence instead, « Claude ne répond pas : la session attend sans doute une confirmation sur l'écran de l'ordinateur. » in French, voiced like a reply; the next words wait again, and the session takes them all once it is confirmed. Once a hook has been heard, words Claude Code does not take at once are only queued behind its turn, and the bridge says nothing.
   The bridge also keeps the board of the agents at work, as a dashboard would on a screen ([ADR-016](decisions/ADR-016-the-bridge-keeps-and-speaks-the-board-of-agents.md)). The same hook, registered on `SubagentStart` and `SubagentStop` too, tells it each agent that starts, with its id and type, and each one that finishes, with its last message; Claude Code waits for it on these two, so that a stop and the start that follows it arrive in order. An agent resumed with `SendMessage` stops then starts again: its entry goes back to work with its first start time and a count of its resumes. An agent without a type, or one never seen starting, such as Claude Code's internal agents, is not counted. The background tasks listed on `Stop` and `SubagentStop` give each agent the description of its task, and heal the board ([ADR-020](decisions/ADR-020-the-board-of-agents-heals-and-says-when-it-cannot-be-trusted.md)): a background agent no longer listed is finished, and a listed one the board never heard of is added. The same hook, registered on `PreToolUse` beside the tool hook but run in the background, tells the bridge each tool call of an agent, which Claude Code marks with the agent's `agent_id` ([ADR-023](decisions/ADR-023-the-board-tells-each-agents-latest-action.md)): a short action, stamped when the hook runs, such as the command's own `description` (« Watch the CI »), `Read board.py`, `WebFetch code.claude.com` or `Agent Find the endpoints`, never a command, a path, an address or a file's content, on one line of at most 120 characters. Claude reads the board with the `board` tool, which returns the agents at work, since when and on what, with their latest action, its moment and the count of actions, so that it can say what a task is doing right now, and the twenty latest that finished with their last message, so it can say what runs even after its context was summarized. The board also says whether it can be trusted: when no hook told the bridge that Claude was busy within 30 s of a message forwarded to it, the hooks may be failing, and the tool answers `"reliable": false` with the reason until the next stop that lists the tasks. Each time the number of agents at work changes and is two or more, going up or down, the bridge says how many tasks are in progress, only as a count and never what they do, such as « Deux tâches en cours. » or « Plus de dix tâches en cours. »; one agent at work, or none, is never announced, since the hold music already tells it. The sentences, for two to ten tasks and beyond, are in each language's TOML file, voiced at startup and cached like the acknowledgements. An announcement never cuts a voice: it waits for the end of Claude's reply and of your words, says only the latest count when several changes came meanwhile, drops it when the count fell below two meanwhile, and the hold music goes down under it.
5. **Claude** answers with the `reply` tool, and **[Voxtral](https://huggingface.co/mistralai/Voxtral-4B-TTS-2603)** speaks the answer, sentence by sentence. The bridge asks the speech server to stream each sentence's voice as raw PCM, and plays each piece as it arrives, about 0.15 s after asking, whatever the length of the sentence; the next sentence is asked for once the whole voice of this one has arrived ([ADR-024](decisions/ADR-024-the-bridge-plays-the-voice-as-the-speech-server-streams-it.md)). Each piece goes through the post-processing of the voice, which paces it to `post_processing.speed` with FFmpeg's `atempo` filter, then, when `post_processing.compressor.enabled` is set, narrows the gap between its loud and soft parts with FFmpeg's `acompressor`, at the server's rate, before it is resampled to Mumble's 48 kHz ([ADR-039](decisions/ADR-039-the-voice-goes-through-a-post-processing-port-and-its-speed-is-one-of-its-effects.md), [ADR-059](decisions/ADR-059-the-post-processing-may-compress-the-voice-with-ffmpegs-acompressor.md)); the acknowledgements and announcements, voiced once at startup, are asked for whole. Each sentence is voiced whole, the first one included, since its first sound comes as soon with a long sentence as with a short one.
   Only what Claude says is heard, so a turn of the main agent that ends with text and called neither `reply`, `play` nor `end_session` is refused once ([ADR-065](decisions/ADR-065-a-turn-that-ends-with-text-claude-did-not-say-is-refused-once.md)): `aican-spoken-hook`, which the launcher registers on `UserPromptSubmit`, on `PostToolUse` of these three tools and on `Stop`, removes the file `assistant.claude_code.spoken_flag` when a turn opens, creates it when the main agent speaks, and at the end of the turn removes it and, when it was missing and the turn wrote text, keeps the turn going with a reason, in the session's language, that asks Claude to say it with `reply`, or to end without writing anything when it chose to stay silent. A turn that the end of a background work opens, a task's notification or a subagent's hand-back, must say something even when it wrote nothing ([ADR-069](decisions/ADR-069-a-turn-opened-by-the-end-of-a-work-that-said-nothing-is-refused-once.md)): the hook marks it with the file `assistant.claude_code.result_flag`, and when such a turn ends without speaking, the reason asks Claude to say the result of a work that is over, whether it succeeded, failed or was stopped, and to end without writing anything when it was only a step. The stop that follows is never refused, so a turn is held back once at most.
   Claude can also let you hear an audio file, such as a recording or samples to compare, with the `play` tool: an absolute `path` and an optional `label`, a few words said just before the file ([ADR-019](decisions/ADR-019-claude-plays-audio-files-from-one-directory.md), [ADR-032](decisions/ADR-032-claude-plays-clips-streamed-from-a-list-of-directories.md)). The clips come from an audio source with the folder as its adapter, the same port the hold music reads: the bridge plays only a file inside one of `clips.source.folder.directories`, `~/.local/state/aican/clips` alone by default, once its path is resolved with links followed, with an audio suffix (`.aac`, `.flac`, `.m4a`, `.mp3`, `.ogg`, `.opus`, `.wav`), and whose first sound FFmpeg decodes; otherwise the tool answers with the reason, for Claude to fix its call. Its size and length are not limited: when its turn comes, the file is decoded as it plays, in pieces of half a second sent at most five seconds ahead of what was heard, and it takes its turn like a sentence of a reply, after what Claude still has to say. It plays on a channel of its own, above the sound of your programs and the hold music, which go down to nothing under it, and Claude's next sentence waits for its end. When you speak over it, it is not cut: the bridge sets it aside where it was, with what Claude still had to say after it. The acknowledgement of your words and Claude's answer are said at once; once nobody speaks, the answer is said and Claude's turn is over, the clip plays on from where it was, then the sentences that waited for it. A noise lets it play on as soon as you are quiet. « stop » stops it, as it stops Claude's voice, and so does asking Claude in your own words, which it does with its `stop_clip` tool; the sentences that waited for the clip then follow at once ([ADR-053](decisions/ADR-053-every-sound-below-the-voice-goes-down-by-its-priority-in-the-mix-and-pauses-at-nothing.md)). The tool's description gives Claude the directories, and the instructions tell it to have a file copied into one of them first.

The sound of your own tools, such as a music player, comes into the call too, with nothing proper to any of them ([ADR-035](decisions/ADR-035-the-sound-of-the-users-tools-comes-back-through-an-output-the-bridge-creates-and-goes-down-under-every-voice.md)). Three channels of the mix have an entry an outside program reaches, `programs`, `alarm` and `notification`, and each tool of `[[tools]]` declares its `channel`, `programs` by default ([ADR-067](decisions/ADR-067-every-sound-travels-on-a-channel-of-its-kind-with-its-priority-gain-and-behaviour-during-a-pause.md)). At start, the PipeWire adapter runs PipeWire's `pw-record` as an audio output of its own per entry, named `aican.programs`, `aican.alarm` and `aican.notification`, with the lowest priority, so none becomes the default; the programs' output is always there, the alarm's and the notification's only when a tool is declared on them. The outputs go away when the bridge stops, and nothing needs setting up on the machine. Each recorder runs under util-linux's `setpriv --pdeathsig SIGKILL`, so the kernel ends it as soon as the bridge does, even when the bridge is killed, and a recorder of an earlier bridge that still holds one of these outputs is stopped at start and replaced. Whatever a program plays to an output, chosen in its own settings or the desktop's, or given in `PULSE_SINK` to an application the bridge launches, the output of its declared channel, as [An application on D-Bus](configuration.md#an-application-on-d-bus) says, reaches you on that channel of the mix; the bridge's voice never goes through it, and silence is not sent. The bridge, not the program, sets the channel's priority, and only a tool declared on the alarm or notification channel is pointed at its output; a program that picks an output by itself is not stopped, since PipeWire tells the bridge no reliable process for it. `tool_sound.pipewire.targets` takes the sound of an existing output for an entry instead, and `tool_sound.adapter = "none"` leaves it out. Every sound the bridge mixes travels on a channel of its kind, whose priority the bridge sets, the same rule moving each one below the voice ([ADR-053](decisions/ADR-053-every-sound-below-the-voice-goes-down-by-its-priority-in-the-mix-and-pauses-at-nothing.md), [ADR-067](decisions/ADR-067-every-sound-travels-on-a-channel-of-its-kind-with-its-priority-gain-and-behaviour-during-a-pause.md)): `voice`, yours and the bridge's, its acknowledgements, announcements and notifications said included, first; then `alarm`; then `notification`; then `clip`, what Claude plays; then `programs`, the sound of your programs; then `hold_music`. The alarm and notification channels carry no sound of the bridge yet: they are ready for a ring and a beep. Each channel plays at its own `gain` in `[channels.<channel>]`, 0.3 for the hold music and 1 for the others by default, and the voice's moves by steps when you ask the bridge to speak louder or softer, as [Direct orders](configuration.md#direct-orders) says, and declares in `during_pause` what it will do while listening is paused, which no switch turns on yet (#122): `passes`, the alarm's; `waits`, where it was, the voice's, the notification's, the clip's and the programs'; or `goes_on_unheard`, the hold music's alone, which is only there to fill the wait. Whenever a sound of a higher priority plays, or you speak, a lower one goes down at once to `ducking.lowered` of its level within `ducking.drop`, 0.3 within 0.15 s by default, then fades on to nothing within `ducking.fade`, 5 s, as it lasts; once they have all been quiet for `ducking.quiet`, 0.5 s, it comes back up within `ducking.rise`, 1.5 s. So the hold music falls silent under the sound of your programs, and both under a clip. Your voice counts from the first sound voice detection keeps, before it is long enough to cut Claude off, until your sentence ends or is dismissed as noise. A clip, which plays in turn, falls straight to nothing within `ducking.drop` instead, so that it pauses as soon as you speak. At nothing, a sound that can resume, the hold music or a clip, pauses and plays on from where it was; the sound of your programs is live: at nothing, or while listening is paused if its channel `waits`, the bridge pauses over MPRIS the tools declared on its channel that play, and resumes only those it paused once the channel is heard again; a program it does not know keeps playing unheard. Cutting Claude off, or asking it to stop, stops the bridge's voice and its clip, never that sound nor the hold music. This assumes a headset or a close microphone: a microphone that hears the music from loudspeakers may take singing for your voice and keep it down.

Your own programs, such as a timer that rings or a task that ends, can cut the bridge off or have it say a notification, through its interface `io.github.tin_can_agents.Aican` on your session bus, which only your own session reaches ([ADR-046](decisions/ADR-046-the-users-programs-drive-the-bridge-on-the-session-bus-and-the-bridge-sets-the-priority-of-what-is-heard.md); see [Local control](configuration.md#local-control)). A cut stops at once Claude's voice, what it still had to say, the synthesis under way, the acknowledgements and announcements, and the hold music, and nothing of it comes back; as after a spoken stop, Claude's tools are refused until your next words, and Claude is told, in a fixed sentence of the language file, whether you missed the end of its reply, and asked to stop its work and wait for you. A notification is a sentence and a kind, such as `timer` or `task`: the bridge voices it at once and says it at the first pause, once nobody speaks, your words have reached Claude and Claude has nothing left to say, never over a voice; the hold music goes down under it, and your words cut it as they cut an acknowledgement. What is heard has its priorities set by the bridge from the kind of sound, never by the program: your voice and Claude's first, then the notifications, which wait for a pause, then a clip, the sound of your tools and the hold music, which go down under them. A notification that finds no pause within the delay of its kind, set in `local_control.notifications`, or whose voice fails, is never said. Claude is told the kind of each notification said, so it does not repeat it, or never said, so it can tell you one came; never its words.

Speaking while Claude talks cuts its voice: the bridge pauses the reply, and closes the stream of the sentence still arriving, so the server stops voicing it. If what interrupted was only noise, the reply resumes; if you said something, the rest of the reply is dropped and your words reach Claude marked as an interruption. A reply you have not heard a sound of yet is not cut: it waits for the end of your words and plays after them. A word as short as « stop » holds less voice than `voice_activity.barge_in`, so it does not cut Claude off as you say it: once transcribed and understood as a stop, it cuts the voice itself and drops the rest of the reply. Even a sound dismissed as too short, holding too little voice or none, is transcribed, and reaches Claude only when it asks to stop, so that a quick « stop » is never lost ([ADR-070](decisions/ADR-070-a-dismissed-sound-is-transcribed-and-reaches-the-conversation-only-when-it-asks-to-stop.md)). Any other short word does the same once transcribed, about 0.7 s after you stop speaking, the end of turn and Whisper's time, and up to `end_of_turn.smart_turn.unfinished_silence` later when Smart Turn judges it unfinished, such as « ou alors… »; it also stops an acknowledgement or announcement still playing, while the hold music only goes down under your voice. A word of approval, one or several of the list `approvals` of the language's TOML file in [`languages/`](../src/aican/configuration/languages), such as « oui », « hm » or « d'accord », cuts nothing: it reaches Claude like any words, and the next sentence of the reply waits for it. A voice detected after a first short word still cuts what plays. Your voice alone never cuts an acknowledgement or an announcement, since its own echo without headphones would: your words do, once transcribed; the reply that follows them waits for their end ([ADR-037](decisions/ADR-037-a-short-word-cuts-what-the-bridge-plays-unless-it-approves.md)). Claude's work in progress goes on either way.

Saying the session is over, in your own words, ends it: Claude calls the `end_session` tool with a goodbye, asking you to confirm when in doubt; the bridge says the goodbye after any reply still to come, then sends SIGTERM to the process ID `claude-voice.sh` passes as `AICAN_ASSISTANT__CLAUDE_CODE__CLAUDE_PID`, its own, and the launcher passes it on to Claude Code; the bridge ends with it. Speaking over the goodbye keeps the session going. `claude-voice.sh --continue` resumes the conversation later ([ADR-011](decisions/ADR-011-a-goodbye-ends-claude-code-with-sigterm.md)).

```mermaid
sequenceDiagram
    actor you as You
    participant bridge as Aican
    participant claude as Claude Code
    participant voxtral as Voxtral

    opt Voxtral does not answer when the session starts
        bridge->>voxtral: queue its unit, without waiting
        bridge->>you: the voice is starting, recorded at an earlier start, then the startup music
        Note over bridge: what you say is dropped:<br/>nothing reaches Claude, no order runs
        voxtral-->>bridge: health answers, then a first sentence is voiced
        bridge->>you: ready to start, then the greeting, in the voice
    end
    you->>bridge: speak
    Note over bridge: Silero hears voice,<br/>Smart Turn after a short pause,<br/>or 0.8 s of silence, ends the sentence
    bridge->>bridge: Whisper transcribes
    opt you go on within end_of_turn.settle
        you->>bridge: speak again
        bridge->>bridge: Whisper transcribes, joins the pieces
    end
    par once you stayed silent
        bridge->>claude: channel message, the words alone
    and
        bridge->>you: acknowledgement, recorded at startup, unless the reply is heard first
    end
    claude->>bridge: reply tool
    loop each sentence
        bridge->>voxtral: synthesize, streamed
        loop each piece of the voice
            voxtral-->>bridge: speech
            bridge->>you: play, paced and resampled
        end
    end
    opt Claude works and stays silent, unless the acknowledgement answered you
        bridge->>you: hold music, until Claude is done
        Note over bridge: never started while you speak, never started twice;<br/>down under every voice, clip or program, back up after a quiet time
    end
    opt no hook heard yet from Claude Code, within assistant.claude_code.unanswered_after
        bridge->>you: Claude does not answer, a confirmation probably waits on its screen
    end
    claude-->>bridge: hooks: busy, then idle once no agent is left in the background
    opt an agent calls a tool
        claude-->>bridge: hook, not waited for: agent acted, with a short action and its moment
    end
    opt an agent starts or finishes
        claude-->>bridge: hooks: agent started, or finished with its last message
        bridge->>you: how many tasks are in progress, when two or more, recorded at startup, once nobody speaks
    end
    opt Claude lets you hear an audio file
        claude->>bridge: play tool, a path in a clips directory and a label
        bridge-->>claude: sent, or why the file is refused
        bridge->>you: the label, then the file streamed as it is decoded, after what Claude still has to say
        Note over bridge: paused while you speak, played on from where it was once you are quiet;<br/>only a stop stops it
    end
    opt a program plays to the bridge's output
        bridge->>you: its sound, under the voice and the clips
        Note over bridge: down quickly as soon as you or the bridge speak or a clip plays,<br/>fading on as it lasts, back up after a quiet time
    end
    opt you ask what runs
        claude->>bridge: board tool
        bridge-->>claude: agents at work with their latest action, and finished
    end
    opt a program of yours cuts the bridge off, on the session bus
        Note over bridge: Claude's voice, what it still had to say,<br/>the clips and the hold music stop; the stop flag is created
        bridge->>claude: channel message of the bridge: what was cut, stop the work and wait
    end
    opt a program of yours asks to say a notification of a kind, on the session bus
        bridge->>voxtral: synthesize the sentence at once
        Note over bridge: waits for the first pause: nobody speaks,<br/>your words have gone, Claude has nothing left to say
        bridge->>you: the notification, the hold music going down under it
        bridge->>claude: channel message of the bridge: a notification of that kind was said, or never was within its delay
    end
    opt you speak while Claude talks
        bridge->>bridge: pause the reply
        alt only noise
            bridge->>you: resume the reply
        else words
            bridge->>claude: channel message, marked as an interruption
            Note over bridge: the rest of the reply is dropped
        end
    end
    opt you say a short word while the bridge talks or plays, too briefly to cut it off
        bridge->>bridge: Whisper transcribes it
        alt a word of approval of the language, such as « oui » or « hm »
            Note over bridge: the voice and the hold music go on
        else any other word
            Note over bridge: the voice, an acknowledgement or announcement stop,<br/>the hold music goes down; the rest of the reply is dropped
            bridge->>claude: channel message, marked as an interruption if it cut the reply
        end
    end
    opt you give an order to one of your tools or to a channel, such as « pause VLC » or « pause la musique »
        bridge->>bridge: Whisper transcribes, the order is recognised from the accepted sheets
        Note over bridge: Claude's voice is not cut, even by « stop VLC » or « arrête l'alarme »
        bridge->>bridge: once you stayed silent, run the command on the session bus
        alt done
            bridge->>you: what was done, recorded at startup, such as « Musique en pause. »
            Note over bridge: Claude takes no turn
        else not runnable or failed
            bridge->>claude: channel message, with what failed in order_failed
        end
    end
    opt you ask to stop while Claude talks, too briefly to cut it off
        bridge->>bridge: Whisper transcribes, even a sound dismissed as too short, the stop route matches
        Note over bridge: the voice stops, the rest of the reply is dropped
        bridge->>claude: channel message, marked as an interruption
    end
    opt you change the voice and run aican settings reload
        bridge->>voxtral: one sentence in the new voice
        alt refused, such as a model Voxtral does not serve
            Note over bridge: the running voice stays, the log says why
        else voiced
            bridge->>voxtral: every acknowledgement and announcement again, in the background
            Note over bridge: the old voice and clips play until the whole set is ready,<br/>then the new ones are taken once nothing is said, heard or held
        end
    end
```
