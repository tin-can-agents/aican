# ADR-010 — Semantic routing chooses the acknowledgement and detects a stop

**Date**: 2026-11-11, amended 2026-12-10 and twice on 2026-12-11
**Status**: accepted

## Context

The acknowledgement was chosen by regular expressions over the words, tried in order. They miss what they do not list: on 2026-11-11, « Est-ce que tu peux arrêter ? » matched the request rule, on « tu peux », and got « C'est parti. ». A stop asked by voice had no other effect than the instructions: the words reached the agent only once its running tool call ended, and nothing could abort its turn, so a stop depended on the agent reading it and obeying (#7).

Recognising a stop from its meaning, without the word « stop », is the same problem as choosing the kind of acknowledgement: classing a short sentence by intent. The usual answer is semantic routing: each route holds example sentences, a sentence is embedded into a vector by a multilingual model, and it takes the route of its closest examples, if close enough.

A prototype measured it on 50 of the speaker's real sentences taken from the bridge's log, labelled by hand, 11 of them asking to stop:

| Model | Size | Right | False stops | Missed stops |
|---|---|---|---|---|
| `paraphrase-multilingual-MiniLM-L12-v2` | 0.22 GB | 34 to 35 / 50 | 2 to 3 | 1 |
| `paraphrase-multilingual-mpnet-base-v2` | 1 GB | 32 to 34 / 50 | 2 | 1 |
| `multilingual-e5-large` | 2.24 GB | 37 / 50 | 2 | 1 |

MiniLM embeds a sentence in 24 ms on the CPU. The false stops are the same for the three models: « Mais sans que ce soit nécessairement stop » and « Oui, ça s'est bien arrêté ». An embedding carries the topic of a sentence, not a negation nor the fact that a word is quoted. With a stricter threshold of 0.75 on the stop route alone, MiniLM recognised 9 stops out of 11 and made no false stop.

The end route, which gives a goodbye as acknowledgement, took noise for a goodbye: on 2026-12-11, Whisper made « Bye. » out of 0.36 s of noise, and the router took it as an end at 0.88. The bridge's log of 2026-11-11 to 2026-12-11, its sentences scored again by the current router, holds 50 sentences it takes as an end: 5 genuine goodbyes, of 2 to 6 words and scored 0.79 to 1.00, and 45 false ones, of 1 to 33 words and scored 0.75 to 1.00. Every one of the 6 sentences of a single word was false, and so were 12 of the 12 scored below 0.78. The score cannot tell a goodbye Whisper made up from one said, both scoring 1.00 when the words are the examples'. Whisper's confidence, the mean log probability of what it heard, tells them apart better: the 5 genuine goodbyes held -0.71 to -0.18. Later that day, with both rules in force, Whisper heard « Au revoir. » at -1.03 in a voice that was not the speaker's, and the router took it as an end at 1.00. Of the 33 sentences of the log of 2026-11-11 to 2026-12-11 that took the end route with a score of at least 0.78 and at least 2 words, as the router of the time scored them, and whose confidence is logged, 7 hold less than -0.80, among them the two the log took as an end once both rules were in force.

## Decision

- A new feature, `understanding`, classes each forwarded sentence. The routes, their example sentences and their acknowledgements are data of each language; a sentence close to no route gets a neutral acknowledgement.
- The model is MiniLM, run with ONNX Runtime on the CPU, as Smart Turn is. Its ONNX build, the one fastembed uses, and its tokenizer come from Hugging Face at a pinned revision, named in the settings; the tokenizer runs with Hugging Face's `tokenizers`, already installed with faster-whisper, and the vectors are mean-pooled and normalised as in fastembed, whose output they match to 10⁻⁴. The example vectors are computed once, at startup.
- A sentence takes the closest route whose score reaches the route's threshold, the stop route asking for a stricter one than the others. The choice is a pure function of the scores, in the domain; the thresholds are settings and data of the language.
- The end route asks more than the others before a sentence takes it: a threshold of 0.78 in every language, and at least `understanding.end_least_words` words, a word being a run between spaces that holds a letter or a digit. It also asks the transcription a confidence of at least `understanding.end_least_confidence`, -0.80 by default, 0.09 below the least certain genuine goodbye. The speech recognizer's contract, `aican-transcriber`, carries that confidence beside the text, the mean log probability of the segments for faster-whisper, or nothing for a recognizer that has none, which leaves the sentence to the other rules. The bridge gives it to the understanding with each sentence heard and keeps it for the last 8, so that the forwarded sentence and its acknowledgement are weighed with it too; a sentence joined from several pieces has none. A sentence close to the end route but shorter, or less certain, goes on as words of no route, and the log says why. The route is marked `ends` in the language's data, as the stop route is marked `stops`, so that no code names it.
- Only the stop route asks to stop; saying goodbye does not interrupt work in progress. A sentence that asks to stop hoists the tool refusal of the assistant's adapter, `ToolRefusal` of the contract `aican-assistant`, which the next sentence that does not ask to stop lowers.
- The ACP adapter, once the refusal is hoisted, sends `session/cancel` for the turn under way and rejects every permission request of the agent until it is lowered, but those of `reply` and of the tools of the accepted servers, `tool-<alias>`: a stop aimed at one of the user's applications, such as « arrête VLC », still reaches it, since an embedding cannot tell what a stop is aimed at. A command run in the agent's shell stays refused, accepted or not. The rule names no tool and no application. The instructions tell the agent to stop and say what was stopped, and to stop an application a stop is aimed at with its tool.

## Consequences

- An acknowledgement follows the meaning, and paraphrases and transcription errors derail it less than lists of words; but about a third of the sentences of the prototype still got another kind than the one a person would pick. The examples are the lever: a misread sentence of the log can be added to the right route.
- Stopping no longer depends on the agent obeying: its turn is cancelled, and every permission it asks is refused until the next sentence, but for the bridge's `reply` and the user's applications. A tool that asks no permission is not refused, and a tool call already running ends as the agent's own cancellation lets it.
- A goodbye said in a single word, such as « Bye. », or heard with too little confidence, gets an ordinary acknowledgement; the agent still reads it and decides whether the session ends. With the log's numbers, the two rules leave 28 of the 45 false ends, 8 of them said alone, and kept the 5 genuine goodbyes; they are few, so the values are to be revised from the log.
- A false stop cancels the turn and refuses the agent's permission requests until the next sentence; a missed stop falls back on the instructions.
- The words of a stop are words of the user like others: until the agent has said something, every tool of its, the user's applications included, is refused too, and one it reports cancels its turn, so the agent first says that it stops, then stops what it ran.
- A true stop leaves the user's applications driven: a call to one of their tools still runs after it, such as a `Play` the agent was about to send.
- The numbers come from 50 sentences, 11 of them stops: the thresholds are to be revised from the `understood … as … (score)` lines of the log.
- The first start needs network access to Hugging Face for the model.

## Alternatives considered

- **Keep the regular expressions**: what failed; each new phrasing needs a new rule, and a stop phrased without a listed word is missed.
- **[semantic-router](https://github.com/aurelio-labs/semantic-router)**: the dedicated library, but it requires Python older than 3.14 and pulls the clients of Cohere, Mistral, OpenAI and Voyage.
- **[fastembed](https://github.com/qdrant/fastembed)**: runs the same ONNX model, but its current release pins `huggingface-hub` below 2.0, which the bridge already uses; uv then falls back to fastembed 0.1.1. Its pipeline is a tokenizer, an ONNX session and a mean pooling, which the bridge already has the libraries for.
- **Larger models**: mpnet (1 GB) and multilingual-e5-large (2.24 GB) were measured; they are not better on the negation and quotation traps, and are five to ten times heavier.
- **The duration of the sentence as a third rule of the end route**: it reaches the router no more than the confidence did, and the measured goodbyes, of 1.00 to 2.18 s, overlap the false ends, of 0.28 to 9.28 s.
- **Haiku as a classifier**: understands negation, but adds a network round trip and a cost to every sentence, before the acknowledgement that must come within half a second.
- **The word « stop » alone**: misses « laisse tomber » or « ne fais pas ça », and stops on « je n'ai pas dit stop ».
