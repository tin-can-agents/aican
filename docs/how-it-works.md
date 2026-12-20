# How it works

```mermaid
flowchart LR
    phone["Mumble app<br/>on the phone"]
    server["Mumble server"]
    subgraph machine["Your machine, with an NVIDIA GPU"]
        bridge["Aican<br/>Silero, Whisper, MiniLM"]
        agent["The agent, such as Claude Code<br/>through claude-agent-acp"]
        voxtral["Voxtral<br/>vLLM, systemd user unit"]
        accepted["Your accepted tools<br/>MCP servers on stdio"]
        service["aican-serve-tool<br/>one per accepted D-Bus tool"]
        app["An application on D-Bus,<br/>such as VLC through MPRIS"]
        tools["Any program that plays sound,<br/>such as a music player"]
        output["Aican outputs, one per entry<br/>programs, alarm, notification<br/>pw-record, PipeWire outputs<br/>the bridge creates and removes"]
        programs["Your own programs,<br/>such as a systemd timer"]
        reload["aican settings reload"]
        pidfile[("PID file")]
        config[("config.toml")]
        sessionfile[("session file")]
    end
    api["The agent's model,<br/>such as the Anthropic API"]

    phone <-->|"voice, Opus over TLS"| server
    server <-->|"voice, Opus over TLS<br/>pinned certificate"| bridge
    bridge -->|"starts, ACP over stdio"| agent
    agent -->|"starts, MCP over stdio"| accepted
    agent -->|"starts, MCP over stdio"| service
    service -->|"accepted calls on the session bus,<br/>or the launch of its desktop entry or of its launch command"| app
    bridge -->|"session/prompt with your words,<br/>session/cancel on a stop"| agent
    agent -->|"turns, child sessions and their tool calls,<br/>permission requests"| bridge
    agent -->|"reply, end_session, board, play, stop_clip,<br/>listen and control_listening,<br/>MCP over ACP or over HTTP on 127.0.0.1"| bridge
    bridge -->|"reads a file the agent asks to play"| clips[("clips directories")]
    bridge -.->|"what it hears and plays, as WAV takes,<br/>only when the settings turn it on"| recordings[("recordings directory")]
    bridge -.->|"what the agent says and does, for a few days,<br/>only when the settings turn it on"| history[("history of the conversations")]
    clear["aican history clear"] -->|"deletes"| history
    bridge -.->|"the same, as it comes,<br/>only to the outputs the settings name"| followers["A file or a Unix socket"]
    bridge -->|"keeps the id of the agent's session"| sessionfile
    bridge -->|"HTTP, one sentence at a time"| voxtral
    tools -->|"plays to the output of its channel"| output -->|"raw PCM over a pipe, one per entry"| bridge
    programs -->|"Cut, Announce, Resume<br/>D-Bus on the session bus"| bridge
    bridge -->|"pause and resume of the tools of a hushed channel,<br/>MPRIS on the session bus"| app
    bridge -->|"writes, holds locked, removes"| pidfile
    reload -->|"reads"| pidfile
    reload -->|"SIGHUP"| bridge
    bridge -->|"reads again on SIGHUP"| config
    agent <-->|"HTTPS"| api
```

1. **Your Mumble app** sends your voice to a Mumble server.
2. **The bridge** listens to the people named in `listened` of the transport's table, such as `[transport.mumble]`, by the identifier the transport gives them: with Mumble, the hash of their client certificate. A sound counts as voice when it is loud enough and [Silero VAD](https://github.com/snakers4/silero-vad) recognises speech in it, or recognises it within `voice_activity.voice_lag` after it, since its score rises only once the vowel of a short word such as « stop » is already over; so a loud noise alone is neither transcribed nor taken for an interruption. Before that, with `livekit` as `input_processing.adapter`, WebRTC's echo canceller takes out of what is heard the bridge's own sound coming back through the phone's microphone, set against what the bridge played as long before as the echo comes back, a delay the bridge follows as it changes, so that its echo is not taken for your voice ([ADR-052](decisions/ADR-052-the-sound-heard-goes-through-an-input-processing-stage-and-cancelling-the-echo-is-its-first-adapter.md), [ADR-058](decisions/ADR-058-the-bridge-follows-the-delay-of-the-echo-with-gcc-phat-from-pyroomacoustics.md)). Silero's model, 2 MB, is downloaded from its repository at a pinned commit and checked against its SHA-256 on first start. About 0.8 s of silence ends a sentence; with `smart_turn` as `end_of_turn.adapter`, [Smart Turn](https://github.com/pipecat-ai/smart-turn) judges from the audio after a 0.2 s pause whether you have finished: it ends the sentence there when you have, and waits up to 2 s of silence when you have not.
3. **Whisper**, through [faster-whisper](https://github.com/SYSTRAN/faster-whisper) on the GPU, transcribes the sentence. The words are never compared with what the bridge said: words of yours that repeat a sentence of the bridge, such as an order it just confirmed, reach Claude or the tool they order like any other. Without headphones, the echo of the bridge's own voice is taken out of the sound before voice detection, by the [input processing](configuration.md#cancel-the-echo), and only there ([ADR-034](decisions/ADR-034-the-text-stages-before-the-agent-share-one-shape-and-none-of-them-filters-the-bridges-own-words.md)).
4. **The bridge** prompts the agent with the text, over ACP, once you have kept silent for `end_of_turn.settle` since the end of your voice, 1.2 s by default, unless one of the rules of `end_of_turn.rules` gives [another silence](configuration.md#choose-when-your-turn-ends): speaking again within it holds the words back, and the sentences said with pauses reach Claude as one message, so Claude neither hears nor answers half a thought ([ADR-012](decisions/ADR-012-words-wait-for-the-speakers-silence-before-reaching-claude.md)). Your words reach the agent as soon as you stayed silent, never held back for the acknowledgement, which is chosen at the same time and never reaches the agent: the instructions tell it that the bridge acknowledges every message itself, so that it never acknowledges receipt. With them, the bridge plays a short acknowledgement in Claude's voice, without waiting for Claude: none if Claude is still voicing or saying a reply, or if one already played since Claude last replied, otherwise one suited to what you said: a small multilingual model, MiniLM, turns your words into a vector of their meaning and compares it with the example sentences of sixteen routes set in one TOML file per language in [`languages/`](../src/aican/configuration/languages), such as a request, a question, a reported problem, an unfinished sentence, a compliment, a yes that launches an action or one that only agrees, a request to repeat or explain, a request to leave something as it is, or a stop; the closest route above its threshold gives one of its sentences, a neutral one that only says the message arrived plays when no route is close enough, or, when the words end with a question mark, one that only says the bridge looks into it, such as « Je regarde. », and the same sentence never plays twice in a row, even from two routes ([ADR-010](decisions/ADR-010-semantic-routing-chooses-the-acknowledgement-and-detects-a-stop.md)). The sentences are synthesized once, when Voxtral is ready, kept in memory, and cached on disk under `cache_directory`, so later starts do not voice them again. The acknowledgement and the agent's reply then race: one ready before any of the reply is heard plays, and the reply waits for its end; a reply heard first makes it useless, and it is dropped, as it is when you speak again or a program cuts the bridge off before it is ready. An announcement or a notification waits for it, so that it still comes first, and nothing is told to the agent when no acknowledgement can be made. Words the acknowledgement fully answers, presence, thanks and compliment, of at most `understanding.answered_most_words` words, 5 by default, reach the agent too: when their acknowledgement plays before the agent replied, and the agent was not already at work, the bridge cancels the agent's turn, with ACP's `session/cancel`, and drops whatever the agent says until that turn is over; when the agent replied first, both are heard. Longer words of these routes, such as « Tu ne fais que me remercier. », which the router takes for thanks, are words like any others, and nothing is cancelled. With `acknowledgement.adapter = "claude_code"`, a Claude model may write it instead, as [Acknowledgements written by Claude](configuration.md#acknowledgements-written-by-claude) says.
   When your words ask to stop, such as « stop », « laisse tomber » or « ne fais pas ça », the bridge sends the agent `session/cancel`, which ends its turn, and refuses every permission the agent asks, but that of `reply` and those of the tools of the servers you accepted, so that a stop aimed at an application still reaches it, until the next sentence that does not ask to stop; a tool that asks no permission is not refused. The router hears the verb, not what it is aimed at, so « Tu peux l'arrêter, c'est bon », said of a video playing, is taken as a stop and acknowledged as one, and the tool of the application you meant is refused too until your next words.
   <a id="speak-before-acting"></a>The acknowledgement is the bridge's; the agent announces itself, saying what it is going to do or giving the answer. From the moment your words start a turn of the agent until the agent speaks through `reply` or `end_session`, the bridge refuses it every other tool, whatever the agent ([ADR-029](decisions/ADR-029-the-assistant-is-reached-through-a-port-shaped-like-acp.md)): it rejects in silence every permission the main agent asks, refuses its own other tools with the reason, and, at the first tool call the agent reports before speaking, sends `session/cancel` and prompts it once more in the same turn with the refusal, `unannounced_refusal` of the language file, followed by your words again. A `reply` the agent begins counts as speaking at once, so that the tools it calls after it in the same message go through. A second tool used before speaking cancels the turn without telling it again. The bridge says nothing of it itself: if the agent never speaks, it can only speak or end its turn. A turn the bridge starts, such as a reminder or the end of a background work, and words that join a turn already running refuse nothing. A tool that ran before the cancel reached the agent has run.
   The voice instructions ask the agent to only talk and hand out work, so that you can keep talking while the work goes on: to hand every task that is not instant to a background agent and end its turn at once. The bridge enforces it for the commands whose permission the agent asks: a command of the main agent in the foreground, without a timeout or with one above `assistant.acp.foreground_limit`, is refused, and the agent is told once in the turn to run it in the background or hand it to a background agent ([ADR-073](decisions/ADR-073-a-command-of-the-main-agent-holds-the-conversation-a-few-seconds-at-most.md)).
   Music fills the wait whenever the agent works and stays silent, without the agent having to say so ([ADR-014](decisions/ADR-014-the-assistant-tells-when-it-works.md)). The agent works from the moment your words are prompted to it until the last prompt of its turn is answered, a reminder of [step 5](#text-left-unsaid) included, and on after that as long as the board below shows an agent at work, such as the subagents or the commands it leaves running in the background once its turn is done, until the last one finishes, the music coming back when one of them starts or resumes after that. The music starts `hold_music.delay` after any voice still playing ends, at once by default, rises over `hold_music.fade_in`, waits while you speak, while your words wait to reach Claude, and after an acknowledgement or announcement until its end, and never starts twice. Once it plays, nothing but the agent being done with no agent left at work, or a cut, stops it: under a voice, yours or the bridge's, a clip or the sound of your programs, it goes down in the mix and comes back up after a quiet time, as the sound of your programs does, read only as far as it is heard, so that it resumes where it was ([ADR-053](decisions/ADR-053-every-sound-below-the-voice-goes-down-by-its-priority-in-the-mix-and-pauses-at-nothing.md)). When the agent is done it falls over `hold_music.fade_out`, and the next hold starts at the next track. By default, it is the playlist shipped with the bridge, the 26 tracks of “Tin Can Agents” by Marc Gavanier, CC BY 4.0, read from the Internet Archive, so that without a network, or when the Internet Archive does not answer, the wait stays silent and the log says so; `hold_music.adapter` names another source, [as below](configuration.md#what-the-hold-music-plays), and `adapter = "none"` in `[hold_music]` plays no music at all. A source, through the port that `play` also uses, only names the tracks to play; the bridge reads them shuffled or in order, the first of a shuffled pass never the last of the one before, and hands them one by one to the player of `[player]`: the one built in, which decodes a track as it plays, a little ahead, or a media player of yours driven over MPRIS, such as VLC. A live stream, such as a radio, cannot be resumed, so it is opened at each hold and closed when the hold ends. A source that gives no audio leaves the rest of the hold silent and is logged as `hold music silent`; a track that gives no sound, or is cut short, gives way to the next one, and three tracks without sound in a row leave the rest of the hold silent. Words whose acknowledgement fully answers them, those of the routes marked `answers` in the language file, presence, thanks and compliment, such as « Tu m'entends ? » answered by « Je t'entends. », when they are that short, give the agent nothing to do, and bring no music, unless the agent was already at work, they were said in pieces, or you cut it off with them.
   Until the agent has told the bridge anything, the bridge cannot know that it takes your words: the agent may still wait on its screen for a confirmation. Words that get nothing from it within `assistant.acp.unanswered_after`, 10 s by default, stop the hold music and get the language file's `unanswered` sentence instead, « Claude ne répond pas : la session attend sans doute une confirmation sur l'écran de l'ordinateur. » in French, voiced like a reply; the next words wait again. Once the agent has been heard, words it does not take at once are only queued behind its turn, and the bridge says nothing.
   When the agent compacts its context, which it tells over ACP since the bridge asks for it, the bridge says so in the language file's `compacting` sentence, « Un instant, je range ma mémoire. » in French, once, and the hold music plays until the compaction ends, as for any work, when the bridge says `compacted`, « Voilà, ma mémoire est rangée : je suis de nouveau disponible. » in French ([ADR-029](decisions/ADR-029-the-assistant-is-reached-through-a-port-shaped-like-acp.md)). Words said meanwhile are not sent: the bridge says `still_compacting`, keeps them, and sends them, in the order said, once the compaction is over; a stop drops them. The compaction is no tool used before speaking, and its sentences are the bridge's, so they do not count as the agent speaking.
   The bridge also keeps the board of the agents at work, as a dashboard would on a screen ([ADR-016](decisions/ADR-016-the-bridge-keeps-and-speaks-the-board-of-agents.md)). The agent announces each of its subagents as a child session over ACP: a child at work starts an agent on the board, titled with its title, else its description; each tool call of the child is its latest action, with its moment, titled as the agent titles it, but for a shell command, named only « runs a command », a search, « searches the files », and a page fetched or a web search, « browses the web », in the bridge's language, so that no password, token or path written in them, nor the address or the query, reaches the board ([ADR-023](decisions/ADR-023-the-board-tells-each-agents-latest-action.md)); the text it says is kept as its last message, never said aloud; and its end, even after the turn that started it, finishes it with that message. A child at work again starts again. A command the main agent leaves running in the background, with `run_in_background`, is on the board too, named « runs a command » as a child's shell command is, never by its text or its description: the bridge declares `terminal_output` in the `_meta` of its client capabilities, so that claude-agent-acp keeps the command's terminal open after its call returns and tells it, with `terminal_exit`, when the command ends. The command then stays at work until the agent's next turn ends, the one Claude Code starts on its own to read its result, so that the music lasts until the agent can say it; a command already over when its call returns, or refused, is never on the board. The agent's other tool calls are not agents, and an agent that announces no child session and leaves no command in the background leaves the board empty. The agent reads the board with the `board` tool, which returns the agents at work, since when and on what, with their latest action, its moment and the count of actions, so that it can say what a task is doing right now, and the twenty latest that finished with their last message, so it can say what runs even after its context was summarized. Each time the number of agents at work changes and is two or more, going up or down, the bridge says how many tasks are in progress, only as a count and never what they do, such as « Deux tâches en cours. » or « Plus de dix tâches en cours. »; one agent at work, or none, is never announced, since the hold music already tells it. The sentences, for two to ten tasks and beyond, are in each language's TOML file, voiced at startup and cached like the acknowledgements. An announcement never cuts a voice: it waits for the end of the agent's reply and of your words, says only the latest count when several changes came meanwhile, drops it when the count fell below two meanwhile, and the hold music goes down under it.
5. **The agent** answers with the `reply` tool of the bridge's `voice` server, and **[Voxtral](https://huggingface.co/mistralai/Voxtral-4B-TTS-2603)** speaks the answer, sentence by sentence. Before it is cut into sentences, the reply goes through the text stages after the agent ([ADR-084](decisions/ADR-084-the-agents-reply-goes-through-text-stages-and-the-first-removes-its-opening-acknowledgement.md)): its Markdown is read as plain text, then an acknowledgement that opens it, one of the `reply_openings` of the language's TOML file followed at once by a comma, a full stop, an exclamation mark, a colon, a semicolon or a dash, such as « D'accord, » or « Oui. », is removed with a conjunction that follows it, such as « mais », since the bridge already acknowledged your words; a reply that is only such an acknowledgement is said as it is. The announcements, the fixed sentences of the bridge and the notifications never go through these stages. The bridge asks the speech server to stream each sentence's voice as raw PCM, and plays each piece as it arrives, about 0.15 s after asking, whatever the length of the sentence; the next sentence is asked for once the whole voice of this one has arrived ([ADR-024](decisions/ADR-024-the-bridge-plays-the-voice-as-the-speech-server-streams-it.md)). Each piece is resampled to the 48 kHz of the call, then goes through the effects of the voice's channel, the `chain` of `[channels.voice.effects.ffmpeg]`, in its order: its loudness is brought to one level, as EBU R128 measures it, FFmpeg's `atempo` sets its pace, and `acompressor` narrows the gap between its loud and soft parts ([ADR-039](decisions/ADR-039-the-voice-goes-through-a-post-processing-port-and-its-speed-is-one-of-its-effects.md), [ADR-059](decisions/ADR-059-the-post-processing-may-compress-the-voice-with-ffmpegs-acompressor.md)); the acknowledgements and announcements, voiced once at startup, are asked for whole. Each sentence is voiced whole, the first one included, since its first sound comes as soon with a long sentence as with a short one.
   <a id="text-left-unsaid"></a>Only what the agent sends through `reply`, `play` or `end_session` is said, never the text it writes ([ADR-065](decisions/ADR-065-a-turn-that-ends-with-text-the-agent-did-not-say-is-reminded-once.md)): when the last prompt of a turn is answered with text written and nothing said, or with written text more than `assistant.acp.unsaid_ratio` times as long as what was said, three by default, and, once something was said, over `assistant.acp.unsaid_floor` characters, 120 by default, the bridge prompts the agent once more, in the session's language, asking it to say it with `reply`, or to end without writing anything when it chose to stay silent. A turn ended by a stop, or without text, ends in silence, with one exception: when a background work ends and the agent says nothing of it, the bridge asks it once to say the result if you are waiting for it, or to end if it was only a step. A turn is reminded once at most.
   Claude can also let you hear an audio file, such as a recording or samples to compare, with the `play` tool: an absolute `path` and an optional `label`, a few words said just before the file ([ADR-019](decisions/ADR-019-claude-plays-audio-files-from-one-directory.md), [ADR-032](decisions/ADR-032-claude-plays-clips-streamed-from-a-list-of-directories.md)). The clips come from an audio source with the folder as its adapter, the same port the hold music reads: the bridge plays only a file inside one of `clips.source.folder.directories`, `~/.local/state/aican/clips` alone by default, once its path is resolved with links followed, with an audio suffix (`.aac`, `.flac`, `.m4a`, `.mp3`, `.ogg`, `.opus`, `.wav`), and whose first sound FFmpeg decodes; otherwise the tool answers with the reason, for Claude to fix its call. Its size and length are not limited: when its turn comes, the file is decoded as it plays, in pieces of half a second sent at most five seconds ahead of what was heard, and it takes its turn like a sentence of a reply, after what Claude still has to say. It plays on a channel of its own, above the sound of your programs and the hold music, which go down to nothing under it, and Claude's next sentence waits for its end. When you speak over it, it is not cut: the bridge sets it aside where it was, with what Claude still had to say after it. The acknowledgement of your words and Claude's answer are said at once; once nobody speaks, the answer is said and Claude's turn is over, the clip plays on from where it was, then the sentences that waited for it. A noise lets it play on as soon as you are quiet. « stop » stops it, as it stops Claude's voice, and so does asking Claude in your own words, which it does with its `stop_clip` tool; the sentences that waited for the clip then follow at once ([ADR-053](decisions/ADR-053-every-sound-below-the-voice-goes-down-by-its-priority-in-the-mix-and-pauses-at-nothing.md)). The tool's description gives Claude the directories, and the instructions tell it to have a file copied into one of them first.

   You can ask for music too, such as « play my jazz playlist »: Claude's `listen` tool plays what you name behind the conversation, in place of the hold music, until it ends or you have it stopped, be it by a mere « stop » or by a program that cuts the bridge off, and the hold music then comes back to fill the waits ([ADR-063](decisions/ADR-063-each-port-has-a-contract-package-and-adapters-are-packages-found-through-their-entry-points.md)). The name is the plain one, whatever its case and accents, of what the source of `[listening]` holds: a playlist, an album, an artist or a genre of a Subsonic server, a playlist file, a folder or a file. When several things bear it, or none, Claude asks you which. It plays in order, once, unless you ask otherwise, under the voices as the hold music does. The `control_listening` tool pauses it, resumes it where it was, or from its start once stopped, stops it, and shuffles or repeats it, or the hold music when nothing else plays, until the bridge restarts. Claude is told the titles and artists of the tracks, never their addresses. The end of the call stops it.

The sound of your own tools, such as a music player, comes into the call too, with nothing proper to any of them ([ADR-035](decisions/ADR-035-the-sound-of-the-users-tools-comes-back-through-an-output-the-bridge-creates-and-goes-down-under-every-voice.md)). Three channels of the mix have an entry an outside program reaches, `programs`, `alarm` and `notification`, and each tool of `[[tools]]` declares its `channel`, `programs` by default ([ADR-067](decisions/ADR-067-every-sound-travels-on-a-channel-of-its-kind-with-its-priority-gain-and-behaviour-during-a-pause.md)). At start, the PipeWire adapter runs PipeWire's `pw-record` as an audio output of its own per entry, named `aican.programs`, `aican.alarm` and `aican.notification`, with the lowest priority, so none becomes the default; the programs' output is always there, the alarm's and the notification's only when a tool is declared on them. The outputs go away when the bridge stops, and nothing needs setting up on the machine. Each recorder runs under util-linux's `setpriv --pdeathsig SIGKILL`, so the kernel ends it as soon as the bridge does, even when the bridge is killed, and a recorder of an earlier bridge that still holds one of these outputs is stopped at start and replaced. Whatever a program plays to an output, chosen in its own settings or the desktop's, or given in `PULSE_SINK` to an application the bridge launches, the output of its declared channel, as [An application on D-Bus](configuration.md#an-application-on-d-bus) says, reaches you on that channel of the mix; the bridge's voice never goes through it, and silence is not sent. The bridge, not the program, sets the channel's priority, and only a tool declared on the alarm or notification channel is pointed at its output; a program that picks an output by itself is not stopped, since PipeWire tells the bridge no reliable process for it. `tool_sound.pipewire.targets` takes the sound of an existing output for an entry instead, and `tool_sound.adapter = "none"` leaves it out. Every sound the bridge mixes travels on a channel of its kind, whose priority the bridge sets, the same rule moving each one below the voice ([ADR-053](decisions/ADR-053-every-sound-below-the-voice-goes-down-by-its-priority-in-the-mix-and-pauses-at-nothing.md), [ADR-067](decisions/ADR-067-every-sound-travels-on-a-channel-of-its-kind-with-its-priority-gain-and-behaviour-during-a-pause.md)): `voice`, yours and the bridge's, its acknowledgements, announcements and notifications said included, first; then `alarm`; then `notification`; then `clip`, what Claude plays; then `programs`, the sound of your programs; then `hold_music`. The alarm and notification channels carry no sound of the bridge yet: they are ready for a ring and a beep. Each channel plays at its own `gain` in `[channels.<channel>]`, 0.3 for the hold music and 1 for the others by default, and the voice's moves by steps when you ask the bridge to speak louder or softer, as [Direct orders](configuration.md#direct-orders) says, and declares in `during_pause` what it will do while listening is paused, which no switch turns on yet (#122): `passes`, the alarm's; `waits`, where it was, the voice's, the notification's, the clip's and the programs'; or `goes_on_unheard`, the hold music's alone, which is only there to fill the wait. Whenever a sound of a higher priority plays, or you speak, a lower one goes down at once to `ducking.lowered` of its level within `ducking.drop`, 0.3 within 0.15 s by default, then fades on to nothing within `ducking.fade`, 5 s, as it lasts; once they have all been quiet for `ducking.quiet`, 0.5 s, it comes back up within `ducking.rise`, 1.5 s. So the hold music falls silent under the sound of your programs, and both under a clip. Your voice counts from the first sound voice detection keeps, before it is long enough to cut Claude off, until your sentence ends or is dismissed as noise. A clip, which plays in turn, falls straight to nothing within `ducking.drop` instead, so that it pauses as soon as you speak. At nothing, a sound that can resume, the hold music or a clip, pauses and plays on from where it was; the sound of your programs is live: at nothing, or while listening is paused if its channel `waits`, the bridge pauses over MPRIS the tools declared on its channel that play, and resumes only those it paused once the channel is heard again; a program it does not know keeps playing unheard. Cutting Claude off, or asking it to stop, stops the bridge's voice and its clip, never that sound nor the hold music. This assumes a headset or a close microphone: a microphone that hears the music from loudspeakers may take singing for your voice and keep it down.

Your own programs, such as a timer that rings or a task that ends, can cut the bridge off, [pause and resume its listening](configuration.md#pause-the-listening) or have it say a notification, through its interface `io.github.tin_can_agents.Aican` on your session bus, which only your own session reaches ([ADR-046](decisions/ADR-046-the-users-programs-drive-the-bridge-on-the-session-bus-and-the-bridge-sets-the-priority-of-what-is-heard.md); see [Local control](configuration.md#local-control)). A cut stops at once Claude's voice, what it still had to say, the synthesis under way, the acknowledgements and announcements, and the hold music, and nothing of it comes back; as after a spoken stop, the agent's turn is cancelled and its permissions refused until your next words, and the agent is told, in a fixed sentence of the language file, whether you missed the end of its reply, and asked to stop its work and wait for you. A notification is a sentence and a kind, such as `timer` or `task`: the bridge voices it at once and says it at the first pause, once nobody speaks, your words have reached Claude and Claude has nothing left to say, never over a voice; the hold music goes down under it, and your words cut it as they cut an acknowledgement, unless its kind is [uninterruptible](configuration.md#local-control), for a few seconds at most. What is heard has its priorities set by the bridge from the kind of sound, never by the program: your voice and Claude's first, then the notifications, which wait for a pause, then a clip, the sound of your tools and the hold music, which go down under them. A notification that finds no pause within the delay of its kind, set in `local_control.notifications`, or whose voice fails, is never said. Claude is told the kind of each notification said, so it does not repeat it, or never said, so it can tell you one came; never its words.

Speaking while Claude talks cuts its voice: the bridge pauses the reply, and closes the stream of the sentence still arriving, so the server stops voicing it. If what interrupted was only noise, the reply resumes, and an acknowledgement it waited behind, cut with it, is played again from its start before it; if you said something, the rest of the reply is dropped and your words reach Claude marked as an interruption. A reply you have not heard a sound of yet is not cut: it waits for the end of your words and plays after them. A word as short as « stop » holds less voice than `voice_activity.barge_in`, so it does not cut Claude off as you say it: once transcribed and understood as a stop, it cuts the voice itself and drops the rest of the reply. Even a sound dismissed as too short, holding too little voice or none, is transcribed, and reaches Claude only when it asks to stop, so that a quick « stop » is never lost, or ends the session when it is the yes the bridge waits for after a goodbye ([ADR-070](decisions/ADR-070-a-dismissed-sound-is-transcribed-and-reaches-the-conversation-only-when-it-asks-to-stop-or-says-an-awaited-yes.md)). Any other short word does the same once transcribed, about 0.7 s after you stop speaking, the end of turn and Whisper's time, and up to `end_of_turn.smart_turn.unfinished_silence` later when Smart Turn judges it unfinished, such as « ou alors… »; it also stops an acknowledgement or announcement still playing, while the hold music only goes down under your voice. A word of approval, one or several of the list `approvals` of the language's TOML file in [`languages/`](../src/aican/configuration/languages), such as « oui », « hm » or « d'accord », cuts nothing: it reaches Claude like any words, and the next sentence of the reply waits for it. A voice detected after a first short word still cuts what plays. Your voice alone never cuts an acknowledgement or an announcement with no reply behind it, since its own echo without headphones would: your words do, once transcribed; the reply that follows them waits for their end ([ADR-037](decisions/ADR-037-a-short-word-cuts-what-the-bridge-plays-unless-it-approves.md)). Claude's work in progress goes on either way.

Saying the session is over, in your own words, ends it once you confirm it: the agent calls the `end_session` tool with a goodbye; the bridge says the goodbye after any reply still to come, then asks whether to end the session, in the sentence `question` of the `[ending]` table of the language's TOML file, and waits `confirm_end_within` seconds for your answer. Only a yes, one or several of the words of its `yes` list, such as « oui » or « je confirme », and never a mere « hm », has the bridge close the agent's session with `session/close` and stop the agent's process. Anything else keeps the session going as if no goodbye had been said: other words, a « non » included, reach the agent as your next words; a silence that lasts, a reply of the agent or a cut by a program drop the question; a noise leaves it waiting. A wait that runs out while you are speaking waits for the end of your words first, so that a yes still ends the session. The bridge never ends a session on its own initiative, so that a noise heard as « Bye. » cannot cut you off. Speaking over the goodbye keeps the session going too, and a yes said before the question has been voiced is only words. While agents are at work, the bridge asks first whether to stop everything, and the agent ends the session once you say yes. Your yes also puts the bridge to sleep at once, even while you stay in the channel, and your next call, or `aican session start`, wakes it and launches a new agent, for a new conversation. After `aican session stop`, the bridge stays in the channel, dropping what it hears, until you call again, ask it to resume in your own language, such as « reprenons la discussion », or run `aican session start`. Only while the line is hung up are these words an order to the bridge; to an agent on the line they are words like any others. Once nobody is there and no work runs for `standby.after`, ten minutes by default, it goes to sleep, keeping only its place in the channel, and your next arrival wakes it ([ADR-081](decisions/ADR-081-the-bridge-sleeps-when-nobody-is-there-by-starting-its-process-again.md)). A bridge stopped without a goodbye reloads the conversation from the agent's disk at its next start ([ADR-011](decisions/ADR-011-a-goodbye-ends-the-agents-session.md)). An agent that dies before its session is open is launched again, for the same session, a few times; if it never opens, the bridge says that the agent could not start and stays in the channel, as after `aican session stop` ([ADR-029](decisions/ADR-029-the-assistant-is-reached-through-a-port-shaped-like-acp.md)).

```mermaid
sequenceDiagram
    actor you as You
    participant bridge as Aican
    participant agent as The agent
    participant voxtral as Voxtral

    you->>bridge: arrive in the channel, while it sleeps
    bridge->>you: the voice is starting, recorded earlier
    bridge->>agent: launch, session/new, resume or load
    opt the agent dies before its session is open
        bridge->>agent: launch again, asking for the same session, a few times
        opt it never opens
            bridge->>you: the agent could not start, recorded earlier
            Note over bridge: the line hangs up:<br/>a new call launches it again
        end
    end
    opt Voxtral does not answer when the session starts
        bridge->>voxtral: queue its unit, without waiting
        bridge->>you: the startup music
        Note over bridge: what you say is dropped:<br/>nothing reaches the agent, no order runs
        opt its unit fails for good
            bridge->>you: the voice could not start, recorded earlier or written in the channel
        end
        voxtral-->>bridge: health answers, then a first sentence is voiced
        bridge->>you: ready to start, then the greeting, in the voice
    end
    you->>bridge: speak
    Note over bridge: Silero hears voice,<br/>Smart Turn after a short pause,<br/>or 0.8 s of silence, ends the sentence
    bridge->>bridge: Whisper transcribes
    Note over bridge: text stages before the agent:<br/>hallucinations dropped, direct orders run
    opt you go on within end_of_turn.settle, or the silence of a rule
        you->>bridge: speak again
        bridge->>bridge: Whisper transcribes, joins the pieces
    end
    par
        bridge->>agent: session/prompt, once you stayed silent, the words alone
    and
        bridge->>you: acknowledgement, recorded at startup, unless the reply is heard first
    end
    opt the agent uses a tool before it speaks
        bridge->>agent: its permissions rejected, session/cancel
        bridge->>agent: session/prompt, once: speak first, then your words again
    end
    agent->>bridge: reply tool, before any other tool
    Note over bridge: text stages after the agent:<br/>Markdown read as plain text, opening acknowledgement removed,<br/>then cut into sentences
    loop each sentence
        bridge->>voxtral: synthesize, streamed
        loop each piece of the voice
            voxtral-->>bridge: speech
            bridge->>you: play, paced and resampled
        end
    end
    opt the speech server stops answering
        bridge->>you: the voice is lost, recorded at startup
        Note over bridge: the reply tool refuses to speak
        loop until a sentence is voiced
            bridge->>voxtral: health, every few seconds, then a sentence
        end
        bridge->>agent: session/prompt: the voice is back, say again what was not heard
    end
    opt the agent works and stays silent, unless the acknowledgement answered you
        bridge->>you: hold music, until the agent is done
        Note over bridge: never started while you speak, never started twice;<br/>down under every voice, clip or program, back up after a quiet time
    end
    opt nothing heard yet from the agent, within assistant.acp.unanswered_after
        bridge->>you: the agent does not answer, a confirmation probably waits on its screen
    end
    agent-->>bridge: the turn's updates, then the answer to its last prompt
    opt the turn wrote text and said nothing, or far less than it wrote
        bridge->>agent: session/prompt, once: say it with reply, or end without text
    end
    opt a subagent calls a tool
        agent-->>bridge: a tool call of its child session: its latest action
    end
    opt a subagent starts or finishes
        agent-->>bridge: a child session at work, or idle with its last message
        bridge->>you: how many tasks are in progress, when two or more, recorded at startup, once nobody speaks
    end
    opt the agent lets you hear an audio file
        agent->>bridge: play tool, a path in a clips directory and a label
        bridge-->>agent: sent, or why the file is refused
        bridge->>you: the label, then the file streamed as it is decoded, after what the agent still has to say
        Note over bridge: paused while you speak, played on from where it was once you are quiet;<br/>only a stop stops it
    end
    opt a program plays to the bridge's output
        bridge->>you: its sound, under the voice and the clips
        Note over bridge: down quickly as soon as you or the bridge speak or a clip plays,<br/>fading on as it lasts, back up after a quiet time
    end
    opt you ask what runs
        agent->>bridge: board tool
        bridge-->>agent: agents at work with their latest action, and finished
    end
    opt a program of yours cuts the bridge off, on the session bus
        Note over bridge: the agent's voice, what it still had to say,<br/>the clips and the hold music stop
        bridge->>agent: session/cancel, then permissions refused but reply's until your next words
        bridge->>agent: session/prompt of the bridge: what was cut, stop the work and wait
    end
    opt a program of yours asks to say a notification of a kind, on the session bus
        bridge->>voxtral: synthesize the sentence at once
        Note over bridge: waits for the first pause: nobody speaks,<br/>your words have gone, the agent has nothing left to say
        bridge->>you: the notification, the hold music going down under it
        bridge->>agent: session/prompt of the bridge: a notification of that kind was said, or never was within its delay
    end
    opt you speak while the agent talks
        bridge->>bridge: pause the reply
        alt only noise
            bridge->>you: the acknowledgement the voice cut, again, then resume the reply
        else words
            bridge->>agent: session/prompt, with a note saying the voice was cut
            Note over bridge: the rest of the reply is dropped
        end
    end
    opt you say a short word while the bridge talks or plays, too briefly to cut it off
        bridge->>bridge: Whisper transcribes it
        alt a word of approval of the language, such as « oui » or « hm »
            Note over bridge: the voice and the hold music go on
        else any other word
            Note over bridge: the voice, an acknowledgement or announcement stop,<br/>the hold music goes down; the rest of the reply is dropped
            bridge->>agent: session/prompt, with a note saying so if it cut the reply
        end
    end
    opt you give an order to one of your tools or to a channel, such as « pause VLC » or « pause la musique »
        bridge->>bridge: Whisper transcribes, the order is recognised from the accepted sheets
        Note over bridge: the agent's voice is not cut, even by « stop VLC » or « arrête l'alarme »
        bridge->>bridge: once you stayed silent, run the command on the session bus
        alt done
            bridge->>you: what was done, recorded at startup, such as « Musique en pause. »
            Note over bridge: the agent takes no turn, and is told<br/>of the order that ran with your next words
        else not runnable or failed
            bridge->>agent: session/prompt, with a note saying what failed
        end
    end
    opt you say « pause d'écoute », or a program of yours pauses the listening
        bridge->>you: two falling tones; the hold music stops
        Note over bridge: what you say is dropped, but an order naming a tool or a channel<br/>the agent's replies and the notifications wait
        bridge->>you: at « reprends l'écoute », two rising tones, then what waited
    end
    opt you ask to stop while the agent talks, too briefly to cut it off
        bridge->>bridge: Whisper transcribes, even a sound dismissed as too short, the stop route matches
        Note over bridge: the voice stops, the rest of the reply is dropped
        bridge->>agent: session/cancel, then permissions refused but reply's until your next words
        bridge->>agent: session/prompt, with a note saying the voice was cut
    end
    opt you say goodbye
        agent->>bridge: end_session tool, with a goodbye
        bridge->>you: the goodbye, then « Je ferme la session ? Dis oui pour confirmer. »
        opt other words, a silence that lasts, or a reply of the agent
            Note over bridge: the session goes on, your words reach the agent
        end
        you->>bridge: yes, within confirm_end_within
        bridge->>agent: session/close, then stop its process
        Note over bridge: it goes to sleep at once, even while you stay in the channel
        alt you call again
            you->>bridge: join the call again
        else you run aican session start
            you->>bridge: SIGUSR1
        end
        bridge->>agent: launch, session/new
        bridge->>you: the greeting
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
    opt you choose another transport among those allowed and run aican settings reload, or aican transport use for the session
        Note over bridge: the new transport opens beside the running one,<br/>and nothing new is said or forwarded
        Note over bridge: a direct order heard meanwhile runs at once;<br/>if it fails, the agent hears of it once the switch ends
        alt it cannot open
            bridge->>you: on the running transport, « The switch failed: the connection stays as it was. »
        else it opens
            Note over bridge: the sentence under way ends on the running transport,<br/>which then closes
            bridge->>you: on the new transport, « Connection switched. »
        end
    end
```
