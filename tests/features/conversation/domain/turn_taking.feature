Feature: Turn taking
  The speaker and the assistant share one voice channel: the speaker may cut the assistant off at any time,
  and what interrupted decides what happens to the rest of the assistant's reply.

  Rule: Speaking over the assistant cuts its voice

    Scenario: Speaking while the assistant talks stops its voice
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the speaker starts talking
      Then the assistant's voice stops

    Scenario: Speaking while the assistant is silent changes nothing
      Given the assistant is silent
      When the speaker starts talking
      Then nothing happens

  Rule: A reply the speaker has not heard a sound of is not cut by their voice
    The voice is detected only after some speech, and the network delays the start of each
    sentence, so a reply can arrive after the speaker started talking but before their voice
    is detected. Nothing of it was heard, so it waits for the end of their turn instead of
    being dropped by their words.

    Scenario: A reply still being voiced is not cut when the speaker starts talking
      Given the assistant is silent
      And the assistant replied "I found three of them."
      When the speaker starts talking
      Then nothing happens

    Scenario: A voice ready while the speaker talks is not played over them
      Given the assistant is silent
      And the assistant replied "I found three of them."
      And the speaker started talking
      When the assistant's voice for "I found three of them." is ready
      Then the assistant's voice does not play

    Scenario: A voice ready while the speaker talks abandons its synthesis
      Given the assistant is silent
      And the assistant replied "I found three of them."
      And the speaker started talking
      When the first piece of the assistant's voice for "I found three of them." is ready
      Then the synthesis under way is abandoned

    Scenario: The unheard reply is spoken after the speaker's words, which are not an interruption
      Given the assistant is silent
      And the assistant replied "I found three of them."
      And the speaker started talking
      And the assistant's voice for "I found three of them." was ready
      And the speaker said "Did you get my message?"
      When the speaker stays silent
      Then the assistant hears "Did you get my message?"
      And the assistant starts saying "I found three of them."

  Rule: A reply that arrives while the speaker talks waits for the end of their turn

    Scenario: A reply arriving while the speaker talks stays silent
      Given the speaker is talking
      When the assistant replies "I found three of them."
      Then nothing happens

    Scenario: The speaker talking on does not cut a reply they have not heard
      Given the speaker is talking
      And the assistant replied "I found three of them."
      When the speaker keeps talking
      Then nothing happens

    Scenario: A reply arriving while the speaker's words wait stays silent
      Given the assistant is silent
      And the speaker said "Where are we?"
      When the assistant replies "I found three of them."
      Then nothing happens

    Scenario: The held reply still waits while the speaker may go on
      Given the speaker is talking
      And the assistant replied "I found three of them."
      When the speaker says "And the logs too."
      Then the assistant says nothing yet

    Scenario: The held reply is spoken once the speaker stays silent after their words
      Given the speaker is talking
      And the assistant replied "I found three of them."
      And the speaker said "And the logs too."
      When the speaker stays silent
      Then the assistant starts saying "I found three of them."
      And the assistant hears "And the logs too."

    Scenario: The held reply is spoken after a noise
      Given the speaker is talking
      And the assistant replied "I found three of them."
      When the speaker only makes a noise
      Then the assistant starts saying "I found three of them."

  Rule: A noise resumes the reply it cut

    Scenario: A cough after an interruption resumes what was left unsaid
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      When the speaker only makes a noise
      Then the assistant still has to say "Let me look at your notes." then "I found three of them."

    Scenario: A noise without an interruption is ignored
      Given the assistant is silent
      When the speaker only makes a noise
      Then nothing happens

    Scenario: A sound too short to be heard does not resume the reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      When the speaker makes a sound too short to be heard
      Then nothing happens

    Scenario: Words still being transcribed after a short sound reach the assistant as an interruption
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker began some words
      And the speaker cut the assistant off
      And the speaker began some words
      And the speaker made a sound too short to be heard
      And the speaker said "Wait, I have a question."
      When the speaker stays silent
      Then the assistant hears "Wait, I have a question." as an interruption

  Rule: Words drop the reply they cut and reach the assistant as an interruption

    Scenario: Words after an interruption drop the rest of the reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      When the speaker says "Wait, I have a question."
      Then the assistant has nothing left to say

    Scenario: Words after an interruption tell the assistant it was cut off
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      And the speaker said "Wait, I have a question."
      When the speaker stays silent
      Then the assistant hears "Wait, I have a question." as an interruption

    Scenario: Words without an interruption reach the assistant plainly
      Given the assistant is silent
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the assistant hears "Where are we?"

    Scenario: Only the words that cut the assistant off reach it as an interruption
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      And the speaker said "Wait, I have a question."
      And the speaker stayed silent
      And the speaker said "And the logs too."
      When the speaker stays silent
      Then the assistant hears "And the logs too."

  Rule: A stop cuts the assistant's voice, however short
    A single word such as « stop » holds too little voice to cut the assistant off, so the words,
    once understood as a stop, cut the voice themselves and drop the rest of the reply. A stop also ends
    the music the speaker asked for, whether the assistant talks or not.

    Scenario: A stop said over the assistant's voice stops it
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the speaker asks to stop with "Stop."
      Then the assistant's voice stops when the stop is understood

    Scenario: A stop drops the rest of the reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the speaker asks to stop with "Stop."
      Then the assistant has nothing left to say

    Scenario: A stop that cut the assistant's voice reaches the assistant as an interruption
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker asked to stop with "Stop."
      When the speaker stays silent
      Then the assistant hears "Stop." as an interruption

    Scenario: A stop that cut the assistant's voice is acknowledged
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      And the speaker asked to stop with "Stop."
      When the speaker stays silent
      Then the bridge acknowledges "Stop."

    Scenario: A stop after the assistant's voice ended stops nothing
      Given the assistant is silent
      And the assistant said "I found three of them."
      When the speaker asks to stop with "Stop."
      Then the assistant's voice is not stopped

    Scenario: A stop after the speaker cut the assistant off does not stop the voice twice
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      When the speaker asks to stop with "Stop."
      Then the assistant's voice is not stopped

    Scenario: A stop stops the music the speaker asked for
      Given the assistant is silent
      When the speaker asks to stop with "Stop."
      Then the music the speaker asked for stops

    Scenario: A stop said over the assistant's voice stops the music the speaker asked for too
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the speaker asks to stop with "Stop."
      Then the music the speaker asked for stops

    Scenario: An order to a tool that sounds like a stop leaves the music the speaker asked for
      Given the assistant is silent
      When the speaker gives the order "Stop VLC.", which sounds like a stop
      Then the music the speaker asked for goes on

    Scenario: Words that ask no stop leave the music the speaker asked for
      Given the assistant is silent
      When the speaker says "Where are we?"
      Then the music the speaker asked for goes on

    Scenario: A stop while the assistant is silent reaches the assistant plainly
      Given the assistant is silent
      And the speaker asked to stop with "Stop."
      When the speaker stays silent
      Then the assistant hears "Stop."

  Rule: An order to one of the user's tools is run by the bridge, and wakes the assistant only when it fails
    A sentence the bridge recognises as an order to one of the user's tools, such as « VLC pause », runs
    once the turn settles: the assistant takes no turn, and once the order has run the bridge confirms what
    it did, such as a pause of the music, with a short sentence of its own. Naming the tool wins over the stop route, so « stop VLC » stops the
    player and leaves the assistant's voice alone. An order that cannot run, or fails, reaches the
    assistant as the speaker's words, with what failed, so that the assistant can do it another way, and
    the bridge confirms nothing. The assistant is told of an order that ran with the speaker's next words:
    when it ran, and that the bridge already did it. It has nothing to answer.

    Scenario: An order said alone runs once the turn settles
      Given the assistant is silent
      And the speaker gave the order "VLC pause."
      When the speaker stays silent
      Then the bridge runs the order "VLC pause."

    Scenario: An order that runs does not reach the assistant
      Given the assistant is silent
      And the speaker gave the order "VLC pause."
      When the speaker stays silent
      Then the assistant hears nothing yet

    Scenario: An order that runs is not acknowledged
      Given the assistant is silent
      And the speaker gave the order "VLC pause."
      When the speaker stays silent
      Then the bridge acknowledges nothing

    Scenario: An order that ran is confirmed by the bridge with what it did
      Given the assistant is silent
      And the speaker gave the order "Pause the music."
      And the speaker stayed silent
      When the order "Pause the music." has run as a pause of the programs
      Then the bridge confirms a pause of the programs

    Scenario: An order of no known type that ran is confirmed all the same
      Given the assistant is silent
      And the speaker gave the order "VLC play pause."
      And the speaker stayed silent
      When the order "VLC play pause." has run as an order of no known type
      Then the bridge confirms an order of no known type

    Scenario: An order that ran does not reach the assistant
      Given the assistant is silent
      And the speaker gave the order "VLC pause."
      And the speaker stayed silent
      When the order "VLC pause." has run
      Then the assistant hears nothing yet

    Scenario: An order that ran is told to the assistant with the speaker's next words
      Given the assistant is silent
      And the order "VLC pause." ran
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the assistant is told that the order "VLC pause." ran, and when

    Scenario: The speaker's next words reach the assistant as they were said after an order that ran
      Given the assistant is silent
      And the order "VLC pause." ran
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the assistant hears "Where are we?"

    Scenario: Two orders that ran are told in the order they ran
      Given the assistant is silent
      And the order "VLC pause." ran
      And the order "VLC next." ran
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the assistant is told that the orders "VLC pause." and "VLC next." ran, and when

    Scenario: An order that ran is told once
      Given the assistant is silent
      And the order "VLC pause." ran
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the speaker said "And the logs too."
      When the speaker stays silent
      Then the assistant is told of no order

    Scenario: An order that ran is told with the next one that fails
      Given the assistant is silent
      And the order "VLC pause." ran
      When the order "VLC next." fails because "VLC is not running"
      Then the assistant is told that the order "VLC pause." ran, and when

    Scenario: An order that ran, told with one that failed, is not told again
      Given the assistant is silent
      And the order "VLC pause." ran
      And the order "VLC next." failed because "VLC is not running"
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the assistant is told of no order

    Scenario: An order that ran is not told with words the acknowledgement answers, whose turn may be cancelled
      Given the assistant is silent
      And the order "VLC pause." ran
      And the speaker said "Can you hear me?", of a route its acknowledgement answers
      When the speaker stays silent
      Then the assistant is told of no order

    Scenario: An order that ran is told with the words that follow those the acknowledgement answers
      Given the assistant is silent
      And the order "VLC pause." ran
      And the speaker said "Can you hear me?", of a route its acknowledgement answers
      And the speaker stayed silent
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the assistant is told that the order "VLC pause." ran, and when

    Scenario: An order that is still running is not confirmed yet
      Given the assistant is silent
      And the speaker gave the order "VLC pause."
      When the speaker stays silent
      Then the bridge does not confirm the order

    Scenario: An order said after other words reaches the assistant with them
      Given the assistant is silent
      And the speaker said "Wait."
      And the speaker gave the order "VLC pause."
      When the speaker stays silent
      Then the assistant hears "Wait. VLC pause."

    Scenario: Words said after an order reach the assistant with it
      Given the assistant is silent
      And the speaker gave the order "VLC pause."
      And the speaker said "Then tell me the time."
      When the speaker stays silent
      Then the assistant hears "VLC pause. Then tell me the time."

    Scenario: An order naming a tool does not cut the assistant's voice, even when it sounds like a stop
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the speaker gives the order "Stop VLC.", which sounds like a stop
      Then the assistant's voice is not stopped

    Scenario: An order that failed reaches the assistant with what failed
      Given the assistant is silent
      And the speaker gave the order "VLC pause."
      And the speaker stayed silent
      When the order "VLC pause." fails because "VLC is not running"
      Then the assistant hears "VLC pause." with the failure "VLC is not running"

    Scenario: An order that failed is not confirmed
      Given the assistant is silent
      And the speaker gave the order "VLC pause."
      And the speaker stayed silent
      When the order "VLC pause." fails because "VLC is not running"
      Then the bridge does not confirm the order

    Scenario: An order that failed is not acknowledged
      Given the assistant is silent
      And the speaker gave the order "VLC pause."
      And the speaker stayed silent
      When the order "VLC pause." fails because "VLC is not running"
      Then the bridge acknowledges nothing

  Rule: An order said without a tool's name runs as a named order does, but a stop stays a stop
    An order said without the name of a tool, such as « pause » or « next », runs once the turn settles,
    without a turn of the assistant, and leaves the assistant's voice alone; which tools it reaches is
    decided when it runs, and a failure reaches the assistant as for a named order. Only an order that
    can be undone is recognised without a name. Words that the stop route also takes, such as « stop »
    said alone, which some grammars read as a pause, stay a stop: they cut the assistant's voice and
    reach the assistant.

    Scenario: An order said without a name runs once the turn settles
      Given the assistant is silent
      And the speaker gave the order "Pause." without a name
      When the speaker stays silent
      Then the bridge runs the order "Pause."

    Scenario: An order said without a name does not cut the assistant's voice
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the speaker gives the order "Pause." without a name
      Then the assistant's voice is not stopped

    Scenario: An order said without a name that sounds like a stop cuts the assistant's voice
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the speaker gives the order "Stop." without a name, which sounds like a stop
      Then the assistant's voice stops when the stop is understood

    Scenario: An order said without a name that sounds like a stop reaches the assistant
      Given the assistant is silent
      And the speaker gave the order "Stop." without a name, which sounds like a stop
      When the speaker stays silent
      Then the assistant hears "Stop."

  Rule: The speaker, or a program, pauses the listening and resumes it
    The speaker pauses the listening with a fixed phrase, « pause d'écoute », and resumes it with another,
    « reprends l'écoute »; a program of the user does both through local control. While it is paused, what
    is said is lost, neither heard by the assistant nor acknowledged, but for an order that names a tool or
    a channel. The assistant goes on working: what it has to say, the announcements and the notifications wait, and are said
    once the listening resumes. The hold music stops.

    Scenario: The speaker pauses the listening
      Given the assistant is silent
      When the speaker pauses the listening
      Then the listening pauses

    Scenario: The speaker resumes the listening
      Given the assistant is silent
      And the speaker paused the listening
      When the speaker resumes the listening
      Then the listening resumes

    Scenario: A program pauses the listening
      Given the assistant is silent
      When a program pauses the listening
      Then the listening pauses

    Scenario: A program resumes the listening the speaker paused
      Given the assistant is silent
      And the speaker paused the listening
      When a program resumes the listening
      Then the listening resumes

    Scenario: Pausing the listening twice does nothing more
      Given the assistant is silent
      And the speaker paused the listening
      When a program pauses the listening
      Then nothing happens

    Scenario: Resuming the listening that is not paused does nothing
      Given the assistant is silent
      When a program resumes the listening
      Then nothing happens

    Scenario: The listening is not paused while the voice loads
      Given the voice is loading
      When a program pauses the listening
      Then nothing happens

    Scenario: Words said while the listening is paused are lost
      Given the assistant is silent
      And the speaker paused the listening
      When the speaker says "Where are we?"
      Then the bridge drops what was said

    Scenario: A stop said alone while the listening is paused is lost
      Given the assistant is silent
      And the speaker paused the listening
      When the speaker asks to stop with "Agent stop."
      Then the bridge drops what was said

    Scenario: A stop said alone while the listening is paused leaves the music the speaker asked for
      Given the assistant is silent
      And the speaker paused the listening
      When the speaker asks to stop with "Agent stop."
      Then the music the speaker asked for goes on

    Scenario: An order said without a name while the listening is paused is lost
      Given the assistant is silent
      And the speaker paused the listening
      When the speaker gives the order "Pause." without a name
      Then the bridge drops what was said

    Scenario: An order that names what plays runs while the listening is paused
      Given the assistant is silent
      And the speaker paused the listening
      When the speaker says the order "Stop the music."
      Then the bridge only runs the order "Stop the music."

    Scenario: An order that ran while the listening is paused is not confirmed
      Given the assistant is silent
      And the speaker paused the listening
      When the order "Stop the music." has run
      Then nothing happens

    Scenario: An order that fails while the listening is paused is lost
      Given the assistant is silent
      And the speaker paused the listening
      When the order "Stop the music." fails because "no player"
      Then the bridge drops what was said

    Scenario: Words said before the listening is paused reach the assistant at once
      Given the assistant is silent
      And the speaker said "Where are we?"
      When the speaker pauses the listening
      Then the assistant hears "Where are we?"

    Scenario: An order said before the listening is paused runs at once
      Given the assistant is silent
      And the speaker gave the order "VLC pause."
      When the speaker pauses the listening
      Then the bridge runs the order "VLC pause."

    Scenario: Words said before the listening is paused are not acknowledged
      Given the assistant is silent
      And the speaker said "Where are we?"
      When the speaker pauses the listening
      Then the bridge acknowledges nothing

    Scenario: An acknowledgement chosen when the listening pauses is not played
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the speaker paused the listening
      When the acknowledgement is ready
      Then nothing happens

    Scenario: A reply received while the listening is paused waits
      Given the assistant is silent
      And the speaker paused the listening
      When the assistant replies "Good."
      Then nothing happens

    Scenario: A reply received while the listening is paused is said once it resumes
      Given the assistant is silent
      And the speaker paused the listening
      And the assistant replied "Good."
      When the speaker resumes the listening
      Then the assistant starts saying "Good."

    Scenario: A reply cut by the words that pause the listening is said again once it resumes
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut in
      And the speaker paused the listening
      When the speaker resumes the listening
      Then the assistant starts saying "I found three of them."

    Scenario: A voice heard while the listening is paused cuts nothing
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And a program paused the listening
      When the speaker cuts in
      Then nothing happens

    Scenario: The hold music stops when the listening pauses
      Given the hold music plays
      When the speaker pauses the listening
      Then the hold music stops

    Scenario: The hold music does not start while the listening is paused
      Given the assistant is silent
      And the speaker paused the listening
      When the assistant starts working on its own
      Then nothing happens

    Scenario: The hold music comes back once the listening resumes, when the assistant still works
      Given the hold music plays
      And the speaker paused the listening
      When the speaker resumes the listening
      Then the bridge waits for the hold music

    Scenario: A count of the agents at work waits for the listening to resume
      Given the assistant is silent
      And the speaker paused the listening
      And an agent started and 2 are at work
      When the speaker resumes the listening
      Then the bridge announces 2 at work

    Scenario: The end of the last work waits for the listening to resume
      Given the assistant is silent
      And the speaker paused the listening
      And an agent started and 1 is at work
      And an agent finished and 0 are left at work
      And the assistant is done
      When the speaker resumes the listening
      Then the bridge says that no work is left

    Scenario: The end of the last work is not said at the resume when the assistant has answered
      Given the assistant is silent
      And the speaker paused the listening
      And an agent started and 1 is at work
      And an agent finished and 0 are left at work
      And the assistant is done
      And the assistant replied "The tests pass."
      When the speaker resumes the listening
      Then the bridge announces nothing

    Scenario: The end of the last work is not said at the resume when work has started again
      Given the assistant is silent
      And the speaker paused the listening
      And an agent started and 1 is at work
      And an agent finished and 0 are left at work
      And the assistant is done
      And an agent was resumed and 1 is at work
      When the speaker resumes the listening
      Then the bridge announces nothing

    Scenario: A notification is not said while the listening is paused
      Given the assistant is silent
      And the speaker paused the listening
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." is ready
      Then the bridge says no notification

    Scenario: A notification that came while the listening is paused is said once it resumes
      Given the assistant is silent
      And the speaker paused the listening
      And a program asked to say "Your tea is ready." as a timer
      And the voice of the notification "Your tea is ready." was ready
      And the notification "Your tea is ready." expired
      When the speaker resumes the listening
      Then the bridge says the notification "Your tea is ready."

    Scenario: A clip set aside by the words that pause the listening waits for it to resume
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      When the speaker pauses the listening
      Then the clip does not come back yet

    Scenario: A clip set aside by the words that pause the listening comes back once it resumes
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      And the speaker paused the listening
      When the speaker resumes the listening
      Then the clip comes back at 1 s

    Scenario: The end of the last work announced before the resume is not announced again after it
      Given the assistant is silent
      And the speaker paused the listening
      And an agent started and 1 is at work
      And an agent finished and 0 are left at work
      And the assistant is done
      And the speaker resumed the listening
      When the assistant is done
      Then the bridge announces nothing

    Scenario: A call that ends resumes the listening for the next one
      Given the assistant is silent
      And the speaker paused the listening
      When the conversation ends
      Then the listening resumes

  Rule: A program of the user cuts everything the bridge plays and stops the assistant's work
    A program of the same user, such as a timer, may cut the bridge off through local control: the
    assistant's voice, what it still had to say, the synthesis under way, the clips, the hold music and
    the music the speaker asked for stop at once, and nothing of it comes back. The assistant's tools are refused until the speaker's next
    words, as after a spoken stop, and the assistant is told, in a fixed sentence, what was cut.

    Scenario: A cut stops what the bridge plays
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When a program cuts the bridge off
      Then everything the bridge plays stops at the cut

    Scenario: A cut drops the rest of the reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When a program cuts the bridge off
      Then the assistant has nothing left to say

    Scenario: A cut abandons the synthesis under way
      Given the assistant is silent
      And the assistant replied "I found three of them."
      When a program cuts the bridge off
      Then the synthesis under way is abandoned

    Scenario: A cut stops the music the speaker asked for
      Given the assistant is silent
      When a program cuts the bridge off
      Then the music the speaker asked for stops

    Scenario: A cut stops the hold music
      Given the hold music plays
      When a program cuts the bridge off
      Then the hold music stops

    Scenario: The hold music awaited does not come after a cut
      Given the assistant is working on "Where are we?"
      And a program cut the bridge off
      When the wait goes on
      Then the hold music does not start

    Scenario: A noise after a cut does not resume a reply the speaker had cut
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      And a program cut the bridge off
      When the speaker only makes a noise
      Then the assistant says nothing yet

    Scenario: Words after a cut reach the assistant plainly
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      And a program cut the bridge off
      And the speaker said "Wait."
      When the speaker stays silent
      Then the assistant hears "Wait."

    Scenario: A reply after a cut plays from the cut, not after what it cut
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      And a program cut the bridge off
      And the assistant replied "Shall I open them?"
      When the assistant's voice for "Shall I open them?" is ready
      Then the assistant's voice for "Shall I open them?" plays until 6.0 s

    Scenario: A cut during the goodbye keeps the session going
      Given the assistant is silent
      And the assistant is saying goodbye with "See you tomorrow."
      When a program cuts the bridge off
      Then the session goes on

    Scenario: A cut refuses the assistant's tools until the speaker's next words
      Given the assistant is silent
      When a program cuts the bridge off
      Then the assistant's tools are refused

    Scenario: The assistant is told that a cut stopped its reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When a program cuts the bridge off
      Then the assistant is told that its reply was cut off

    Scenario: The assistant is told that a cut came while it was silent
      Given the assistant is silent
      When a program cuts the bridge off
      Then the assistant is told that the bridge was cut off while silent

  Rule: A short word of approval said over the bridge does not cut it, any other word does
    A word shorter than the voice needed to cut the assistant off is known only once transcribed.
    While the bridge talks, a word of approval from the list of the language, such as « yes », « hm » or
    « all right », lets it go on; any other word cuts it then, and drops the rest of the reply as words do.
    A longer sentence cuts the voice as soon as it is detected, whatever it says. No word stops the hold
    music, which the mix lowers under every voice.

    Scenario: A word of approval said over the assistant's voice does not cut it
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      When the speaker approves with "Yes."
      Then the assistant's voice is not stopped

    Scenario: A word of approval said over the hold music leaves it playing
      Given the hold music plays
      When the speaker approves with "Yes."
      Then the hold music is not stopped again

    Scenario: Another short word said over the assistant's voice cuts it once transcribed
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      When the speaker says "No." over the voice
      Then the assistant's voice stops

    Scenario: Another short word said over the assistant's voice drops the rest of the reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the speaker says "No." over the voice
      Then the assistant has nothing left to say

    Scenario: Another short word that cut the assistant's voice reaches it as an interruption
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker said "No." over the voice
      When the speaker stays silent
      Then the assistant hears "No." as an interruption

    Scenario: Another short word said over the hold music leaves it to the mix
      Given the hold music plays
      When the speaker says "No." over the voice
      Then the hold music is not stopped again

    Scenario: A short word said over a reply the speaker has not heard does not cut it
      Given the assistant is silent
      And the assistant replied "I found three of them."
      When the speaker says "No." over the voice
      Then the assistant's voice is not stopped

  Rule: Speaking cuts what plays even after a first short word
    A first short word is transcribed while the bridge still plays: the voice detected after it
    still cuts the assistant's voice. The hold music only goes down under it, in the mix.

    Scenario: Speaking after a word of approval cuts the assistant's voice
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      And the speaker approved with "Yes."
      When the speaker starts talking
      Then the assistant's voice stops

    Scenario: Speaking after a word of approval leaves the hold music to the mix
      Given the hold music plays
      And the speaker approved with "Yes."
      When the speaker starts talking
      Then the hold music is not stopped again

    Scenario: Words of approval followed by a voice that cut the reply reach the assistant as an interruption
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker approved with "Yes."
      And the speaker started talking
      And the speaker only made a noise
      When the speaker stays silent
      Then the assistant hears "Yes." as an interruption

    Scenario: Speaking again after a cut does not cut a reply that arrived since
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      And the speaker said "Wait."
      And the assistant replied "Shall I open them?"
      When the speaker starts talking
      Then the assistant's voice is not stopped

  Rule: Words reach the assistant once the speaker stays silent, joined into one message
    A speaker who thinks aloud pauses mid-sentence: words wait for a silence long enough
    that the speaker has finished, so that the assistant neither hears nor answers half a thought.

    Scenario: Words do not reach the assistant at once
      Given the assistant is silent
      When the speaker says "Where are we?"
      Then the assistant hears nothing yet

    Scenario: Words said in pieces reach the assistant as one message
      Given the assistant is silent
      And the speaker said "I would like..."
      And the speaker said "a ticket for the logs."
      When the speaker stays silent
      Then the assistant hears "I would like... a ticket for the logs."

    Scenario: A speaker who goes on after a pause holds their words back
      Given the assistant is silent
      And the speaker said "I would like..."
      And the speaker went on
      When the speaker stays silent
      Then the assistant hears nothing yet

    Scenario: A speaker who goes on before their words are transcribed holds them back
      Given the assistant is silent
      And the speaker began some words
      And the speaker went on
      And the speaker said "I would like..."
      When the speaker stays silent
      Then the assistant hears nothing yet

    Scenario: Only the silence after the last words lets them reach the assistant
      Given the assistant is silent
      And the speaker said "I would like..."
      And the speaker said "a ticket for the logs."
      When the silence after the first words ends
      Then the assistant hears nothing yet

    Scenario: A noise after a pause does not hold the words back
      Given the assistant is silent
      And the speaker said "I would like a ticket."
      And the speaker went on
      And the speaker only made a noise
      When the speaker stays silent
      Then the assistant hears "I would like a ticket."

    Scenario: A sound too short to be heard after a pause does not hold the words back
      Given the assistant is silent
      And the speaker said "I would like a ticket."
      And the speaker went on
      And the speaker made a sound too short to be heard
      When the speaker stays silent
      Then the assistant hears "I would like a ticket."

    Scenario: Words already sent are not sent again
      Given the assistant is silent
      And the speaker said "I would like a ticket."
      And the speaker stayed silent
      And the speaker said "For the logs."
      When the speaker stays silent
      Then the assistant hears "For the logs."

  Rule: The rules of the settings choose how long the speaker must stay silent, and the settle decides when they do not
    Each rule has its own silence and may hold only for a sentence judged finished with enough
    probability, or whose text ends as a whole sentence does. Either the first rule that holds
    decides, or all of them once they hold together.

    Scenario: Without rules, the words wait for the settle
      Given the settle is 1.25 s
      And the speaker's voice ended, judged finished at 0.95
      When the speaker says "Where are we?"
      Then the bridge waits for 1.25 s of silence

    Scenario: The first rule that holds decides
      Given the first rule that holds decides, with a settle of 1.25 s
      And a rule of 0.75 s needs a whole sentence judged finished over 0.9
      And a rule of 0.5 s needs nothing
      And the speaker's voice ended, judged finished at 0.95
      When the speaker says "Where are we?"
      Then the bridge waits for 0.75 s of silence

    Scenario: A rule that does not hold leaves the next one to decide
      Given the first rule that holds decides, with a settle of 1.25 s
      And a rule of 0.75 s needs a whole sentence judged finished over 0.9
      And a rule of 2.0 s needs nothing
      And the speaker's voice ended, judged finished at 0.5
      When the speaker says "Where are we?"
      Then the bridge waits for 2.0 s of silence

    Scenario: The settle decides when no rule holds
      Given the first rule that holds decides, with a settle of 1.25 s
      And a rule of 0.75 s needs a whole sentence judged finished over 0.9
      And the speaker's voice ended, judged finished at 0.95
      When the speaker says "I was wondering..."
      Then the bridge waits for 1.25 s of silence

    Scenario: Rules that must all agree wait for the longest of their silences
      Given all the rules must agree, with a settle of 1.25 s
      And a rule of 0.75 s needs a whole sentence judged finished over 0.9
      And a rule of 0.5 s needs nothing
      And the speaker's voice ended, judged finished at 0.95
      When the speaker says "Where are we?"
      Then the bridge waits for 0.75 s of silence

    Scenario: The settle decides when the rules do not all agree
      Given all the rules must agree, with a settle of 1.25 s
      And a rule of 0.75 s needs a whole sentence judged finished over 0.9
      And a rule of 0.5 s needs nothing
      And the speaker's voice ended, judged finished at 0.5
      When the speaker says "Where are we?"
      Then the bridge waits for 1.25 s of silence

    Scenario: A rule reads the last words said and the judgement of the last voice
      Given the first rule that holds decides, with a settle of 1.25 s
      And a rule of 0.75 s needs a whole sentence judged finished over 0.9
      And the speaker said "I was wondering..."
      And the speaker's voice ended, judged finished at 0.95
      When the speaker says "Where are we?"
      Then the bridge waits for 0.75 s of silence

  Rule: Words are acknowledged once the speaker stays silent, after what they said

    Scenario: Words are acknowledged after the speaker's words
      Given the assistant is silent
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge acknowledges "Where are we?"

    Scenario: Words are not acknowledged at once
      Given the assistant is silent
      When the speaker says "The repository is clean."
      Then the bridge acknowledges nothing

    Scenario: A speaker who goes on after a pause is not acknowledged
      Given the assistant is silent
      And the speaker said "The repository is clean."
      And the speaker went on
      When the speaker stays silent
      Then the bridge acknowledges nothing

    Scenario: A reply that comes first makes the acknowledgement useless
      Given the assistant is silent
      And the speaker said "The repository is clean."
      And the assistant replied "Good."
      When the speaker stays silent
      Then the bridge acknowledges nothing

    Scenario: Only the silence after the last words acknowledges them
      Given the assistant is silent
      And the speaker said "The repository is clean."
      And the speaker said "And the logs too."
      When the silence after the first words ends
      Then the bridge acknowledges nothing

    Scenario: A noise is not acknowledged
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      When the speaker only makes a noise
      Then the bridge acknowledges nothing

  Rule: The acknowledgement and the reply race once the words are sent
    The words reach the assistant as soon as the speaker's turn is over, and their acknowledgement is
    chosen at the same time, never waited for. An acknowledgement ready before any of the reply is heard
    plays, and the reply plays after it; a reply heard first makes it useless, and it is dropped. Words
    heard meanwhile, or a cut, drop it too. Announcements and notifications wait for it, so that it
    comes first.

    Scenario: An acknowledgement ready before the reply plays
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      When the acknowledgement is ready
      Then the bridge plays the acknowledgement

    Scenario: An acknowledgement ready while the reply is still being voiced plays first
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the assistant replied "I found three of them."
      When the acknowledgement is ready
      Then the bridge plays the acknowledgement

    Scenario: A reply heard before the acknowledgement drops it
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the assistant replied "Good."
      And the assistant's voice for "Good." was ready
      When the acknowledgement is ready
      Then the bridge plays no acknowledgement

    Scenario: Words heard before the acknowledgement is ready drop it
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the speaker said "And the logs too."
      When the acknowledgement is ready
      Then the bridge plays no acknowledgement

    Scenario: A cut before the acknowledgement is ready drops it
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And a program cut the bridge off
      When the acknowledgement is ready
      Then the bridge plays no acknowledgement

    Scenario: An announcement waits for the acknowledgement to come
      Given the speaker is talking
      And an agent started and 2 are at work
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge announces nothing

    Scenario: An acknowledgement that cannot be made lets the announcement waiting for it be made
      Given the speaker is talking
      And an agent started and 2 are at work
      And the speaker said "Where are we?"
      And the speaker stayed silent
      When the acknowledgement cannot be made
      Then the bridge announces 2 at work

    Scenario: An acknowledgement that cannot be made for words already followed by others changes nothing
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the speaker said "And the logs too."
      When the acknowledgement cannot be made
      Then nothing happens

  Rule: Words the acknowledgement answers reach the assistant, whose turn is cancelled when the acknowledgement wins
    Presence, thanks and compliments reach the assistant like any words. When they are short and their
    acknowledgement, which answers them, plays before the assistant has replied, the bridge cancels the assistant's turn and drops
    whatever it says until that turn is over. When the assistant replied first, nothing is cancelled and
    both are heard; when the acknowledgement cannot be played, the turn goes on. Nor is anything cancelled
    when the assistant was already working, for its work would be lost with the turn.

    Scenario: Words the acknowledgement answers reach the assistant
      Given the assistant is silent
      And the speaker said "Can you hear me?", of a route its acknowledgement answers
      When the speaker stays silent
      Then the assistant hears "Can you hear me?"

    Scenario: An acknowledgement that answers the words, played before any reply, cancels the assistant's turn
      Given the assistant is silent
      And the speaker said "Can you hear me?", of a route its acknowledgement answers
      And the speaker stayed silent
      When the acknowledgement is ready
      Then the bridge cancels the assistant's turn

    Scenario: A reply of the cancelled turn is not said
      Given the assistant is silent
      And the speaker said "Can you hear me?", of a route its acknowledgement answers
      And the speaker stayed silent
      And the acknowledgement was ready
      When the assistant replies "I can hear you too."
      Then nothing happens

    Scenario: A reply once the cancelled turn is over is said
      Given the assistant is silent
      And the speaker said "Can you hear me?", of a route its acknowledgement answers
      And the speaker stayed silent
      And the acknowledgement was ready
      And the assistant is done
      When the assistant replies "Hello."
      Then the assistant starts saying "Hello."

    Scenario: An acknowledgement that answers the words, ready after the assistant replied, cancels nothing
      Given the assistant is silent
      And the speaker said "Can you hear me?", of a route its acknowledgement answers
      And the speaker stayed silent
      And the assistant replied "I can hear you too."
      When the acknowledgement is ready
      Then the bridge cancels nothing

    Scenario: Both the acknowledgement and a reply sent before it are heard
      Given the assistant is silent
      And the speaker said "Can you hear me?", of a route its acknowledgement answers
      And the speaker stayed silent
      And the assistant replied "I can hear you too."
      When the acknowledgement is ready
      Then the bridge plays the acknowledgement

    Scenario: An acknowledgement that answers the words but cannot be made cancels nothing
      Given the assistant is silent
      And the speaker said "Can you hear me?", of a route its acknowledgement answers
      And the speaker stayed silent
      When the acknowledgement cannot be made
      Then the bridge cancels nothing

    Scenario: An acknowledgement that answers words said while the assistant works cancels nothing
      Given the assistant is working on "Where are we?"
      And the assistant said "Let me look at your notes."
      And the speaker said "Can you hear me?", of a route its acknowledgement answers
      And the speaker stayed silent
      When the acknowledgement is ready
      Then the bridge cancels nothing

    Scenario: An acknowledgement that does not answer the words cancels nothing
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      When the acknowledgement is ready
      Then the bridge cancels nothing

  Rule: Only short words are answered by their acknowledgement alone
    Words of a route the acknowledgement answers are answered by it only when they hold at most
    as many words as the limit; a word holds a letter or a digit, so that a question mark counts for
    nothing. Longer ones, such as a complaint about being thanked or thanks followed by a request,
    are the speaker's words like any others: the assistant's turn is not cancelled and the hold music
    waits for its reply.

    Scenario: Words of a route the acknowledgement answers, as many as the limit, cancel the assistant's turn
      Given the assistant is silent
      And the acknowledgement answers alone at most 5 words
      And the speaker said "Claude, can you hear me ?", of a route its acknowledgement answers
      And the speaker stayed silent
      When the acknowledgement is ready
      Then the bridge cancels the assistant's turn

    Scenario: Words of a route the acknowledgement answers, one more than the limit, cancel nothing
      Given the assistant is silent
      And the acknowledgement answers alone at most 5 words
      And the speaker said "Claude, can you hear me now ?", of a route its acknowledgement answers
      And the speaker stayed silent
      When the acknowledgement is ready
      Then the bridge cancels nothing

    Scenario Outline: Longer words of a route the acknowledgement answers cancel nothing
      Given the assistant is silent
      And the acknowledgement answers alone at most 5 words
      And the speaker said "<words>", of a route its acknowledgement answers
      And the speaker stayed silent
      When the acknowledgement is ready
      Then the bridge cancels nothing

      Examples:
        | words                                              |
        | You thanked me while I was asking you a question. |
        | And there, you did it again.                       |
        | Actually, all you do is say thank you. Thank you.  |
        | All you ever do is thank me.                       |
        | Thanks, and can you look at the log?               |

    Scenario: Longer words of a route the acknowledgement answers bring the hold music
      Given the assistant is silent
      And the acknowledgement answers alone at most 5 words
      And the speaker said "All you ever do is thank me.", of a route its acknowledgement answers
      When the speaker stays silent
      Then the bridge waits for the hold music

  Rule: Only one acknowledgement is played until the assistant replies

    Scenario: Words already acknowledged are not acknowledged again before the assistant replies
      Given the assistant is silent
      And the speaker said "The repository is clean."
      And the speaker stayed silent
      And the speaker said "And the logs too."
      When the speaker stays silent
      Then the bridge acknowledges nothing

    Scenario: A reply lets the next words be acknowledged
      Given the assistant is silent
      And the speaker said "The repository is clean."
      And the speaker stayed silent
      And the assistant said "Good."
      And the speaker said "And the logs too."
      When the speaker stays silent
      Then the bridge acknowledges "And the logs too."

    Scenario: Words answered by their acknowledgement alone let the next ones be acknowledged
      Given the assistant is silent
      And the speaker said "Can you hear me?", of a route its acknowledgement answers
      And the speaker stayed silent
      And the acknowledgement was ready
      And the speaker said "And now?"
      When the speaker stays silent
      Then the bridge acknowledges "And now?"

  Rule: Words are not acknowledged while the assistant is already replying

    Scenario: Words said while a reply is being voiced are not acknowledged
      Given the assistant is silent
      And the assistant replied "Good."
      And the speaker said "And the logs too."
      When the speaker stays silent
      Then the bridge acknowledges nothing

    Scenario: Words of approval said while the assistant talks are not acknowledged
      Given the assistant is silent
      And the assistant is saying "Let me look at your notes."
      And the speaker approved with "Yes."
      When the speaker stays silent
      Then the bridge acknowledges nothing

  Rule: Hold music plays while the assistant works and stays silent
    The assistant works from the words it was given, or from a turn it started on its own,
    until the assistant tells the bridge it is done; its own replies change nothing to it.
    It also works while the board shows an agent at work, even once its turn is done, until
    the last one finishes; a command left running in the background is one of them, a monitor is not.
    Words that the acknowledgement fully answers, such as "Can you hear me?", give the assistant
    nothing to do: they bring no music, unless they were said in pieces, over the assistant's voice,
    or while the assistant was already at work. Once it plays, the music is never stopped for a voice,
    a clip or the sound of the user's tools: the mix lowers it under every sound of a higher priority
    and brings it back up. It stops only once the assistant is done, or on a cut.

    Scenario: Words given to the assistant bring the hold music after a wait
      Given the assistant is silent
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge waits for the hold music

    Scenario: A long wait while the assistant works starts the hold music
      Given the assistant is working on "Where are we?"
      When the wait goes on
      Then the hold music starts

    Scenario: Words the acknowledgement answers bring no hold music
      Given the assistant is silent
      And the speaker said "Can you hear me?", of a route its acknowledgement answers
      When the speaker stays silent
      Then the bridge waits for no hold music

    Scenario: Words the acknowledgement answers keep the hold music of an assistant at work
      Given the assistant started working on its own
      And the speaker said "Can you hear me?", of a route its acknowledgement answers
      When the speaker stays silent
      Then the bridge waits for the hold music

    Scenario: Words the acknowledgement answers, said over the assistant, bring the hold music
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      And the speaker said "Can you hear me?", of a route its acknowledgement answers
      When the speaker stays silent
      Then the bridge waits for the hold music

    Scenario: Words said in pieces bring the hold music even when the last piece is answered
      Given the assistant is silent
      And the speaker said "The logs."
      And the speaker said "Can you hear me?", of a route its acknowledgement answers
      When the speaker stays silent
      Then the bridge waits for the hold music

    Scenario: Words of approval given while the assistant still talks wait for the end of its voice
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      And the speaker approved with "Yes."
      When the speaker stays silent
      Then the hold music waits for the end of that voice

    Scenario: A reply of the assistant at work waits for the end of its voice before the hold music
      Given the assistant is working on "Where are we?"
      And the assistant replied "Let me look at your notes."
      When the assistant's voice for "Let me look at your notes." is ready
      Then the hold music waits for the end of that voice

    Scenario: A reply of several sentences waits for its last one
      Given the assistant is working on "Where are we?"
      And the assistant replied "I found it." then "Let me look at your notes."
      When the assistant's voice for "I found it." is ready
      Then the bridge waits for no hold music

    Scenario: A reply once the assistant is done leaves no room for music
      Given the assistant is silent
      And the assistant replied "Good."
      When the assistant's voice for "Good." is ready
      Then the bridge waits for no hold music

    Scenario: A reply that comes before the end of the wait leaves no room for music
      Given the assistant is working on "Where are we?"
      And the assistant replied "Good."
      When the wait goes on
      Then nothing happens

    Scenario: An assistant done before the end of the wait leaves no room for music
      Given the assistant is working on "Where are we?"
      And the assistant is done
      When the wait goes on
      Then nothing happens

    Scenario: A reply once the assistant was done at work leaves no room for music
      Given the assistant is working on "Where are we?"
      And the assistant is done
      And the assistant replied "Good."
      When the assistant's voice for "Good." is ready
      Then the bridge waits for no hold music

    Scenario: An assistant done stops the hold music
      Given the hold music plays
      When the assistant is done
      Then the hold music stops

    Scenario: An assistant done with an agent still at work keeps the hold music
      Given the hold music plays
      And an agent started and 1 is at work
      When the assistant is done
      Then the hold music is not stopped again

    Scenario: A reply of an assistant done with an agent still at work brings the hold music after its voice
      Given the assistant is working on "Where are we?"
      And an agent started and 1 is at work
      And the assistant replied "Let me look at your notes."
      And the assistant is done
      When the assistant's voice for "Let me look at your notes." is ready
      Then the hold music waits for the end of that voice

    Scenario: An assistant done after its reply with an agent still at work keeps the wait for the hold music
      Given the assistant is working on "Where are we?"
      And an agent started and 1 is at work
      And the assistant replied "Let me look at your notes."
      And the assistant's voice for "Let me look at your notes." was ready
      And the assistant is done
      When the wait goes on
      Then the hold music starts

    Scenario: The last agent finishing once the assistant is done stops the hold music
      Given the hold music plays
      And an agent started and 1 is at work
      And the assistant is done
      When an agent finishes and 0 are left at work
      Then the hold music stops

    Scenario: The last agent finishing once the assistant is done leaves no room for music
      Given the assistant is working on "Where are we?"
      And an agent started and 1 is at work
      And the assistant replied "Let me look at your notes."
      And the assistant's voice for "Let me look at your notes." was ready
      And the assistant is done
      And an agent finished and 0 are left at work
      When the wait goes on
      Then nothing happens

    Scenario: An agent starting again once the assistant is done brings the hold music
      Given the assistant is working on "Where are we?"
      And the assistant is done
      When an agent is resumed and 1 is at work
      Then the bridge waits for the hold music from now on

    Scenario: An agent starting again while a reply is heard brings the hold music after that voice
      Given the assistant is silent
      And the assistant is saying "Let me look at your notes."
      When an agent is resumed and 1 is at work
      Then the hold music waits for the end of that voice

    Scenario: An agent starting while the hold music is already waited for does not put it off
      Given the assistant is working on "Where are we?"
      When an agent starts and 1 is at work
      Then nothing happens

    Scenario: An agent starting while the hold music plays does not start it again
      Given the hold music plays
      When an agent starts and 1 is at work
      Then nothing happens

    Scenario: An agent starting again while the speaker talks brings no music yet
      Given the speaker is talking
      When an agent is resumed and 1 is at work
      Then nothing happens

    Scenario: The last agent finishing while the assistant works keeps the hold music
      Given the hold music plays
      And an agent started and 1 is at work
      When an agent finishes and 0 are left at work
      Then the hold music is not stopped again

    Scenario: A turn the assistant starts on its own brings the hold music after a wait
      Given the assistant is silent
      When the assistant starts working on its own
      Then the bridge waits for the hold music

    Scenario: A turn the assistant starts on its own while it talks waits for the end of its voice
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      When the assistant starts working on its own
      Then the hold music waits for the end of that voice

    Scenario: A turn the assistant starts on its own while the speaker talks brings no music yet
      Given the speaker is talking
      When the assistant starts working on its own
      Then nothing happens

    Scenario: The first sentence of the reply leaves the hold music to the mix
      Given the hold music plays
      And the assistant replied "Good."
      When the assistant's voice for "Good." is ready
      Then the hold music is not stopped again

    Scenario: A reply that cannot be voiced leaves the hold music playing
      Given the hold music plays
      And the assistant replied "Good."
      When the assistant's voice for "Good." fails
      Then the hold music is not stopped again

    Scenario: Speaking leaves the hold music to the mix
      Given the hold music plays
      When the speaker starts talking
      Then the hold music is not stopped again

    Scenario: Speaking over a reply drops the wait for the hold music after it
      Given the assistant is working on "Where are we?"
      And the assistant replied "Let me look at your notes."
      And the assistant's voice for "Let me look at your notes." was ready
      And the speaker cut the assistant off
      When the wait goes on
      Then nothing happens

    Scenario: The hold music does not start while the speaker begins some words
      Given the assistant is working on "Where are we?"
      And the speaker began some words
      When the wait goes on
      Then the hold music does not start

    Scenario: The wait for the hold music starts again once it could not start for the speaker
      Given the assistant is working on "Where are we?"
      And the speaker began some words
      When the wait goes on
      Then the bridge waits for the hold music from now on

    Scenario: The hold music does not start while the speaker's words wait
      Given the assistant is working on "Where are we?"
      And the speaker said "And the logs too."
      When the wait goes on
      Then the hold music does not start

    Scenario: The hold music already playing does not start twice
      Given the hold music plays
      And the speaker approved with "Yes."
      And the speaker stayed silent
      When the wait goes on
      Then the hold music does not start

  Rule: The bridge says that the assistant does not answer when it never has
    The assistant may wait on its screen, before its first turn, for a confirmation nobody can
    give without a screen. It then never tells the bridge anything, and the hold music would play
    forever. Once the assistant has told
    the bridge it works or is done, words it does not take at once are only queued behind its turn.

    Scenario: Words given to an assistant never heard from wait for its answer
      Given the assistant has not answered since the bridge started
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge waits for the assistant to answer

    Scenario: Words given to an assistant heard from do not wait for its answer
      Given the assistant has not answered since the bridge started
      And the assistant told the bridge it works
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge does not wait for the assistant to answer

    Scenario: Words given to an assistant done before do not wait for its answer
      Given the assistant has not answered since the bridge started
      And the assistant is done
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge does not wait for the assistant to answer

    Scenario: An assistant that never answers is said to wait on its screen
      Given the speaker's words reached an assistant that never answered
      When the wait for an answer goes on
      Then the bridge says that the assistant does not answer

    Scenario: An assistant that never answers no longer counts as working
      Given the speaker's words reached an assistant that never answered
      When the wait for an answer goes on
      Then the assistant no longer counts as working

    Scenario: An assistant that starts working before the end of the wait is not said to wait
      Given the speaker's words reached an assistant that never answered
      And the assistant told the bridge it works
      When the wait for an answer goes on
      Then nothing happens

    Scenario: An assistant done before the end of the wait is not said to wait
      Given the speaker's words reached an assistant that never answered
      And the assistant is done
      When the wait for an answer goes on
      Then nothing happens

    Scenario: Only the wait for the latest words counts
      Given the speaker's words reached an assistant that never answered
      And the speaker said "And the logs too."
      And the speaker stayed silent
      When the wait for the earlier words goes on
      Then nothing happens

    Scenario: The hold music does not start after the assistant was said not to answer
      Given the speaker's words reached an assistant that never answered, with a long wait for the music
      And the wait for an answer went on
      When the wait goes on
      Then nothing happens

  Rule: A recording the assistant plays takes its turn like a sentence of its reply
    The assistant can have the bridge play an audio file to the speaker. It is heard after what it
    still has to say, and plays as a clip asked, above the sound of the user's tools and the hold music.

    Scenario: A recording played while the assistant is silent is made ready at once
      Given the assistant is silent
      When the assistant plays the recording "sample.wav"
      Then the assistant starts saying the recording "sample.wav"

    Scenario: A recording waits for the sentences still to say
      Given the assistant is silent
      And the assistant replied "Here it is." then "Listen."
      When the assistant plays the recording "sample.wav"
      Then the assistant still has to say "Here it is." and "Listen." before the recording "sample.wav"

    Scenario: A ready recording plays as a clip asked
      Given the assistant is silent
      And the assistant played the recording "sample.wav"
      When the recording "sample.wav" is ready
      Then the recording plays as a clip asked

    Scenario: The assistant's voice does not play as a clip
      Given the assistant is silent
      And the assistant replied "Here it is."
      When the assistant's voice for "Here it is." is ready
      Then the assistant's voice plays

    Scenario: A ready recording leaves the hold music to the mix
      Given the hold music plays
      And the assistant played the recording "sample.wav"
      When the recording "sample.wav" is ready
      Then the hold music is not stopped again

  Rule: A clip asked pauses while the speaker talks over it, and only a stop stops it
    The mix pauses a clip asked as soon as the speaker talks and plays it on from where it was once
    they are quiet, so their voice, their words or a noise over it neither cut it nor play it again
    from its beginning, and their words reach the assistant plainly. A stop still stops it. The mix
    tells when what plays in turn pauses and resumes, so the planned end of the clip, and of what
    follows it, moves by as long as the pause: a stop said after the end first planned, while the
    clip is paused or after it resumed, still stops it, and the hold music waits for the end moved.
    What was over when the pause began, up to its very instant, stays where it ended: the speaker's
    voice heard during the pause reaches the bridge after the resume and does not find it playing.

    Scenario: Speaking over a clip asked does not stop it
      Given the assistant is playing the recording "sample.wav" for 10 s
      When the speaker starts talking
      Then the assistant's voice is not stopped

    Scenario: Words said over a clip asked do not stop it
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      When the speaker says "Louder."
      Then the assistant's voice is not stopped

    Scenario: Words said over a clip asked reach the assistant plainly
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      And the speaker said "Louder."
      When the speaker stays silent
      Then the assistant hears "Louder."

    Scenario: A noise over a clip asked does not play it again
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      When the speaker only makes a noise
      Then the assistant does not say the recording "sample.wav" again

    Scenario: A stop said over a clip asked stops it
      Given the assistant is playing the recording "sample.wav" for 10 s
      When the speaker asks to stop with "Stop."
      Then the assistant's voice stops when the stop is understood

    Scenario: Speaking over the assistant's voice before a clip still cuts both
      Given the assistant is replying "Listen." then the recording "sample.wav"
      When the speaker starts talking
      Then the assistant's voice stops

    Scenario: A stop said while a clip is paused stops it after its first planned end
      Given the assistant is playing the recording "sample.wav"
      And the clip paused under the speaker at 1 s
      When the speaker asks to stop with "Stop."
      Then the assistant's voice stops when the stop is understood

    Scenario: A stop said after a paused clip resumed stops it before its moved end
      Given the assistant is playing the recording "sample.wav"
      And the clip paused under the speaker at 1 s
      And the clip resumed at 4 s
      When the speaker asks to stop with "Stop."
      Then the assistant's voice stops when the stop is understood

    Scenario: A stop said after the moved end of a clip stops nothing
      Given the assistant is playing the recording "sample.wav"
      And the clip paused under the speaker at 1 s
      And the clip resumed at 1.5 s
      When the speaker asks to stop with "Stop."
      Then the assistant's voice is not stopped

    Scenario: The end of a clip still arriving moves with its pause
      Given the assistant is silent
      And the assistant played the recording "sample.wav"
      And the first piece of the recording "sample.wav" was ready
      And the clip paused under the speaker at 1 s
      And the clip resumed at 4 s
      And the rest of the recording "sample.wav" arrived
      When the speaker asks to stop with "Stop."
      Then the assistant's voice stops when the stop is understood

    Scenario: A reply voiced while a clip is paused leaves the clip to the speaker's voice
      Given the assistant is playing the recording "sample.wav"
      And the clip paused under the speaker at 1 s
      And the assistant replied "Nice."
      And the assistant's voice for "Nice." was ready
      When the speaker starts talking at 6 s
      Then the assistant's voice is not stopped

    Scenario: A clip paused again before it resumes moves by its whole pause
      Given the assistant is playing the recording "sample.wav"
      And the clip paused under the speaker at 1 s
      And the clip paused under the speaker at 2 s
      And the clip resumed at 4 s
      When the speaker asks to stop with "Stop."
      Then the assistant's voice stops when the stop is understood

    Scenario: A clip that resumes without having paused moves nothing
      Given the assistant is playing the recording "sample.wav"
      And the clip resumed at 4 s
      When the speaker asks to stop with "Stop."
      Then the assistant's voice is not stopped

    Scenario: A voice heard during a pause does not find a clip over before it
      Given the assistant is playing the recording "sample.wav"
      And the assistant replied "Nice."
      And the first piece of the assistant's voice for "Nice." was ready
      And the clip paused under the speaker at 4 s
      And the clip resumed at 6 s
      When the speaker starts talking at 4.5 s
      Then no clip is set aside
      And the assistant's voice stops from 4.5 s

    Scenario: A voice heard during a pause does not find a clip over as it began
      Given the assistant is playing the recording "sample.wav"
      And the assistant replied "Nice."
      And the first piece of the assistant's voice for "Nice." was ready
      And the clip paused under the speaker at 3 s
      And the clip resumed at 5 s
      When the speaker starts talking at 4 s
      Then no clip is set aside
      And the assistant's voice stops from 4 s

    Scenario: The hold music waits for the moved end of a clip
      Given the assistant is working on "Play me something."
      And the assistant played the recording "sample.wav"
      And the recording "sample.wav" was ready
      And the clip paused under the speaker at 5 s
      When the clip resumes at 7 s
      Then the hold music waits for the end of that voice

  Rule: While a clip plays, the speaker is answered at once and the clip waits for the answer
    When the speaker talks over a clip, the bridge sets the clip aside where it was, with what the
    assistant still had to say after it. The acknowledgement of their words and the assistant's answer
    are said at once, before the rest of the clip. Once nobody speaks, everything heard is answered, the
    answer is said and the assistant's turn is over, the bridge brings the clip back: it plays on from
    where it was, then the sentences that waited for its end. A stop said by the speaker, or a cut by a
    program, stops the clip set aside too; the speaker's voice over the answer cuts the answer only.

    Scenario: Speaking over a clip sets it aside
      Given the assistant is playing the recording "sample.wav" for 10 s
      When the speaker starts talking
      Then the clip is set aside

    Scenario: Speaking over the assistant's voice before a clip sets nothing aside
      Given the assistant is replying "Listen." then the recording "sample.wav"
      When the speaker starts talking
      Then no clip is set aside

    Scenario: The answer to words said over a clip is said at once
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      And the speaker said "Louder."
      And the speaker stayed silent
      And the assistant replied "Sure."
      When the assistant's voice for "Sure." is ready
      Then the assistant's voice for "Sure." plays until 6.0 s

    Scenario: A sentence that waited for the end of the clip still waits while the speaker is answered
      Given the assistant is playing the recording "sample.wav" for 10 s, then "Nice."
      And the speaker started talking
      And the speaker said "Louder."
      And the speaker stayed silent
      When the assistant replies "Sure."
      Then the assistant starts saying "Sure."

    Scenario: The clip waits while the assistant has still to answer
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      And the speaker said "Louder."
      When the speaker stays silent
      Then the clip does not come back yet

    Scenario: The clip comes back once the answer is said and the assistant's turn is over
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      And the speaker said "Louder."
      And the speaker stayed silent
      And the assistant replied "Sure."
      And the assistant's voice for "Sure." was ready
      When the assistant's turn is over
      Then the clip comes back at 6 s

    Scenario: The clip is brought back once its wait ends
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      And the speaker said "Louder."
      And the speaker stayed silent
      And the assistant replied "Sure."
      And the assistant's voice for "Sure." was ready
      And the assistant's turn was over
      When the wait for the clip ends at 6 s
      Then the clip is brought back

    Scenario: The clip does not come back while the answer is still said
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      And the speaker said "Louder."
      And the speaker stayed silent
      And the assistant replied "Sure."
      And the assistant's voice for "Sure." was ready
      And the assistant's turn was over
      When the wait for the clip ends at 5.5 s
      Then the clip is not brought back

    Scenario: A clip whose wait ends while the answer is still said waits again for its end
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      And the speaker said "Louder."
      And the speaker stayed silent
      And the assistant replied "Sure."
      And the assistant's voice for "Sure." was ready
      And the assistant's turn was over
      When the wait for the clip ends at 5.5 s
      Then the clip comes back at 6 s

    Scenario: The clip waits while the speaker begins new words
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      And the speaker said "Louder."
      And the speaker stayed silent
      And the assistant replied "Sure."
      And the assistant's voice for "Sure." was ready
      And the speaker began some words
      When the assistant's turn is over
      Then the clip does not come back yet

    Scenario: The sentence that waited for the clip is said after the rest of the clip
      Given the assistant is playing the recording "sample.wav" for 10 s, then "Nice."
      And the speaker started talking
      And the speaker said "Louder."
      And the speaker stayed silent
      And the assistant's turn was over
      And the clip came back at 6 s
      When the assistant's voice for "Nice." is ready
      Then the assistant's voice for "Nice." plays until 16.0 s

    Scenario: A noise over a clip lets it come back
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      When the speaker only makes a noise
      Then the clip comes back at 1 s

    Scenario: A stop said over a clip set aside stops the clip
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      When the speaker asks to stop with "Stop."
      Then the clip stops

    Scenario: The speaker's voice over the answer leaves the clip set aside
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      And the speaker said "Louder."
      And the speaker stayed silent
      And the assistant replied "Sure."
      And the assistant's voice for "Sure." was ready
      When the speaker starts talking at 5.5 s
      Then the clip stays set aside

    Scenario: A cut by a program stops a clip set aside
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      When a program cuts the bridge off
      Then the clip stops

  Rule: The assistant can stop the clip that plays
    The assistant has a tool to stop a clip at the speaker's request, said in their own words. It stops
    the clip that plays, set aside or not, and the sentences that waited for its end follow at once.
    Only what comes after the clip moves: what comes before it plays to its end, and a silent
    sentence after it takes no time.

    Scenario: The assistant stops the clip that plays
      Given the assistant is playing the recording "sample.wav" for 10 s
      When the assistant stops the clip
      Then the clip stops

    Scenario: The assistant stops a clip set aside
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      When the assistant stops the clip
      Then the clip stops

    Scenario: The assistant stops a clip still arriving
      Given the assistant is silent
      And the assistant played the recording "sample.wav"
      And the first piece of the recording "sample.wav" was ready
      When the assistant stops the clip
      Then the synthesis under way is abandoned

    Scenario: The sentence after a stopped clip is said without waiting for its planned end
      Given the assistant is playing the recording "sample.wav" for 10 s, then "Nice."
      And the assistant stopped the clip
      When the assistant's voice for "Nice." is ready
      Then the assistant's voice for "Nice." plays until 6.0 s

    Scenario: A silent sentence after a stopped clip does not hold back the next one
      Given the assistant is playing the recording "sample.wav" for 10 s, then a silent sentence, then "Nice."
      And the assistant stopped the clip
      When the assistant's voice for "Nice." is ready
      Then the assistant's voice for "Nice." plays until 6.0 s

    Scenario: Stopping a silent clip still to come leaves the sentence before it whole
      Given the assistant is replying "Hello." for 10 s, then the silent recording "empty.wav", then "Nice."
      And the assistant stopped the clip
      When the assistant's voice for "Nice." is ready
      Then the assistant's voice for "Nice." plays until 11.0 s

    Scenario: Stopping a clip when none plays does nothing
      Given the assistant is silent
      When the assistant stops the clip
      Then nothing happens

  Rule: The bridge announces the agents at work once nobody speaks
    The bridge says how many agents are at work each time their count changes to two or more,
    from clips voiced at startup. A single agent at work is never announced: the hold music already
    tells that the assistant works. The end of the last one has a rule of its own. It never cuts the assistant's voice nor the speaker's: the
    announcement waits for the end of the assistant's reply and of the speaker's words, and only the
    latest count is said.

    Scenario: A second agent starting while all is silent is announced at once
      Given the assistant is silent
      When an agent starts and 2 are at work
      Then the bridge announces 2 at work

    Scenario: An agent finishing is announced with the agents left at work
      Given the assistant is silent
      When an agent finishes and 2 are left at work
      Then the bridge announces 2 at work

    Scenario: A single agent at work is not announced
      Given the assistant is silent
      When an agent starts and 1 is at work
      Then the bridge announces nothing

    Scenario: An agent finishing with a single one left is not announced
      Given the assistant is silent
      When an agent finishes and 1 is left at work
      Then the bridge announces nothing

    Scenario: The last agent finishing is not announced at once
      Given the assistant is silent
      When an agent finishes and 0 are left at work
      Then the bridge announces nothing

    Scenario: An agent resumed is announced with the agents at work
      Given the assistant is silent
      When an agent is resumed and 2 are at work
      Then the bridge announces 2 at work

    Scenario: An agent paused and resumed while the speaker talks is announced once
      Given the speaker is talking
      And an agent finished and 2 are left at work
      And an agent was resumed and 3 are at work
      And the speaker said "Where are we?"
      And the speaker stayed silent
      When the acknowledgement is ready
      Then the bridge announces 3 at work only

    Scenario: A count falling below two drops the announcement still waiting
      Given the speaker is talking
      And an agent started and 2 are at work
      And an agent finished and 1 is left at work
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge announces nothing

    Scenario: An agent starting while the assistant replies waits for its reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When an agent starts and 2 are at work
      Then the bridge announces nothing

    Scenario: The announcement follows the last sentence of the assistant's reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And an agent started and 2 are at work
      When the assistant's voice for "I found three of them." is ready
      Then the announcement follows the assistant's voice

    Scenario: The announcement follows a reply that cannot be voiced
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And an agent started and 2 are at work
      When the assistant's voice for "I found three of them." fails
      Then the bridge announces 2 at work

    Scenario: An agent starting while the speaker talks waits for their words
      Given the speaker is talking
      When an agent starts and 2 are at work
      Then nothing happens

    Scenario: An agent starting while the speaker begins some words waits for them
      Given the assistant is silent
      And the speaker began some words
      When an agent starts and 2 are at work
      Then nothing happens

    Scenario: The announcement follows the acknowledgement of the speaker's words
      Given the speaker is talking
      And an agent started and 2 are at work
      And the speaker said "Where are we?"
      And the speaker stayed silent
      When the acknowledgement is ready
      Then the announcement follows the acknowledgement

    Scenario: The announcement is made after a sound too short to be heard
      Given the assistant is silent
      And the speaker began some words
      And an agent started and 2 are at work
      When the speaker makes a sound too short to be heard
      Then the bridge announces 2 at work

    Scenario: The announcement is made after a noise
      Given the speaker is talking
      And an agent started and 2 are at work
      When the speaker only makes a noise
      Then the bridge announces 2 at work

    Scenario: Only the latest count is announced
      Given the speaker is talking
      And an agent started and 2 are at work
      And an agent started and 3 are at work
      And the speaker said "Where are we?"
      And the speaker stayed silent
      When the acknowledgement is ready
      Then the bridge announces 3 at work only

    Scenario: An announcement is made once
      Given the assistant is silent
      And an agent started and 2 are at work
      When the speaker only makes a noise
      Then nothing happens

    Scenario: The announcement leaves the hold music to the mix
      Given the hold music plays
      When an agent starts and 2 are at work
      Then the hold music is not stopped again

    Scenario: An announcement after the assistant's reply leaves the hold music to the end of its voice
      Given the assistant is working on "Where are we?"
      And the assistant replied "Good."
      And an agent started and 2 are at work
      When the assistant's voice for "Good." is ready
      Then the hold music waits for the end of that voice

    Scenario: An assistant done after an announcement keeps the hold music for the agents at work
      Given the hold music plays
      And an agent started and 2 are at work
      When the assistant is done
      Then the hold music is not stopped again

    Scenario: An agent changing during the goodbye is not announced
      Given the assistant is silent
      And the assistant said goodbye with "See you tomorrow."
      And the assistant's voice for "See you tomorrow." was ready
      When an agent starts and 2 are at work
      Then nothing happens

  Rule: The bridge says that no work is left once the last work ended and the assistant says nothing
    When the last agent at work ends, the hold music stops. The assistant may then answer with the result:
    its answer comes alone. When it ends its turn without a word, the bridge says once, in a fixed
    sentence, that no work is left, so that the silence is not taken for work that goes on.

    Scenario: The last work that ends without an answer is announced by the bridge
      Given the assistant is silent
      And an agent started and 1 is at work
      And an agent finished and 0 are left at work
      And the assistant went back to work
      When the assistant is done
      Then the bridge says that no work is left

    Scenario: The end of the last work stops the hold music before anything is said
      Given the hold music plays
      And an agent started and 1 is at work
      And the assistant is done
      When an agent finishes and 0 are left at work
      Then the hold music stops

    Scenario: The end of the last work waits for the assistant before it is announced
      Given the assistant is silent
      And an agent started and 1 is at work
      When an agent finishes and 0 are left at work
      Then the bridge announces nothing

    Scenario: A work that leaves another one running is not announced as the last
      Given the assistant is silent
      And an agent started and 2 are at work
      And an agent finished and 1 is left at work
      When the assistant is done
      Then the bridge announces nothing

    Scenario: The answer of the assistant replaces the announcement of the last work
      Given the assistant is silent
      And an agent started and 1 is at work
      And an agent finished and 0 are left at work
      And the assistant replied "The tests pass."
      And the assistant's voice for "The tests pass." was ready
      When the assistant is done
      Then the bridge announces nothing

    Scenario: A last work that ends while the assistant speaks is not announced
      Given the assistant is silent
      And an agent started and 1 is at work
      And the assistant replied "The tests pass."
      And an agent finished and 0 are left at work
      And the assistant's voice for "The tests pass." was ready
      When the assistant is done
      Then the bridge announces nothing

    Scenario: A last work that ends during the assistant's turn is announced at the end of a turn without a word
      Given the assistant is silent
      And the assistant went back to work
      And an agent started and 1 is at work
      And an agent finished and 0 are left at work
      When the assistant is done
      Then the bridge says that no work is left

    Scenario: Work that starts again is not announced as ended
      Given the assistant is silent
      And an agent started and 1 is at work
      And an agent finished and 0 are left at work
      And an agent was resumed and 1 is at work
      When the assistant is done
      Then the bridge announces nothing

    Scenario: The end of the last work is announced once
      Given the assistant is silent
      And an agent started and 1 is at work
      And an agent finished and 0 are left at work
      And the bridge said that no work is left
      When the assistant is done
      Then the bridge announces nothing

    Scenario: The end of the last work waits for the speaker's words
      Given the assistant is silent
      And an agent started and 1 is at work
      And an agent finished and 0 are left at work
      And the speaker began some words
      When the assistant is done
      Then the bridge announces nothing

    Scenario: The end of the last work is announced after a sound too short to be heard
      Given the assistant is silent
      And an agent started and 1 is at work
      And an agent finished and 0 are left at work
      And the speaker began some words
      And the assistant is done
      When the speaker makes a sound too short to be heard
      Then the bridge says that no work is left

    Scenario: An announcement of the last work still waiting gives way to the assistant's new work
      Given the assistant is silent
      And an agent started and 1 is at work
      And an agent finished and 0 are left at work
      And the speaker began some words
      And the assistant is done
      And the assistant went back to work
      When the speaker makes a sound too short to be heard
      Then the bridge announces nothing

    Scenario: An announcement of the last work put off by the assistant's new work is made when it ends without a word
      Given the assistant is silent
      And an agent started and 1 is at work
      And an agent finished and 0 are left at work
      And the speaker began some words
      And the assistant is done
      And the assistant went back to work
      And the speaker made a sound too short to be heard
      When the assistant is done
      Then the bridge says that no work is left

    Scenario: An announcement of the last work still waiting gives way to the assistant's answer
      Given the assistant is silent
      And an agent started and 1 is at work
      And an agent finished and 0 are left at work
      And the speaker is talking
      And the assistant is done
      And the assistant replied "The tests pass."
      And the speaker only made a noise
      When the assistant's voice for "The tests pass." is ready
      Then the bridge announces nothing

  Rule: A program of the user has the bridge say a notification at the first pause
    A program of the same user, such as a timer that rings or a task that ends, may ask the bridge to say a
    sentence, with its kind. What is heard has three priorities, set by the bridge from the kind of sound
    and never by the program: the speaker's voice and the assistant's first, then the notifications,
    then the hold music and the sound of the user's tools. A notification is voiced at once, never plays
    over a voice, and is said at the first pause, once nobody speaks and the assistant has nothing left
    to say; the hold music goes down under it, in the mix. One that finds no pause before the delay set for its kind
    is never said. The assistant is told, from fixed sentences, the kind of each notification said or
    never said, never its words.

    Scenario: A notification is voiced as soon as it is asked
      Given the assistant is silent
      When a program asks to say "Your tea is ready." as a timer
      Then the bridge voices the notification "Your tea is ready."

    Scenario: A notification waits for a pause no longer than the delay of its kind
      Given the assistant is silent
      When a program asks to say "Your tea is ready." as a timer
      Then the notification waits for a pause at most 60.0 s

    Scenario: A notification voiced while all is silent is said at once
      Given the assistant is silent
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." is ready
      Then the bridge says the notification "Your tea is ready."

    Scenario: The assistant is told the kind of a notification said
      Given the assistant is silent
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." is ready
      Then the assistant is told that a timer notification was said

    Scenario: A notification is not said over the speaker
      Given the speaker is talking
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." is ready
      Then the bridge says no notification

    Scenario: A notification is not said while the speaker begins some words
      Given the assistant is silent
      And the speaker began some words
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." is ready
      Then the bridge says no notification

    Scenario: A notification follows the acknowledgement of the speaker's words
      Given the speaker is talking
      And a program asked to say "Your tea is ready." as a timer
      And the voice of the notification "Your tea is ready." was ready
      And the speaker said "Where are we?"
      And the speaker stayed silent
      When the acknowledgement is ready
      Then the notification follows the acknowledgement

    Scenario: A notification is not said over the assistant's reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." is ready
      Then the bridge says no notification

    Scenario: A notification follows the last sentence of the assistant's reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And a program asked to say "Your tea is ready." as a timer
      And the voice of the notification "Your tea is ready." was ready
      When the assistant's voice for "I found three of them." is ready
      Then the notification follows the assistant's voice

    Scenario: A notification is not said during the goodbye
      Given the assistant is silent
      And the assistant said goodbye with "See you tomorrow."
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." is ready
      Then the bridge says no notification

    Scenario: A notification leaves the hold music to the mix
      Given the hold music plays
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." is ready
      Then the hold music is not stopped again

    Scenario: A notification while the assistant works brings no new wait for the hold music
      Given the assistant is working on "Where are we?"
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." is ready
      Then the bridge waits for no hold music

    Scenario: A reply after a notification plays after it
      Given the assistant is silent
      And a program asked to say "Your tea is ready." as a timer
      And the voice of the notification "Your tea is ready." was ready
      And the notification played for 2.0 s
      And the assistant replied "I found three of them."
      When the assistant's voice for "I found three of them." is ready
      Then the assistant's voice for "I found three of them." plays until 8.0 s

    Scenario: Notifications are said in the order they were asked
      Given the speaker is talking
      And a program asked to say "Your tea is ready." as a timer
      And a program asked to say "The tests pass." as a task
      And the voice of the notification "The tests pass." was ready
      And the voice of the notification "Your tea is ready." was ready
      And the speaker said "Where are we?"
      And the speaker stayed silent
      When the acknowledgement is ready
      Then the bridge says "Your tea is ready." then "The tests pass."

    Scenario: A notification is said once
      Given the assistant is silent
      And a program asked to say "Your tea is ready." as a timer
      And the voice of the notification "Your tea is ready." was ready
      When the speaker only makes a noise
      Then nothing happens

    Scenario: A notification still waiting after a cut is said at the next pause
      Given the speaker is talking
      And a program asked to say "Your tea is ready." as a timer
      And the voice of the notification "Your tea is ready." was ready
      And a program cut the bridge off
      And the speaker said "Where are we?"
      And the speaker stayed silent
      When the acknowledgement is ready
      Then the bridge says the notification "Your tea is ready."

    Scenario: A notification that finds no pause before its delay is never said
      Given the speaker is talking
      And a program asked to say "Your tea is ready." as a timer
      And the voice of the notification "Your tea is ready." was ready
      And the notification "Your tea is ready." expired
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge says no notification

    Scenario: The assistant is told the kind of a notification never said
      Given the speaker is talking
      And a program asked to say "Your tea is ready." as a timer
      When the notification "Your tea is ready." expires
      Then the assistant is told that a timer notification was never said

    Scenario: A notification already said does not expire
      Given the assistant is silent
      And a program asked to say "Your tea is ready." as a timer
      And the voice of the notification "Your tea is ready." was ready
      When the notification "Your tea is ready." expires
      Then nothing happens

    Scenario: A notification whose voice fails is never said
      Given the assistant is silent
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." fails
      Then the assistant is told that a timer notification was never said

    Scenario: A voice that comes for a notification already expired is not said
      Given the speaker is talking
      And a program asked to say "Your tea is ready." as a timer
      And the notification "Your tea is ready." expired
      When the voice of the notification "Your tea is ready." is ready
      Then nothing happens

  Rule: The acknowledgements and announcements the bridge plays count in what it plays
    The bridge plays its acknowledgements, announcements and warnings itself, from clips voiced at startup,
    then tells turn taking how long each one lasts. The reply plays after them, the hold music waits for
    their end, and the speaker's words cut them. The voice alone does not: without headphones, a clip
    comes back to the microphone as voice before it is transcribed, and would cut itself.

    Scenario: A reply after an acknowledgement plays after it
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement played for 2.0 s
      And the assistant replied "I found three of them."
      When the assistant's voice for "I found three of them." is ready
      Then the assistant's voice for "I found three of them." plays until 8.0 s

    Scenario: A reply after an announcement plays after it
      Given the assistant is silent
      And an agent started and 2 are at work
      And the announcement played for 2.0 s
      And the assistant replied "I found three of them."
      When the assistant's voice for "I found three of them." is ready
      Then the assistant's voice for "I found three of them." plays until 8.0 s

    Scenario: An announcement after the assistant's voice plays after it
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      And the announcement played for 2.0 s
      And the assistant replied "Shall I open them?"
      When the assistant's voice for "Shall I open them?" is ready
      Then the assistant's voice for "Shall I open them?" plays until 9.0 s

    Scenario: The hold music waits for the end of the acknowledgement
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      When the acknowledgement plays for 2.0 s
      Then the bridge waits for the hold music for 2.0 s

    Scenario: An acknowledgement while no hold music is awaited brings none
      Given the assistant is silent
      And the speaker said "Can you hear me?", of a route its acknowledgement answers
      And the speaker stayed silent
      When the acknowledgement plays for 2.0 s
      Then nothing happens

    Scenario: Words said over an acknowledgement cut it
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement played for 2.0 s
      When the speaker says "No." over the acknowledgement
      Then the acknowledgement stops

    Scenario: Words that cut an acknowledgement reach the assistant plainly
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement played for 2.0 s
      And the speaker said "No." over the acknowledgement
      When the speaker stays silent
      Then the assistant hears "No."

    Scenario: Words said over an acknowledgement drop the reply held behind it
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement played for 2.0 s
      And the assistant replied "I found three of them."
      And the assistant's voice for "I found three of them." was ready
      When the speaker says "No." over the acknowledgement
      Then the assistant has nothing left to say

    Scenario: Words said over an acknowledgement with a reply held behind it reach the assistant as an interruption
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement played for 2.0 s
      And the assistant replied "I found three of them."
      And the assistant's voice for "I found three of them." was ready
      And the speaker said "No." over the acknowledgement
      When the speaker stays silent
      Then the assistant hears "No." as an interruption

    Scenario: A word of approval said over an acknowledgement does not cut it
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement played for 2.0 s
      When the speaker approves with "Yes." over the acknowledgement
      Then the acknowledgement is not stopped

    Scenario: Words said as an acknowledgement ends cut nothing
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement played for 1.0 s
      When the speaker says "No." over the acknowledgement
      Then the acknowledgement is not stopped

    Scenario: The voice alone does not cut an acknowledgement, which its own echo would do
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement played for 2.0 s
      When the speaker's voice is detected over the acknowledgement
      Then the acknowledgement is not stopped

    Scenario: Cutting the assistant's voice also drops an announcement queued after it
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      And the announcement played for 2.0 s
      And the speaker cut the assistant off
      And the speaker said "Wait."
      And the speaker stayed silent
      And the assistant replied "Shall I open them?"
      When the assistant's voice for "Shall I open them?" is ready
      Then the assistant's voice for "Shall I open them?" plays until 6.0 s

    Scenario: A word that cuts the assistant's voice also drops an announcement queued after it
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      And the announcement played for 2.0 s
      And the speaker said "No." over the voice
      And the speaker stayed silent
      And the assistant replied "Shall I open them?"
      When the assistant's voice for "Shall I open them?" is ready
      Then the assistant's voice for "Shall I open them?" plays until 6.0 s

    Scenario: A reply resumed after a noise does not wait for an announcement the cut dropped
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      And the announcement played for 2.0 s
      And the speaker cut the assistant off
      And the speaker only made a noise
      When the assistant's voice for "I found three of them." is ready
      Then the assistant's voice for "I found three of them." plays until 6.0 s

    Scenario: A reply after words that cut an acknowledgement does not wait for its end
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement played for 2.0 s
      And the speaker said "No." over the acknowledgement
      And the speaker stayed silent
      And the assistant replied "I found three of them."
      When the assistant's voice for "I found three of them." is ready
      Then the assistant's voice for "I found three of them." plays until 7.0 s

    Scenario: An announcement over the hold music brings no new wait for it
      Given the hold music plays
      When the announcement plays for 2.0 s
      Then nothing happens

  Rule: An acknowledgement cut by the voice comes back after a noise, as the reply it holds back does
    The speaker's voice cuts a reply waiting behind an acknowledgement, and the acknowledgement with it.
    A noise, which is no utterance, brings the reply back, and the acknowledgement first, played again
    from its start; words drop both. The voice alone never cuts an acknowledgement with no reply behind
    it, so a noise leaves it playing.

    Scenario: A noise after the voice cut an acknowledgement plays it again
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement was ready
      And the acknowledgement played for 2.0 s
      And the assistant replied "I found three of them."
      And the assistant's voice for "I found three of them." was ready
      And the speaker's voice was detected over the acknowledgement
      When the speaker only makes a noise
      Then the bridge plays the acknowledgement

    Scenario: The reply held behind an acknowledgement played again follows it
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement was ready
      And the acknowledgement played for 2.0 s
      And the assistant replied "I found three of them."
      And the assistant's voice for "I found three of them." was ready
      And the speaker's voice was detected over the acknowledgement
      When the speaker only makes a noise
      Then the acknowledgement plays again before the reply

    Scenario: An acknowledgement played again and cut again comes back after the next noise
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement was ready
      And the acknowledgement played for 2.0 s
      And the assistant replied "I found three of them."
      And the assistant's voice for "I found three of them." was ready
      And the speaker's voice was detected over the acknowledgement
      And the speaker only made a noise
      And the acknowledgement played for 2.0 s
      And the speaker started talking at 7.5 s
      When the speaker only makes a noise
      Then the bridge plays the acknowledgement

    Scenario: A noise after the voice came just as the acknowledgement ended does not play it again
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement was ready
      And the acknowledgement played for 2.0 s
      And the assistant replied "I found three of them."
      And the assistant's voice for "I found three of them." was ready
      And the speaker started talking at 7 s
      When the speaker only makes a noise
      Then the bridge plays no acknowledgement

    Scenario: A noise over an acknowledgement with no reply behind it leaves it playing
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement was ready
      And the acknowledgement played for 2.0 s
      And the speaker's voice was detected over the acknowledgement
      When the speaker only makes a noise
      Then nothing happens

    Scenario: A noise after words that cut an acknowledgement does not play it again
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement was ready
      And the acknowledgement played for 2.0 s
      And the assistant replied "I found three of them."
      And the assistant's voice for "I found three of them." was ready
      And the speaker's voice was detected over the acknowledgement
      And the speaker said "No." over the acknowledgement
      And the speaker stayed silent
      When the speaker only makes a noise
      Then the bridge plays no acknowledgement

    Scenario: A noise after the voice cut the reply that followed an acknowledgement does not play it again
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement was ready
      And the acknowledgement played for 2.0 s
      And the assistant replied "I found three of them."
      And the assistant's voice for "I found three of them." was ready
      And the speaker started talking at 7.5 s
      When the speaker only makes a noise
      Then the bridge plays no acknowledgement

    Scenario: A noise after the voice cut the reply to words said over an acknowledgement does not play it again
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement was ready
      And the acknowledgement played for 2.0 s
      And the speaker said "No." over the acknowledgement
      And the speaker stayed silent
      And the assistant replied "I found three of them."
      And the assistant's voice for "I found three of them." was ready
      And the speaker started talking at 6.5 s
      When the speaker only makes a noise
      Then the bridge plays no acknowledgement

  Rule: An uninterruptible notification goes on over the speaker, for a bounded time
    The settings may name kinds of notification whose sentence the speaker's words do not cut, such as a
    warning before an irreversible action, for a few seconds from its start. What the sentence still holds
    past them is cut as any other is. What is said over it is heard and reaches the assistant as usual, and
    a program of the user still cuts it.

    Scenario: A notification asked as uninterruptible is said as such
      Given the assistant is silent
      And a program asked to say "The disk will be erased." as a warning, uninterruptible for 3.0 s
      When the voice of the notification "The disk will be erased." is ready
      Then the bridge says the notification "The disk will be erased.", uninterruptible for 3.0 s

    Scenario: Words said over an uninterruptible notification do not cut it
      Given the assistant is silent
      And the notification played for 2.0 s, uninterruptible for 3.0 s
      When the speaker says "No." over the notification
      Then the notification is not stopped

    Scenario: Words said over an uninterruptible notification reach the assistant
      Given the assistant is silent
      And the notification played for 2.0 s, uninterruptible for 3.0 s
      And the speaker said "No." over the notification
      When the speaker stays silent
      Then the assistant hears "No."

    Scenario: Words said over a notification longer than it is uninterruptible cut what is past it
      Given the assistant is silent
      And the notification played for 5.0 s, uninterruptible for 3.0 s
      When the speaker says "No." over the notification
      Then the notification stops

    Scenario: A reply waits for the uninterruptible part of a notification that words cut
      Given the assistant is silent
      And the notification played for 5.0 s, uninterruptible for 3.0 s
      And the speaker said "No." over the notification
      And the speaker stayed silent
      And the assistant replied "I stopped."
      When the assistant's voice for "I stopped." is ready
      Then the assistant's voice for "I stopped." plays until 9.0 s

    Scenario: A notification is cut by words said past the time it is uninterruptible for
      Given the assistant is silent
      And the notification played for 5.0 s, uninterruptible for 0.5 s
      And the speaker said "No." over the notification
      And the speaker stayed silent
      And the assistant replied "I stopped."
      When the assistant's voice for "I stopped." is ready
      Then the assistant's voice for "I stopped." plays until 7.0 s

    Scenario: A program cuts even an uninterruptible notification
      Given the assistant is silent
      And the notification played for 5.0 s, uninterruptible for 3.0 s
      And a program cut the bridge off
      And the assistant replied "I stopped."
      When the assistant's voice for "I stopped." is ready
      Then the assistant's voice for "I stopped." plays until 6.0 s

  Rule: A goodbye ends the session only once the speaker says yes
    The bridge never ends a session on its own: a noise heard as a goodbye must not cut the speaker off
    from the work under way. Once the goodbye is said, the bridge asks whether to end the session, and
    only a yes the speaker says ends it. Anything else, a no, other words or a silence that lasts, keeps
    the session going as if no goodbye had been said.

    Scenario: The goodbye asks the speaker whether to end the session
      Given the assistant is silent
      And the assistant said goodbye with "See you tomorrow."
      When the assistant's voice for "See you tomorrow." is ready
      Then the assistant starts saying "Shall I end the session?"

    Scenario: The goodbye alone never ends the session
      Given the assistant is silent
      And the assistant said goodbye with "See you tomorrow."
      When the assistant's voice for "See you tomorrow." is ready
      Then the bridge does not leave yet

    Scenario: The bridge waits a while for the speaker's yes once the question is said
      Given the assistant is silent
      And the assistant said goodbye with "See you tomorrow."
      And the assistant's voice for "See you tomorrow." was ready
      When the assistant's voice for "Shall I end the session?" is ready
      Then the bridge waits for the speaker's yes until 17.0 s

    Scenario: The goodbye waits for the sentences before it
      Given the assistant is silent
      And the assistant replied "It is pushed."
      And the assistant said goodbye with "See you tomorrow."
      When the assistant's voice for "It is pushed." is ready
      Then the bridge does not leave yet
      And the assistant starts saying "See you tomorrow."

    Scenario: A goodbye that cannot be voiced still asks whether to end the session
      Given the assistant is silent
      And the assistant said goodbye with "See you tomorrow."
      When the assistant's voice for "See you tomorrow." fails
      Then the assistant starts saying "Shall I end the session?"

    Scenario: A question that cannot be voiced still waits for the speaker's yes
      Given the assistant is silent
      And the assistant said goodbye with "See you tomorrow."
      And the assistant's voice for "See you tomorrow." was ready
      When the assistant's voice for "Shall I end the session?" fails
      Then the bridge waits for the speaker's yes until 16.0 s

    Scenario: With no voice at all, the wait for the yes starts at once
      Given the assistant is silent
      And the assistant said goodbye with "See you tomorrow."
      And the assistant's voice for "See you tomorrow." failed
      When the assistant's voice for "Shall I end the session?" fails
      Then the bridge waits for the speaker's yes until 10.0 s

    Scenario: A goodbye with nothing to say still asks whether to end the session
      Given the assistant is silent
      When the assistant says goodbye with nothing to say
      Then the assistant starts saying "Shall I end the session?"

    Scenario: A goodbye sentence that cannot be voiced leaves the question for after the next one
      Given the assistant is silent
      And the assistant said a goodbye in two sentences, "See you." and "Talk tomorrow."
      When the assistant's voice for "See you." fails
      Then the assistant has only "Talk tomorrow." left to say

    Scenario: The next conversation asks too before a goodbye ends it
      Given the assistant is silent
      And the conversation ended
      And the next conversation started
      And the assistant said goodbye with "See you tomorrow."
      And the assistant's voice for "See you tomorrow." was ready
      When the assistant's voice for "Shall I end the session?" is ready
      Then the bridge waits for the speaker's yes until 17.0 s

    Scenario: A yes ends the session
      Given the assistant is silent
      And the bridge asked whether to end the session
      When the speaker says yes with "Yes."
      Then the bridge leaves once the yes is heard

    Scenario: A second yes does not leave twice
      Given the assistant is silent
      And the bridge asked whether to end the session
      And the speaker said yes with "Yes."
      When the speaker says yes with "Yes."
      Then the bridge does not leave yet

    Scenario: A yes that ends the session never reaches the assistant
      Given the assistant is silent
      And the bridge asked whether to end the session
      And the speaker said yes with "Yes."
      When the speaker stays silent
      Then the assistant hears nothing yet

    Scenario: A yes said while the question still plays ends the session
      Given the assistant is silent
      And the bridge is asking whether to end the session
      When the speaker says yes with "Yes."
      Then the bridge leaves once the yes is heard

    Scenario: A yes said before the question is voiced is only words
      Given the assistant is silent
      And the assistant said goodbye with "See you tomorrow."
      And the assistant's voice for "See you tomorrow." was ready
      And the first piece of the assistant's voice for "Shall I end the session?" was ready
      And the speaker cut the assistant off
      When the speaker says yes with "Yes."
      Then the bridge does not leave yet

    Scenario: A yes said over the goodbye is only words
      Given the assistant is silent
      And the assistant is saying goodbye with "See you tomorrow."
      And the speaker cut the assistant off
      When the speaker says yes with "Yes."
      Then the bridge does not leave yet

    Scenario: A yes with no goodbye behind it is only words
      Given the assistant is silent
      And the speaker said yes with "Yes."
      When the speaker stays silent
      Then the assistant hears "Yes."

    Scenario: A noise while the bridge waits for the yes keeps it waiting
      Given the assistant is silent
      And the bridge asked whether to end the session
      And the speaker only made a noise
      When the speaker says yes with "Yes."
      Then the bridge leaves once the yes is heard

    Scenario: Other words keep the session going
      Given the assistant is silent
      And the bridge asked whether to end the session
      And the speaker said "No, one more thing."
      When the speaker stays silent
      Then the assistant hears "No, one more thing."

    Scenario: Other words decline the end of the session
      Given the assistant is silent
      And the bridge asked whether to end the session
      When the speaker says "No, one more thing."
      Then the bridge keeps the session, since the speaker declined

    Scenario: A yes once the end was declined is only words
      Given the assistant is silent
      And the bridge asked whether to end the session
      And the speaker said "No, one more thing."
      And the speaker stayed silent
      When the speaker says yes with "Yes."
      Then the bridge does not leave yet

    Scenario: A silence that lasts keeps the session going
      Given the assistant is silent
      And the bridge asked whether to end the session
      When the wait for the speaker's yes ends
      Then the bridge keeps the session, since no yes came in time

    Scenario: The wait for the yes that ends while the speaker speaks waits for the end of the words
      Given the assistant is silent
      And the bridge asked whether to end the session
      And the speaker began some words
      When the wait for the speaker's yes ends
      Then nothing happens

    Scenario: A yes the speaker was saying when the wait ended still ends the session
      Given the assistant is silent
      And the bridge asked whether to end the session
      And the speaker began some words
      And the wait for the speaker's yes ended
      When the speaker says yes with "Yes."
      Then the bridge leaves once the yes is heard

    Scenario: A noise the speaker was making when the wait ended keeps the session going
      Given the assistant is silent
      And the bridge asked whether to end the session
      And the speaker began some words
      And the wait for the speaker's yes ended
      When the speaker only makes a noise
      Then the bridge keeps the session, since no yes came in time

    Scenario: A sound too short the speaker was making when the wait ended keeps the session going
      Given the assistant is silent
      And the bridge asked whether to end the session
      And the speaker began some words
      And the wait for the speaker's yes ended
      When the speaker makes a sound too short to be heard
      Then the bridge keeps the session, since no yes came in time

    Scenario: Other words the speaker was saying when the wait ended keep the session going
      Given the assistant is silent
      And the bridge asked whether to end the session
      And the speaker began some words
      And the wait for the speaker's yes ended
      When the speaker says "No, one more thing."
      Then the bridge keeps the session, since the speaker declined

    Scenario: A noise while the wait goes on keeps the bridge waiting for the yes
      Given the assistant is silent
      And the bridge asked whether to end the session
      And the speaker began some words
      When the speaker only makes a noise
      Then the bridge does not keep the session yet

    Scenario: A yes once the wait ended is only words
      Given the assistant is silent
      And the bridge asked whether to end the session
      And the wait for the speaker's yes ended
      When the speaker says yes with "Yes."
      Then the bridge does not leave yet

    Scenario: The end of a wait already answered changes nothing
      Given the assistant is silent
      And the bridge asked whether to end the session
      And the speaker said "No, one more thing."
      When the wait for the speaker's yes ends
      Then nothing happens

    Scenario: The bridge listens for a yes too short to pass for words once the question is said
      Given the assistant is silent
      And the assistant said goodbye with "See you tomorrow."
      And the assistant's voice for "See you tomorrow." was ready
      When the assistant's voice for "Shall I end the session?" is ready
      Then the bridge listens for a short yes

    Scenario: The bridge does not listen for a short yes before the question is said
      Given the assistant is silent
      And the assistant said goodbye with "See you tomorrow."
      When the assistant's voice for "See you tomorrow." is ready
      Then the bridge does not listen for a short yes

    Scenario: The bridge still listens for a short yes once the wait ended while the speaker speaks
      Given the assistant is silent
      And the bridge asked whether to end the session
      And the speaker began some words
      When the wait for the speaker's yes ends
      Then the bridge listens for a short yes

    Scenario: The bridge no longer listens for a short yes once the wait ended
      Given the assistant is silent
      And the bridge asked whether to end the session
      When the wait for the speaker's yes ends
      Then the bridge does not listen for a short yes

    Scenario: The bridge no longer listens for a short yes once the speaker said yes
      Given the assistant is silent
      And the bridge asked whether to end the session
      When the speaker says yes with "Yes."
      Then the bridge does not listen for a short yes

    Scenario: A reply of the assistant while the bridge waits for the yes keeps the session going
      Given the assistant is silent
      And the bridge asked whether to end the session
      When the assistant replies "One more thing."
      Then the bridge keeps the session, since the assistant spoke again

    Scenario: A yes once the assistant spoke again is only words
      Given the assistant is silent
      And the bridge asked whether to end the session
      And the assistant replied "One more thing."
      When the speaker says yes with "Yes."
      Then the bridge does not leave yet

    Scenario: The hold music comes back when the wait for a yes ends while agents work
      Given the assistant is silent
      And the bridge asked whether to end the session
      And an agent started and 1 is at work
      When the wait for the speaker's yes ends
      Then the bridge waits for the hold music from now on

    Scenario: A cut while the bridge waits for the yes keeps the session going
      Given the assistant is silent
      And the bridge asked whether to end the session
      When a program cuts the bridge off
      Then the session goes on

    Scenario: Words said over the goodbye keep the session going
      Given the assistant is silent
      And the assistant is saying goodbye with "See you tomorrow."
      And the speaker cut the assistant off
      And the speaker said "Wait, one more thing."
      When the speaker stays silent
      Then the assistant hears "Wait, one more thing." as an interruption
      And the session goes on

    Scenario: Words said over the question keep the session going
      Given the assistant is silent
      And the assistant said goodbye with "See you tomorrow."
      And the assistant's voice for "See you tomorrow." was ready
      And the first piece of the assistant's voice for "Shall I end the session?" was ready
      And the speaker cut the assistant off
      And the speaker said "Wait, one more thing."
      When the speaker stays silent
      Then the session goes on

    Scenario: Words said before the goodbye is voiced keep the session going
      Given the assistant is silent
      And the assistant said goodbye with "See you tomorrow."
      And the speaker said "Wait, one more thing."
      And the speaker stayed silent
      When the assistant's voice for "See you tomorrow." is ready
      Then the session goes on

    Scenario: A noise over the goodbye still asks whether to end the session
      Given the assistant is silent
      And the assistant said goodbye with "See you tomorrow."
      And the speaker cut the assistant off
      And the speaker only made a noise
      When the assistant's voice for "See you tomorrow." is ready
      Then the assistant starts saying "Shall I end the session?"

  Rule: An end asked while work is running waits for a confirmation
    Ending the session stops everything. While agents are at work, the bridge asks aloud whether to stop
    them instead of saying the goodbye, and tells the assistant that the session goes on; asked again,
    the end is taken. The person's own command to end the session waits for the assistant's turn too.

    Scenario: A goodbye with an agent at work is not said but held for a confirmation
      Given the assistant is silent
      And an agent started and 1 is at work
      When the assistant says goodbye with "See you tomorrow."
      Then the bridge holds the end of the session and tells the assistant so

    Scenario: A goodbye confirmed ends the session
      Given the assistant is silent
      And an agent started and 1 is at work
      And the assistant said goodbye with "See you tomorrow."
      When the assistant says goodbye with "Goodbye then."
      Then the assistant starts saying "Goodbye then."

    Scenario: Work that ends in between takes the question back
      Given the assistant is silent
      And an agent started and 1 is at work
      And the assistant said goodbye with "See you tomorrow."
      And an agent finished and 0 are left at work
      And an agent started and 1 is at work
      When the assistant says goodbye with "Goodbye then."
      Then the bridge holds the end of the session and tells the assistant so

    Scenario: A turn that ends leaves the question about the agents standing
      Given the assistant is silent
      And an agent started and 1 is at work
      And the assistant said goodbye with "See you tomorrow."
      And the assistant is done
      When the assistant says goodbye with "Goodbye then."
      Then the assistant starts saying "Goodbye then."

    Scenario: The person's command ends a session without work at once
      Given the assistant is silent
      When the person asks to end the session
      Then the bridge leaves as soon as asked

    Scenario: The person's command during a turn is held for a confirmation
      Given the assistant started working on its own
      When the person asks to end the session
      Then the bridge holds the end of the session and tells the assistant so

    Scenario: The person's command given twice ends the session
      Given the assistant started working on its own
      And the person asked to end the session
      When the person asks to end the session
      Then the bridge leaves as soon as asked

    Scenario: A turn that ends takes back the question about it
      Given the assistant started working on its own
      And the person asked to end the session
      And the assistant is done
      And the assistant starts working on its own
      When the person asks to end the session
      Then the bridge holds the end of the session and tells the assistant so

    Scenario: The end of an agent keeps the question about the turn that goes on
      Given the assistant started working on its own
      And an agent started and 1 is at work
      And the person asked to end the session
      And an agent finished and 0 are left at work
      When the person asks to end the session
      Then the bridge leaves as soon as asked

    Scenario: An agent finishing while another works keeps the question about it
      Given the assistant is silent
      And an agent started and 2 are at work
      And the assistant said goodbye with "See you tomorrow."
      And an agent finished and 1 is left at work
      When the assistant says goodbye with "Goodbye then."
      Then the assistant starts saying "Goodbye then."

    Scenario: The person's command while the voice loads asks nothing
      Given the voice is loading
      And an agent started and 1 is at work
      When the person asks to end the session
      Then the bridge leaves as soon as asked

  Rule: Once the conversation ended, nothing is taken until the next one starts
    After a goodbye the speaker confirmed, the bridge stays up and waits for a new call, which launches a new assistant.
    Until then there is nobody to hear the speaker, and nothing of the conversation that ended is left:
    neither words, replies nor agents at work.

    Scenario: Words said after the conversation ended are dropped
      Given the assistant is silent
      And the conversation ended
      When the speaker says "Are you still there?"
      Then the bridge drops what was said

    Scenario: Words said before the conversation ended never reach the next assistant
      Given the assistant is silent
      And the speaker said "Wait, one more thing."
      And the conversation ended
      When the speaker stays silent
      Then nothing happens

    Scenario: Words said once the next conversation starts reach its assistant
      Given the assistant is silent
      And the conversation ended
      And the next conversation started
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the assistant hears "Where are we?"

    Scenario: The next conversation starts without saying that the voice is ready
      Given the assistant is silent
      And the conversation ended
      When the voice becomes ready
      Then nothing happens

    Scenario: The hold music stops when the conversation ends
      Given the hold music plays
      When the conversation ends
      Then the hold music stops

    Scenario: The startup music stops when the conversation ends
      Given the voice is loading
      When the conversation ends
      Then the startup music stops

    Scenario: A reply being voiced when the conversation ends is abandoned
      Given the assistant is silent
      And the assistant replied "It is pushed."
      When the conversation ends
      Then the synthesis under way is abandoned

    Scenario: A clip set aside when the conversation ends stops
      Given the assistant is playing the recording "song.ogg" for 10 s
      And the speaker started talking
      When the conversation ends
      Then the clip stops

    Scenario: A voice of the conversation that ended is not heard in the next one
      Given the assistant is silent
      And the assistant replied "It is pushed."
      And the conversation ended
      And the next conversation started
      And the assistant replied "Good morning."
      When the voice of an older sentence arrives
      Then nothing happens

  Rule: Once the conversation ended, the speaker may resume it by voice
    After a goodbye, one order is still taken: the speaker's words asking to resume the
    conversation, which ring the line as a new call does, once per goodbye. While an assistant is on
    the line, the same words are no order: they reach it as any words, or are dropped while the voice
    loads.

    Scenario: An order to resume after the conversation ended is run
      Given the assistant is silent
      And the conversation ended
      When the speaker asks to resume with "Let's resume the conversation."
      Then the bridge runs the order "Let's resume the conversation."

    Scenario: An order to resume is taken once per goodbye
      Given the assistant is silent
      And the conversation ended
      And the speaker asked to resume with "Let's resume."
      When the speaker asks to resume with "Let's resume."
      Then the bridge drops what was said

    Scenario: An order to resume is taken again after the next goodbye
      Given the assistant is silent
      And the conversation ended
      And the speaker asked to resume with "Let's resume."
      And the next conversation started
      And the conversation ended
      When the speaker asks to resume with "Let's resume."
      Then the bridge runs the order "Let's resume."

    Scenario: An order to resume while the voice loads is dropped
      Given the voice is loading
      When the speaker asks to resume with "Let's resume."
      Then the bridge drops what was said

    Scenario: An order to resume while the assistant is on the line reaches it as words
      Given the assistant is silent
      And the speaker asked to resume with "Let's resume the conversation."
      When the speaker stays silent
      Then the assistant hears "Let's resume the conversation."

    Scenario: An order to resume reaches the next assistant as words
      Given the assistant is silent
      And the conversation ended
      And the next conversation started
      And the speaker asked to resume with "Let's resume the conversation."
      When the speaker stays silent
      Then the assistant hears "Let's resume the conversation."

  Rule: The assistant's voice plays as it arrives
    The speech server streams the voice of a sentence in pieces. The first piece plays at once,
    and the next sentence is synthesized once the whole voice of this one has arrived, so only one
    sentence is synthesized at a time. A synthesis whose voice is no longer wanted is abandoned,
    so the server stops voicing it.

    Scenario: The first piece of a voice plays before the rest arrives
      Given the assistant is silent
      And the assistant replied "I found three of them."
      When the first piece of the assistant's voice for "I found three of them." is ready
      Then the assistant's voice plays

    Scenario: The next sentence waits for the whole voice of the one before
      Given the assistant is silent
      And the assistant replied "Let me look at your notes." then "I found three of them."
      When the first piece of the assistant's voice for "Let me look at your notes." is ready
      Then the assistant says nothing yet

    Scenario: The next sentence is synthesized once the voice of the one before has arrived
      Given the assistant is silent
      And the assistant replied "Let me look at your notes." then "I found three of them."
      And the first piece of the assistant's voice for "Let me look at your notes." was ready
      When the rest of the assistant's voice for "Let me look at your notes." arrives
      Then the assistant starts saying "I found three of them."

    Scenario: Speaking over a voice still arriving abandons its synthesis
      Given the assistant is silent
      And the assistant replied "I found three of them."
      And the first piece of the assistant's voice for "I found three of them." was ready
      When the speaker starts talking
      Then the synthesis under way is abandoned

    Scenario: Speaking over a voice still arriving stops it
      Given the assistant is silent
      And the assistant replied "I found three of them."
      And the first piece of the assistant's voice for "I found three of them." was ready
      When the speaker starts talking
      Then the assistant's voice stops

    Scenario: A noise resumes a sentence whose voice was still arriving
      Given the assistant is silent
      And the assistant replied "I found three of them."
      And the first piece of the assistant's voice for "I found three of them." was ready
      And the speaker cut the assistant off
      When the speaker only makes a noise
      Then the assistant starts saying "I found three of them."

    Scenario: Speaking while the assistant is silent abandons no synthesis
      Given the assistant is silent
      When the speaker starts talking
      Then no synthesis is abandoned

    Scenario: A voice that breaks off moves on to the next sentence
      Given the assistant is silent
      And the assistant replied "Let me look at your notes." then "I found three of them."
      And the first piece of the assistant's voice for "Let me look at your notes." was ready
      When the assistant's voice for "Let me look at your notes." fails
      Then the assistant starts saying "I found three of them."

  Rule: A sentence of the assistant's voice plays from the end of what plays before it
    The voice of a sentence starts to play once the voice, the clips and the interjections before
    it end, or at once when nothing plays.

    Scenario: A sentence plays from when its voice is ready
      Given the assistant is silent
      And the assistant replied "I found three of them."
      When the assistant's voice for "I found three of them." is ready
      Then the assistant's voice for "I found three of them." plays until 6.0 s

    Scenario: A sentence plays from the end of the voice before it
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the first piece of the assistant's voice for "I found three of them." is ready
      Then the assistant's voice for "I found three of them." plays until 6.0 s

  Rule: The speaker's words reach the assistant whatever the bridge said before
    The echo of the bridge's voice is cancelled on the sound heard, never on the words transcribed:
    words of the speaker identical to a sentence the bridge has just said are theirs, such as an
    order repeated or confirmed, and reach the assistant like any other.

    Scenario: Words identical to the sentence the assistant just said reach the assistant
      Given the assistant is silent
      And the assistant said "Put the player on pause."
      And the speaker said "Put the player on pause."
      When the speaker stays silent
      Then the assistant hears "Put the player on pause."

  Rule: The bridge warns once when the assistant's voice cannot be made
    A speech server that restarts during a session fails every sentence until it is back, and
    the speaker would only hear silence. The first failure warns them with a sentence recorded
    in advance; the next failures do not repeat it, until a voice plays again.

    Scenario: A reply that cannot be voiced warns that the voice is lost
      Given the assistant is silent
      And the assistant replied "Let me look at your notes." then "I found three of them."
      When the assistant's voice for "Let me look at your notes." fails
      Then the bridge warns that the voice is lost

    Scenario: The warning comes before the next sentence
      Given the assistant is silent
      And the assistant replied "Let me look at your notes." then "I found three of them."
      When the assistant's voice for "Let me look at your notes." fails
      Then the warning comes before the assistant starts saying "I found three of them."

    Scenario: The next failure does not warn again
      Given the assistant is silent
      And the assistant replied "Let me look at your notes." then "I found three of them."
      And the assistant's voice for "Let me look at your notes." failed
      When the assistant's voice for "I found three of them." fails
      Then the bridge does not warn that the voice is lost

    Scenario: The next failure still moves on to the next sentence
      Given the assistant is silent
      And the assistant replied "Let me look at your notes." then "I found three of them."
      And the assistant replied "Shall I open them?"
      And the assistant's voice for "Let me look at your notes." failed
      When the assistant's voice for "I found three of them." fails
      Then the assistant starts saying "Shall I open them?"

    Scenario: A voice that plays again warns again at the next failure
      Given the assistant is silent
      And the assistant replied "Let me look at your notes." then "I found three of them."
      And the assistant's voice for "Let me look at your notes." failed
      And the first piece of the assistant's voice for "I found three of them." was ready
      When the assistant's voice for "I found three of them." fails
      Then the bridge warns that the voice is lost

    Scenario: A failure for an older sentence does not warn
      Given the assistant is silent
      And the assistant replied "Let me look at your notes." then "I found three of them."
      And the assistant's voice for "Let me look at your notes." was ready
      When the voice of an older sentence fails
      Then nothing happens

  Rule: Reloaded settings apply from the next wait
    The bridge reloads its settings when asked to, while the conversation goes on. A wait already
    under way keeps the length it started with; the waits that follow take the new settings.

    Scenario: Reloading the settings does nothing at once
      Given the assistant is silent
      When the settings are reloaded with a settle of 2.0 s, music after 3.0 s, an answer awaited for 20.0 s and words answered alone up to 5
      Then nothing happens

    Scenario: A wait under way keeps the length it started with
      Given the assistant is silent
      And the speaker said "Where are we?"
      When the settings are reloaded with a settle of 2.0 s, music after 3.0 s, an answer awaited for 20.0 s and words answered alone up to 5
      Then nothing happens

    Scenario: The speaker's next words wait for the reloaded settle
      Given the assistant is silent
      And the settings were reloaded with a settle of 2.0 s, music after 3.0 s, an answer awaited for 20.0 s and words answered alone up to 5
      When the speaker says "Where are we?"
      Then the bridge waits for 2.0 s of silence

    Scenario: The hold music waits for the reloaded delay
      Given the assistant is silent
      And the settings were reloaded with a settle of 2.0 s, music after 3.0 s, an answer awaited for 20.0 s and words answered alone up to 5
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge waits for the hold music for 3.0 s

    Scenario: An assistant never heard from is waited for as long as the reloaded settings say
      Given the assistant has not answered since the bridge started
      And the settings were reloaded with a settle of 2.0 s, music after 3.0 s, an answer awaited for 20.0 s and words answered alone up to 5
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge waits 20.0 s for the assistant to answer

    Scenario: Words of a route the acknowledgement answers are held to the reloaded limit
      Given the assistant is silent
      And the settings were reloaded with a settle of 0.0 s, music after 0.0 s, an answer awaited for 0.0 s and words answered alone up to 2
      And the speaker said "Can you hear me?", of a route its acknowledgement answers
      And the speaker stayed silent
      When the acknowledgement is ready
      Then the bridge cancels nothing

  Rule: A rebuilt voice is taken between turns
    A reload that changes the voice voices the clips again in the background, and one that changes
    the hold music or the clips builds them again. The new set is taken at once when nothing is
    said, heard or held, and otherwise waits for the conversation to go quiet, so that a reply or
    the hold music never changes halfway through.

    Scenario: A rebuilt voice is taken at once when the conversation is quiet
      Given the assistant is silent
      When the bridge has rebuilt its voice
      Then the bridge takes the rebuilt voice

    Scenario: A rebuilt voice waits for the reply under way
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the bridge has rebuilt its voice
      Then the bridge does not take the rebuilt voice yet

    Scenario: A rebuilt voice is taken once the reply is voiced
      Given the assistant is silent
      And the assistant replied "I found three of them."
      And the bridge rebuilt its voice
      When the assistant's voice for "I found three of them." is ready
      Then the bridge takes the rebuilt voice

    Scenario: A rebuilt voice waits while the speaker talks
      Given the speaker is talking
      When the bridge has rebuilt its voice
      Then the bridge does not take the rebuilt voice yet

    Scenario: A rebuilt voice waits for the speaker's words to be forwarded
      Given the assistant is silent
      And the speaker said "Where are we?"
      When the bridge has rebuilt its voice
      Then the bridge does not take the rebuilt voice yet

    Scenario: A rebuilt voice is taken once the speaker's words are forwarded
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the bridge rebuilt its voice
      When the speaker stays silent
      Then the bridge takes the rebuilt voice

    Scenario: A rebuilt voice waits for the hold music to stop
      Given the hold music plays
      When the bridge has rebuilt its voice
      Then the bridge does not take the rebuilt voice yet

    Scenario: A rebuilt voice is taken once the hold music stops
      Given the hold music plays
      And the bridge rebuilt its voice
      When the assistant is done
      Then the bridge takes the rebuilt voice

    Scenario: A rebuilt voice waits for the goodbye
      Given the assistant is silent
      And the assistant said goodbye with "Goodbye."
      When the bridge has rebuilt its voice
      Then the bridge does not take the rebuilt voice yet

    Scenario: A rebuilt voice is taken only once
      Given the assistant is silent
      And the bridge rebuilt its voice
      When the speaker makes a sound too short to be heard
      Then the bridge does not take the rebuilt voice again

  Rule: A switch of the transport is handed over at the end of the sentence being spoken
    A reload that changes the transport starts the switch at once. The bridge waits only for the end of
    the sentence being spoken, never for the speaker's silence nor for the hold music, which goes on
    and resumes on the new transport. A sentence whose voice has not started yet is said on the new
    transport. Until the new transport is active, the old one is still heard: what the speaker says is
    kept, unacknowledged, and reaches the assistant once the new transport speaks, but for an order to
    one of the user's tools, which runs as soon as the transport that heard it, the old one or the new
    one, has heard it; an order that fails meanwhile is kept, neither forwarded nor said, and reaches
    the assistant with what failed once the new transport speaks. What the assistant says, the
    announcements and the notifications wait and follow it. The bridge first says, on the
    new transport, that the transport changed. When the new transport fails, the bridge keeps the old
    one and says so on it; when the old one cannot be reopened either, the bridge recovers and holds
    everything until a transport speaks again, then says that the switch failed.

    Scenario: The transport is handed over at once when nothing is said
      Given the assistant is silent
      When the bridge switches its transport
      Then the bridge hands the transport over from 0 s

    Scenario: The transport is handed over at the end of the sentence being spoken
      Given the assistant is silent
      And the assistant is saying "Let me look at your notes."
      When the bridge switches its transport
      Then the bridge hands the transport over from 6 s

    Scenario: A sentence whose voice has not started is handed over with the transport
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the bridge switches its transport
      Then the bridge hands the transport over from 3 s

    Scenario: A sentence whose voice has not started is voiced again on the new transport
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the bridge switches its transport
      Then the synthesis under way is abandoned

    Scenario: A sentence whose voice has not started is said once the new transport is active
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the bridge switched its transport
      When the new transport is active
      Then the assistant starts saying "I found three of them."

    Scenario: The handover waits for a sentence still being voiced
      Given the assistant is silent
      And the assistant started saying "I found three of them."
      When the bridge switches its transport
      Then the bridge does not hand the transport over yet

    Scenario: The handover follows a sentence once its voice ends
      Given the assistant is silent
      And the assistant started saying "I found three of them."
      And the bridge switched its transport
      When the voice of that sentence ends
      Then the bridge hands the transport over from 3 s

    Scenario: The handover does not wait for the speaker to stop talking
      Given the speaker is talking
      When the bridge switches its transport
      Then the bridge hands the transport over from 0 s

    Scenario: The handover does not wait for the hold music
      Given the hold music plays
      When the bridge switches its transport
      Then the bridge hands the transport over

    Scenario: The hold music goes on through a switch
      Given the hold music plays
      And the bridge switched its transport
      When the new transport is active
      Then the hold music still plays

    Scenario: A switch asked during a switch does nothing more
      Given the assistant is silent
      And the bridge switched its transport
      When the bridge switches its transport
      Then nothing happens

    Scenario: The bridge says that the transport changed once the new one is active
      Given the assistant is silent
      And the bridge switched its transport
      When the new transport is active
      Then the bridge says that the transport changed

    Scenario: A transport active with no switch under way says nothing
      Given the assistant is silent
      When the new transport is active
      Then nothing happens

    Scenario: A reply received during the switch waits
      Given the assistant is silent
      And the bridge switched its transport
      When the assistant replies "Good."
      Then nothing happens

    Scenario: A reply received during the switch is said once the new transport is active
      Given the assistant is silent
      And the bridge switched its transport
      And the assistant replied "Good."
      When the new transport is active
      Then the assistant starts saying "Good."

    Scenario: The change of transport is said before the held reply
      Given the assistant is silent
      And the bridge switched its transport
      And the assistant replied "Good."
      When the new transport is active
      Then the bridge says that the transport changed before the assistant speaks

    Scenario: Words said during the switch do not reach the assistant yet
      Given the assistant is silent
      And the bridge switched its transport
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the assistant hears nothing yet

    Scenario: Words said during the switch are not acknowledged
      Given the assistant is silent
      And the bridge switched its transport
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge acknowledges nothing

    Scenario: Words said during the switch reach the assistant once the new transport is active
      Given the assistant is silent
      And the bridge switched its transport
      And the speaker said "Where are we?"
      And the speaker stayed silent
      When the new transport is active
      Then the assistant hears "Where are we?"

    Scenario: Words still being said when the new transport is active wait for the speaker's silence
      Given the assistant is silent
      And the bridge switched its transport
      And the speaker said "Where are we?"
      When the new transport is active
      Then the assistant hears nothing yet

    Scenario: Words said during the switch reach the assistant before the held reply is said
      Given the assistant is silent
      And the bridge switched its transport
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the assistant replied "Good."
      When the new transport is active
      Then the assistant hears the words before the reply is said

    Scenario: An order given during the switch runs once the turn settles
      Given the assistant is silent
      And the bridge switched its transport
      And the speaker gave the order "VLC pause."
      When the speaker stays silent
      Then the bridge runs the order "VLC pause."

    Scenario: An order that ran during the switch is not run again once the new transport is active
      Given the assistant is silent
      And the bridge switched its transport
      And the speaker gave the order "VLC pause."
      And the speaker stayed silent
      When the new transport is active
      Then the bridge runs no order

    Scenario: An order that fails during the switch is neither forwarded nor said
      Given the assistant is silent
      And the bridge switched its transport
      And the speaker gave the order "VLC pause."
      And the speaker stayed silent
      When the order "VLC pause." fails because "VLC is not running"
      Then nothing happens

    Scenario: An order that failed during the switch reaches the assistant once the new transport is active
      Given the assistant is silent
      And the bridge switched its transport
      And the speaker gave the order "VLC pause."
      And the speaker stayed silent
      And the order "VLC pause." failed because "VLC is not running"
      When the new transport is active
      Then the assistant hears "VLC pause." with the failure "VLC is not running"

    Scenario: An order that ran before the switch is told with one that failed during it
      Given the assistant is silent
      And the order "VLC pause." ran
      And the bridge switched its transport
      And the order "VLC next." failed because "VLC is not running"
      When the new transport is active
      Then the assistant is told that the order "VLC pause." ran, and when

    Scenario: An order that failed during the switch wakes the assistant once the new transport is active
      Given the assistant is silent
      And the bridge switched its transport
      And the order "VLC pause." failed because "VLC is not running"
      When the new transport is active
      Then the assistant counts as working

    Scenario: An order that ran, told with one that failed during the switch, is not told again
      Given the assistant is silent
      And the order "VLC pause." ran
      And the bridge switched its transport
      And the order "VLC next." failed because "VLC is not running"
      And the new transport is now active
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the assistant is told of no order

    Scenario: An order that failed during a switch is not told again after the next one
      Given the assistant is silent
      And the bridge switched its transport
      And the order "VLC pause." failed because "VLC is not running"
      And the new transport is now active
      And the bridge switched its transport
      And the order "VLC next." failed because "VLC is not running"
      When the new transport is active
      Then the assistant hears "VLC next." with the failure "VLC is not running"

    Scenario: An acknowledgement chosen before the switch is not played
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the bridge switched its transport
      When the acknowledgement is ready
      Then nothing happens

    Scenario: A notification is not said during the switch
      Given the assistant is silent
      And the bridge switched its transport
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." is ready
      Then the bridge says no notification

    Scenario: A notification that came during the switch is said once the new transport is active
      Given the assistant is silent
      And the bridge switched its transport
      And a program asked to say "Your tea is ready." as a timer
      And the voice of the notification "Your tea is ready." was ready
      And the notification "Your tea is ready." expired
      When the new transport is active
      Then the bridge says the notification "Your tea is ready."

    Scenario: A switch under way when the conversation ends is said in the next one
      Given the assistant is silent
      And the bridge switched its transport
      And the conversation ended
      When the new transport is active
      Then the bridge says that the transport changed

    Scenario: A failed switch is said on the old transport
      Given the assistant is silent
      And the bridge switched its transport
      When the new transport fails and the old one is kept
      Then the bridge says that the switch failed

    Scenario: A reply held by a failed switch is said on the old transport
      Given the assistant is silent
      And the bridge switched its transport
      And the assistant replied "Good."
      When the new transport fails and the old one is kept
      Then the assistant starts saying "Good."

    Scenario: The bridge recovers in silence when the old transport cannot be reopened
      Given the assistant is silent
      And the bridge switched its transport
      When the new transport fails and the old one is lost
      Then nothing happens

    Scenario: A reply waits while the bridge recovers
      Given the assistant is silent
      And the bridge switched its transport
      And the new transport failed and the old one was lost
      When the assistant replies "Good."
      Then nothing happens

    Scenario: The failed switch is said once a transport speaks again
      Given the assistant is silent
      And the bridge switched its transport
      And the new transport failed and the old one was lost
      When the old transport is back
      Then the bridge says that the switch failed

    Scenario: A transport lost with no switch under way changes nothing
      Given the assistant is silent
      When the new transport fails and the old one is lost
      Then nothing happens

    Scenario: A reply after a transport lost with no switch under way is said
      Given the assistant is silent
      And the new transport failed and the old one was lost
      When the assistant replies "Good."
      Then the assistant starts saying "Good."

    Scenario: The bridge recovering hands nothing over once the sentence being voiced ends
      Given the assistant is silent
      And the assistant started saying "I found three of them."
      And the bridge switched its transport
      And the new transport failed and the old one was lost
      When the voice of that sentence ends
      Then the bridge does not hand the transport over yet

  Rule: Nothing the speaker says is taken until the voice is ready
    The bridge starts the assistant at once, before the speech server can speak, so that the
    session does not wait for it to load. Until the voice is ready, no reply could be voiced: what the
    speaker says is dropped, neither forwarded to the assistant nor run as an order, and their
    voice cuts nothing.

    Scenario: Words said while the voice loads are dropped
      Given the voice is loading
      When the speaker says "Where are we?"
      Then the bridge drops what was said

    Scenario: Words said while the voice loads never reach the assistant
      Given the voice is loading
      When the speaker says "Where are we?"
      Then the assistant hears nothing yet

    Scenario: An order said while the voice loads is not run
      Given the voice is loading
      When the speaker gives the order "pause the music" without a name
      Then the bridge drops what was said

    Scenario: A noise while the voice loads is not dropped as words
      Given the voice is loading
      When the speaker only makes a noise
      Then nothing happens

    Scenario: The speaker's voice while the voice loads cuts nothing
      Given the voice is loading
      When the speaker starts talking
      Then nothing happens

    Scenario: Words said once the voice is ready reach the assistant
      Given the voice is loading
      And the voice became ready
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the assistant hears "Where are we?"

  Rule: While the voice loads, the bridge says so and plays its startup music
    The speech server takes about two minutes to load. A clip recorded at an earlier start says
    that the voice is starting, then a startup music, unlike the hold music, plays until the voice
    is ready; the hold music waits for it. Once ready, the bridge says so with the voice itself.

    Scenario: The bridge says that the voice is starting
      Given the bridge started before the voice
      When the voice is found loading
      Then the bridge says that the voice is starting

    Scenario: A notice already said while the bridge woke is not said again
      Given the bridge started before the voice
      When the voice is found loading, as already said
      Then only the startup music starts

    Scenario: The startup music plays after the notice
      Given the bridge started before the voice
      When the voice is found loading
      Then the startup music starts after the notice

    Scenario: A voice found loading again says nothing more
      Given the voice is loading
      When the voice is found loading
      Then nothing happens

    Scenario: The hold music waits for the voice
      Given the voice is loading
      And the assistant told the bridge it works
      When the wait goes on
      Then the hold music does not start

    Scenario: The startup music stops once the voice is ready
      Given the voice is loading
      When the voice becomes ready
      Then the startup music stops

    Scenario: The bridge says it is ready once the voice is
      Given the voice is loading
      When the voice becomes ready
      Then the assistant starts saying "Ready to start."

    Scenario: The bridge says that the voice could not start
      Given the voice is loading
      When the voice is found unable to start
      Then the startup music stops and the bridge says that the voice could not start

    Scenario: A voice unable to start before it was found loading is said too
      Given the bridge started before the voice
      When the voice is found unable to start
      Then the bridge only says that the voice could not start

    Scenario: Words said while the voice cannot start are dropped
      Given the voice could not start
      When the speaker says "Where are we?"
      Then the bridge drops what was said

    Scenario: A voice that starts at last after failing is not announced as ready
      Given the voice could not start
      When the voice becomes ready
      Then nothing happens

    Scenario: A voice already ready cannot fail to start
      Given the voice is loading
      And the voice became ready
      When the voice is found unable to start
      Then nothing happens

    Scenario: A voice ready at once says nothing of its readiness
      Given the bridge started before the voice
      When the voice becomes ready
      Then nothing happens

    Scenario: A voice ready again changes nothing
      Given the voice is loading
      And the voice became ready
      When the voice becomes ready
      Then nothing happens

  Rule: The bridge says that the agent could not start
    An agent that cannot be launched, or that keeps dying before its session is open, leaves the
    bridge in the channel with no one to talk to. A clip recorded at an earlier start says so, as
    for a voice that cannot start, and the bridge then waits for a new call, as after a goodbye.

    Scenario: The bridge says that the agent could not start
      Given the assistant is silent
      When the agent is found unable to start
      Then the bridge says that the agent could not start

    Scenario: An agent unable to start while the voice loads is said too
      Given the voice is loading
      When the agent is found unable to start
      Then the bridge says that the agent could not start
