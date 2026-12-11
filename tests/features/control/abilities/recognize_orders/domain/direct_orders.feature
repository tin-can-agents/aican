Feature: Orders the bridge runs by itself
  The bridge runs an order by itself, with no turn of the assistant, only when its command is auto: one the
  standard of the tool runs by itself by default, unless the configuration sets it to false, or one the
  configuration sets to true. Every other order goes to the assistant as the speaker's words. Here the radio is a
  media player whose accepted commands are play, pause, play/pause, stop, next, previous, its volume, quit,
  raise, and a command that reads its position.

  Rule: The defaults of a media player run with nothing to configure

    Scenario Outline: A default of a media player runs by itself
      When the speaker says "<words>"
      Then the bridge runs <command> of the radio

      Examples:
        | words                 | command                                  |
        | pause the radio       | org.example.Media.Player.Pause      |
        | resume the radio      | org.example.Media.Player.Play       |
        | radio play pause      | org.example.Media.Player.PlayPause  |
        | stop the radio        | org.example.Media.Player.Stop       |
        | next on the radio     | org.example.Media.Player.Next       |
        | previous on the radio | org.example.Media.Player.Previous   |
        | set the radio to 30 % | org.example.Media.Player.Volume.Set |

  Rule: Any other command goes to the assistant unless the configuration sets it to auto

    Scenario: Quitting the radio goes to the assistant
      When the speaker says "quit the radio"
      Then the words go to the assistant

    Scenario: Quit said by its title goes to the assistant
      When the speaker says "radio quit"
      Then the words go to the assistant

    Scenario: A method said by its title goes to the assistant
      When the speaker says "radio raise"
      Then the words go to the assistant

    Scenario: Quitting the radio runs by itself once set to auto
      Given the configuration sets org.example.Media.Quit of the radio to auto
      When the speaker says "quit the radio"
      Then the bridge runs org.example.Media.Quit of the radio

    Scenario: A method said by its title runs by itself once set to auto
      Given the configuration sets org.example.Media.Raise of the radio to auto
      When the speaker says "radio raise"
      Then the bridge runs org.example.Media.Raise of the radio

  Rule: A default the configuration sets not to auto goes to the assistant

    Scenario: Stopping the radio goes to the assistant once set not to auto
      Given the configuration sets org.example.Media.Player.Stop of the radio not to auto
      When the speaker says "stop the radio"
      Then the words go to the assistant

    Scenario: A pause without a name goes to the assistant once set not to auto
      Given the configuration sets org.example.Media.Player.Pause of the radio not to auto
      When the speaker says "pause"
      Then the words go to the assistant

  Rule: A request to read information goes to the assistant

    Scenario: Reading the position goes to the assistant even set to auto
      Given the configuration sets org.example.Media.Player.GetPosition of the radio to auto
      When the speaker says "radio get position"
      Then the words go to the assistant

  Rule: An order said without a name is one that can be undone

    Scenario: A pause is undone by a play, so it needs no name
      When the speaker says "pause"
      Then the bridge runs the order on the tools that play

    Scenario: A pause the radio cannot undo needs its name
      Given the configuration sets org.example.Media.Player.Play of the radio not to auto
      When the speaker says "pause"
      Then the words go to the assistant

  Rule: An order is undone as its standard says, else as the configuration declares

    Scenario: A pause is undone by a play
      When the speaker says "pause the radio"
      Then org.example.Media.Player.Play undoes the order

    Scenario: A volume is undone by the one read before
      When the speaker says "set the radio to 30 %"
      Then the value of org.example.Media.Player.Volume.Get undoes the order

    Scenario: A stop cannot be undone
      When the speaker says "stop the radio"
      Then nothing undoes the order

    Scenario: A command of no standard is undone by the one the configuration declares
      Given the configuration sets org.example.Media.Raise of the radio to auto
      And the configuration declares that org.example.Media.Player.Pause undoes org.example.Media.Raise of the radio
      When the speaker says "radio raise"
      Then org.example.Media.Player.Pause undoes the order

    Scenario: A command of no standard still needs the name of its tool
      Given the configuration sets org.example.Media.Raise of the radio to auto
      And the configuration declares that org.example.Media.Player.Pause undoes org.example.Media.Raise of the radio
      When the speaker says "raise"
      Then the words go to the assistant

  Rule: A tool of no standard runs only what the configuration sets to auto

    Scenario Outline: A command of a program or of an MCP server goes to the assistant by default
      Given the radio is <kind>
      When the speaker says "radio wake up"
      Then the words go to the assistant

      Examples:
        | kind                       |
        | a program                  |
        | a tool of an MCP server    |

    Scenario Outline: A command of a program or of an MCP server runs by itself once set to auto
      Given the radio is <kind>
      And the configuration sets wake_up of the radio to auto
      When the speaker says "radio wake up"
      Then the bridge runs wake_up of the radio

      Examples:
        | kind                       |
        | a program                  |
        | a tool of an MCP server    |

    Scenario: A pause reaches no tool of no standard
      Given the radio is a tool of an MCP server
      And the configuration sets wake_up of the radio to auto
      When the speaker says "pause"
      Then the words go to the assistant

    Scenario: A pause reaches the command the configuration declares for it
      Given the radio is a tool of an MCP server
      And the configuration sets wake_up of the radio to auto
      And the configuration declares wake_up of the radio as org.example.Media.Player.Pause
      When the speaker says "pause the radio"
      Then the bridge runs wake_up of the radio
