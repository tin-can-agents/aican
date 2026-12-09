Feature: Orders aimed at a channel
  An order may name the channel of a kind of sound instead of a tool, such as « pause la musique » or
  « arrête l'alarme »: it reaches the tools declared on that channel, whatever they are, and leaves the tools
  of the other channels alone. The name of a tool only narrows it, when two tools share a channel. Here the
  radio and the podcasts are declared on the programs' channel, and the clock on the alarm channel.

  Rule: An order aimed at a channel reaches the tools of that channel

    Scenario: A pause aimed at the music pauses every tool of the programs' channel that plays
      Given the radio, the podcasts and the clock play
      When the speaker pauses the music
      Then the radio and the podcasts are paused

    Scenario: A pause aimed at the music leaves a tool of the programs' channel that does not play
      Given the radio and the clock play
      When the speaker pauses the music
      Then only the radio is paused

    Scenario: A stop aimed at the alarm stops the tools of the alarm channel that play
      Given the radio, the podcasts and the clock play
      When the speaker stops the alarm
      Then only the clock is stopped

    Scenario: A resume aimed at the music resumes what the bridge paused on it
      Given the radio and the clock play
      And the speaker paused the music and the alarm
      When the speaker resumes the music
      Then only the radio is resumed

    Scenario: A skip aimed at the music reaches the tool of the programs' channel that started last
      Given the radio started, then the podcasts, then the clock
      When the speaker skips the music
      Then only the podcasts skip to the next

  Rule: An order aimed at a channel that reaches no tool says why

    Scenario: An order aimed at a channel where nothing plays reaches no tool
      Given the clock plays
      When the speaker pauses the music
      Then the order reaches no tool, because no tool is active

    Scenario: An order aimed at a channel no tool is declared on reaches no tool
      Given the radio plays
      When the speaker pauses the notifications
      Then the order reaches no tool, because no tool is declared on the notification channel

  Rule: Speaking louder or softer is an order aimed at the voice's channel
    The speaker may ask the bridge to speak louder or softer, « parle plus fort », without naming a channel:
    the order aims at the voice's channel, the bridge's own, whatever tool is declared, even when none is.

    Scenario: Speaking louder aims at the voice's channel
      When the bridge is asked to speak louder
      Then the order makes the voice's channel louder

    Scenario: Speaking softer aims at the voice's channel
      When the bridge is asked to speak softer
      Then the order makes the voice's channel softer

    Scenario: Speaking louder needs no tool declared
      Given no tool is declared
      When the bridge is asked to speak louder
      Then the order makes the voice's channel louder
