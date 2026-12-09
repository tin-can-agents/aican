Feature: Mixing by priority
  Each channel of the mix has its priority: the voice first, the speaker's and the bridge's, then an alarm,
  then a notification, then a clip asked, then the sound of the programs, then the hold music. One rule moves
  every channel below the voice: it goes down while a channel of a higher priority sounds or the speaker talks,
  fades to nothing as that lasts, and comes back once they are quiet. A sound in turn, such as a clip asked,
  drops straight to nothing instead, so that it pauses at once. A sound in turn only follows the sound in turn
  before it, and never goes down under it. At nothing, a sound that can resume pauses and plays on from where
  it was, once its turn has come; a live sound goes on unheard. The mix tells whether what plays in turn is
  paused. A clip set aside for the speaker lets the voice play at once, stays where it was under it, holds
  back what waits for its end, and plays on once brought back. Stopping a sound in turn stops the sounds in
  turn below it, but never a clip set aside. Each channel plays at its own gain, and declares what it does while listening is paused: it passes,
  it waits where it was, or it goes on unheard. A live channel the mix silences, at nothing or waiting
  during a pause, is hushed, so that the programs playing on it can be paused where they are and resumed.
  Here every channel below the voice drops to 0.3 in 0.2 s, then fades to nothing in 10 s, and comes back
  after 2 s of quiet, rising by its whole level in 1 s.

  Rule: A channel goes down under every channel of a higher priority

    Scenario: The hold music goes down under an alarm
      Given the hold music plays
      And an alarm rings
      When 0.2 s pass
      Then the hold music plays at 0.3

    Scenario: The sound of the programs goes down under a notification
      Given the programs sound
      And a notification beeps
      When 0.2 s pass
      Then the programs play at 0.3

    Scenario: A notification goes down under an alarm
      Given a notification beeps
      And an alarm rings
      When 0.2 s pass
      Then the notification plays at 0.3

    Scenario: An alarm goes down under the bridge's voice
      Given an alarm rings
      And the bridge talks
      When 0.2 s pass
      Then the alarm plays at 0.3

    Scenario: An alarm goes down under the speaker's voice
      Given an alarm rings
      When the speaker talks for 0.2 s
      Then the alarm plays at 0.3

    Scenario: A notification goes down under the bridge's voice
      Given a notification beeps
      And the bridge talks
      When 0.2 s pass
      Then the notification plays at 0.3

    Scenario: The hold music goes down under the sound of the programs
      Given the hold music plays
      And the programs sound
      When 0.2 s pass
      Then the hold music plays at 0.3

    Scenario: The sound of the programs goes down under a clip
      Given the programs sound
      And a clip plays
      When 0.2 s pass
      Then the programs play at 0.3

    Scenario: The hold music goes down under a clip
      Given the hold music plays
      And a clip plays
      When 0.2 s pass
      Then the hold music plays at 0.3

    Scenario: The hold music goes down under the bridge's voice
      Given the hold music plays
      And the bridge talks
      When 0.2 s pass
      Then the hold music plays at 0.3

    Scenario: The hold music goes down under the speaker's voice
      Given the hold music plays
      When the speaker talks for 0.2 s
      Then the hold music plays at 0.3

  Rule: A sound in turn drops straight to nothing

    Scenario: A clip drops to nothing under an alarm
      Given a clip plays
      And an alarm rings
      When 0.2 s pass
      Then the clip plays at 0

    Scenario: A clip drops to nothing under a notification
      Given a clip plays
      And a notification beeps
      When 0.2 s pass
      Then the clip plays at 0

    Scenario: A clip drops to nothing under the speaker's voice
      Given a clip plays
      When the speaker talks for 0.2 s
      Then the clip plays at 0

    Scenario: A clip is halfway down a tenth of a second after the speaker starts
      Given a clip plays
      When the speaker talks for 0.1 s
      Then the clip plays at 0.5

  Rule: A sound in turn never goes down under the sound it waits for

    Scenario: A clip asked while the bridge talks stays at its full level
      Given the bridge says 1 s
      And a clip follows it
      When 0.5 s pass
      Then the clip plays at 1

    Scenario: A clip asked while the bridge talks plays once the bridge is done
      Given the bridge says 1 s
      And a clip follows it
      When 2 s pass
      Then the clip has played 1 s

    Scenario: The bridge's sentence goes on under the speaker while a clip waits for it
      Given the bridge says 1 s
      And a clip follows it
      When the speaker talks for 0.5 s
      Then the bridge has said 0.5 s

    Scenario: A clip asked after the bridge's sentence pauses under the speaker and plays on from where it was
      Given the bridge says 1 s
      And a clip follows it
      And 1.5 s passed
      And the speaker talked for 1 s
      When nobody speaks for 2.5 s
      Then the clip has played 1.2 s

    Scenario: The bridge's sentence asked during a clip plays once the clip is done
      Given a clip of 1 s plays
      And the bridge's next sentence follows it
      When 2.5 s pass
      Then the bridge has said 1 s

  Rule: A channel never goes down under a channel of a lower priority

    Scenario: An alarm stays at its full level over a clip
      Given an alarm rings
      And a clip plays
      When 0.2 s pass
      Then the alarm plays at 1

    Scenario: A notification stays at its full level over the sound of the programs
      Given a notification beeps
      And the programs sound
      When 0.2 s pass
      Then the notification plays at 1

    Scenario: The sound of the programs stays at its full level over the hold music
      Given the programs sound
      And the hold music plays
      When 0.2 s pass
      Then the programs play at 1

    Scenario: A clip stays at its full level over the sound of the programs
      Given a clip plays
      And the programs sound
      When 0.2 s pass
      Then the clip plays at 1

  Rule: A channel comes back once every higher channel and the speaker are quiet

    Scenario: The hold music comes back once the programs have stopped
      Given the hold music plays
      And the programs sounded for 0.2 s
      When 2.5 s pass
      Then the hold music plays at 0.8

    Scenario: A channel paused at nothing still holds down the channels below it
      Given the hold music plays
      And a clip plays
      And the speaker talked for 12 s
      When nobody speaks for 2.5 s
      Then the hold music plays at 0

  Rule: A sound that can resume pauses at nothing and plays on from where it was

    Scenario: A clip paused under the speaker's voice stops moving
      Given a clip plays
      And the speaker talked for 1 s
      When the speaker talks for 3 s
      Then the clip has played 0.2 s

    Scenario: A clip paused under an alarm plays on from where it stopped once the alarm is done
      Given a clip plays
      And an alarm rings for 1 s
      When 3.5 s pass
      Then the clip has played 0.7 s

    Scenario: A clip paused plays on from where it stopped once the speaker is quiet
      Given a clip plays
      And the speaker talked for 1 s
      When nobody speaks for 2.5 s
      Then the clip has played 0.7 s

    Scenario: The hold music faded to nothing under the programs stops moving
      Given the hold music plays
      And the programs sound
      When 12 s pass
      Then the hold music has played 10.2 s

    Scenario: The bridge's voice waits for a clip in its turn while it is paused
      Given a clip of 11 s plays
      And the bridge's next sentence follows it
      And the speaker talked for 12 s
      When nobody speaks for 2 s
      Then the bridge has said nothing yet

  Rule: The mix tells whether what plays in turn is paused

    Scenario: What plays in turn is not paused while a clip plays
      Given a clip plays
      When 0.2 s pass
      Then what plays in turn is not paused

    Scenario: What plays in turn is paused while a clip is paused under the speaker
      Given a clip plays
      When the speaker talks for 1 s
      Then what plays in turn is paused

    Scenario: What plays in turn is no longer paused once the clip rises again
      Given a clip plays
      And the speaker talked for 1 s
      When nobody speaks for 2.5 s
      Then what plays in turn is not paused

    Scenario: Nothing is paused once the clip paused is stopped
      Given a clip plays
      And the speaker talked for 1 s
      When the voice and the clip are stopped
      Then what plays in turn is not paused

    Scenario: What plays in turn is not paused while a clip waits for the bridge under the speaker
      Given the bridge says 1 s
      And a clip follows it
      When the speaker talks for 0.5 s
      Then what plays in turn is not paused

    Scenario: The hold music paused at nothing does not pause what plays in turn
      Given the hold music plays
      And the programs sound
      When 12 s pass
      Then what plays in turn is not paused

  Rule: A live sound goes on unheard at nothing

    Scenario: The sound of the programs faded to nothing under a clip keeps moving
      Given the programs sound
      And a clip plays
      When 12 s pass
      Then the programs have played 12 s

  Rule: Each channel plays at its own gain

    Scenario: The hold music is heard at its gain
      Given the hold music has a gain of 0.5
      And the hold music plays
      Then the hold music is heard at 0.5

    Scenario: The gain of a channel adds to its level
      Given the hold music has a gain of 0.5
      And the hold music plays
      When the speaker talks for 0.2 s
      Then the hold music is heard at 0.15

  Rule: The voice is made louder or softer by steps, never past its bounds
    The speaker may ask the bridge to speak louder or softer. Each order moves the voice's channel by one
    step, in decibels above or below the gain of its settings, and never past its ceiling or its floor:
    at a bound, the order is refused and the voice stays where it is. The other channels keep their level.
    What was asked lives in the mix only: a mix that starts plays the voice at the gain of its settings, and
    a reload of the settings keeps what was asked, held within the new bounds. Here the voice may go 6 dB
    louder and 12 dB softer, by steps of 3 dB.

    Scenario: Speaking louder raises the voice by one step
      Given the voice may go 6 dB louder and 12 dB softer by steps of 3 dB
      And the bridge talks
      When the voice is made louder
      Then the bridge's voice is heard at 1.41

    Scenario: Speaking softer lowers the voice by one step
      Given the voice may go 6 dB louder and 12 dB softer by steps of 3 dB
      And the bridge talks
      When the voice is made softer
      Then the bridge's voice is heard at 0.71

    Scenario: The voice is not made louder past its ceiling
      Given the voice may go 6 dB louder and 12 dB softer by steps of 3 dB
      And the voice was made louder 2 times
      When the voice is made louder
      Then the order is refused at the ceiling

    Scenario: A voice refused at its ceiling stays at its loudest
      Given the voice may go 6 dB louder and 12 dB softer by steps of 3 dB
      And the voice was made louder 2 times
      And the bridge talks
      When the voice is made louder
      Then the bridge's voice is heard at 2

    Scenario: The voice is not made softer past its floor
      Given the voice may go 6 dB louder and 12 dB softer by steps of 3 dB
      And the voice was made softer 4 times
      When the voice is made softer
      Then the order is refused at the floor

    Scenario: A step that would pass the ceiling stops at it
      Given the voice may go 6 dB louder and 12 dB softer by steps of 4 dB
      And the voice was made louder 1 times
      And the bridge talks
      When the voice is made louder
      Then the bridge's voice is heard at 2

    Scenario: The music keeps its level when the voice is made louder
      Given the voice may go 6 dB louder and 12 dB softer by steps of 3 dB
      And the programs sound
      When the voice is made louder
      Then the programs are heard at 1

    Scenario: A channel its settings do not let move refuses to be made louder
      When the programs are made louder
      Then the order is refused at the ceiling

    Scenario: A mix that starts plays the voice at the gain of its settings
      Given the voice may go 6 dB louder and 12 dB softer by steps of 3 dB
      And the voice was made louder 1 times
      When the mix starts again
      And the bridge talks
      Then the bridge's voice is heard at 1

    Scenario: A reload of the settings keeps the step asked, above the new gain
      Given the voice may go 6 dB louder and 12 dB softer by steps of 3 dB
      And the voice was made louder 1 times
      When the voice's gain is reloaded as 0.5
      And the bridge talks
      Then the bridge's voice is heard at 0.71

    Scenario: A reload of the settings holds the step asked within the new ceiling
      Given the voice may go 6 dB louder and 12 dB softer by steps of 3 dB
      And the voice was made louder 2 times
      When the voice's ceiling is reloaded as 3 dB
      And the bridge talks
      Then the bridge's voice is heard at 1.41

  Rule: Each channel does during a pause of listening what it declares

    Scenario: A channel that passes plays on through a pause
      Given the alarm passes during a pause
      And an alarm rings
      When listening is paused for 1 s
      Then the alarm has played 1 s

    Scenario: A channel that waits stays where it was during a pause
      Given the clip waits during a pause
      And a clip plays
      And 0.5 s passed
      When listening is paused for 1 s
      Then the clip has played 0.5 s

    Scenario: A channel that waited plays on from where it was once listening resumes
      Given the clip waits during a pause
      And a clip plays
      And 0.5 s passed
      And listening was paused for 1 s
      When listening resumes for 0.5 s
      Then the clip has played 1 s

    Scenario: A channel that goes on unheard moves on during a pause
      Given the programs go on unheard during a pause
      And the programs sound
      When listening is paused for 1 s
      Then the programs have played 1 s

    Scenario: A channel that goes on unheard is silent during a pause
      Given the programs go on unheard during a pause
      And the programs sound
      When listening is paused for 1 s
      Then the programs are heard at 0

    Scenario: A channel that waits holds down nothing during a pause
      Given the voice waits during a pause
      And the bridge talks
      And an alarm rings
      When listening is paused for 0.2 s
      Then the alarm plays at 1

    Scenario: What plays in turn is paused while it waits for listening to resume
      Given the voice waits during a pause
      And the bridge talks
      When listening is paused for 0.2 s
      Then what plays in turn is paused

    Scenario: What plays in turn is no longer paused once listening resumes
      Given the voice waits during a pause
      And the bridge talks
      And listening was paused for 0.2 s
      When listening resumes for 0.2 s
      Then what plays in turn is not paused

  Rule: A clip set aside lets the voice play first and plays on once brought back

    Scenario: The bridge's voice queued while a clip is set aside plays at once
      Given a clip plays
      And 0.5 s passed
      And the clip is set aside
      And the bridge says 1 s
      When 0.5 s pass
      Then the bridge has said 0.5 s

    Scenario: A clip set aside stays where it was
      Given a clip plays
      And 0.5 s passed
      And the clip is set aside
      And the bridge says 1 s
      When 1 s pass
      Then the clip has played 0.5 s

    Scenario: A clip set aside stays at nothing under the bridge's voice
      Given a clip plays
      And the clip is set aside
      And the bridge says 1 s
      When 0.5 s pass
      Then the clip plays at 0

    Scenario: A clip brought back plays on from where it was once the voice is quiet
      Given a clip plays
      And 0.5 s passed
      And the clip is set aside
      And the bridge says 1 s
      And 1 s passed
      And the clip is brought back
      When 2.5 s pass
      Then the clip has played 1 s

    Scenario: A sentence that waits for the end of a clip set aside keeps its place
      Given a clip of 1 s plays
      And the bridge's next sentence follows it
      And the clip is set aside
      When 2 s pass
      Then the bridge has said nothing yet

    Scenario: What plays in turn is paused while a clip is set aside
      Given a clip plays
      And the clip is set aside
      When 0.2 s pass
      Then what plays in turn is paused

  Rule: Stopping a sound in turn stops the sounds in turn below it, but never a clip set aside

    Scenario: Stopping a clip keeps the sentence that follows it
      Given a clip of 1 s plays
      And the bridge's next sentence follows it
      And the clip is stopped
      When 1 s pass
      Then the bridge has said 1 s

    Scenario: Stopping the bridge's voice keeps a clip set aside
      Given a clip plays
      And 0.5 s passed
      And the clip is set aside
      And the bridge says 1 s
      And the voice is stopped
      And the clip is brought back
      When 3 s pass
      Then the clip has played 3.5 s

  Rule: A live channel the mix silences is hushed until it is heard again

    Scenario: The programs at nothing are hushed
      Given the programs sound
      When the speaker talks for 11 s
      Then the programs are hushed

    Scenario: The programs only lowered are not hushed
      Given the programs sound
      When the speaker talks for 0.2 s
      Then the programs are not hushed

    Scenario: The programs coming back up are no longer hushed
      Given the programs sound
      And the speaker talked for 11 s
      When nobody speaks for 2.5 s
      Then the programs are not hushed

    Scenario: The programs that wait during a pause are hushed while listening is paused
      Given the programs wait during a pause
      And the programs sound
      When listening is paused for 0.2 s
      Then the programs are hushed

    Scenario: The programs that waited are no longer hushed once listening resumes
      Given the programs wait during a pause
      And the programs sound
      And listening was paused for 0.2 s
      When listening resumes for 0.2 s
      Then the programs are not hushed

    Scenario: The programs that go on unheard during a pause are not hushed
      Given the programs go on unheard during a pause
      And the programs sound
      When listening is paused for 0.2 s
      Then the programs are not hushed

    Scenario: A sound that can resume is never hushed, since it pauses in the mix
      Given the hold music plays
      When the speaker talks for 11 s
      Then the hold music is not hushed
