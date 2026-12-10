Feature: Orders the bridge runs by itself
  The bridge runs an order by itself, with no turn of the assistant, only when its command is one the standard
  of the tool runs directly by default, or one the configuration declares direct; the configuration may also
  take a default away. Every other order goes to the assistant as the speaker's words. Here the radio is a
  media player whose accepted commands are play, pause, play/pause, stop, next, previous, its volume, quit,
  raise, and a command that reads its position.

  Rule: The defaults of a media player run with nothing to configure

    Scenario Outline: A default of a media player runs by itself
      When the speaker says "<words>"
      Then the bridge runs <command> of the radio

      Examples:
        | words                 | command                                  |
        | pause the radio       | org.mpris.MediaPlayer2.Player.Pause      |
        | resume the radio      | org.mpris.MediaPlayer2.Player.Play       |
        | radio play pause      | org.mpris.MediaPlayer2.Player.PlayPause  |
        | stop the radio        | org.mpris.MediaPlayer2.Player.Stop       |
        | next on the radio     | org.mpris.MediaPlayer2.Player.Next       |
        | previous on the radio | org.mpris.MediaPlayer2.Player.Previous   |
        | set the radio to 30 % | org.mpris.MediaPlayer2.Player.Volume.Set |

  Rule: Any other command goes to the assistant unless the configuration declares it direct

    Scenario: Quitting the radio goes to the assistant
      When the speaker says "quit the radio"
      Then the words go to the assistant

    Scenario: Quit said by its title goes to the assistant
      When the speaker says "radio quit"
      Then the words go to the assistant

    Scenario: A method said by its title goes to the assistant
      When the speaker says "radio raise"
      Then the words go to the assistant

    Scenario: Quitting the radio runs by itself once declared direct
      Given the configuration declares org.mpris.MediaPlayer2.Quit of the radio direct
      When the speaker says "quit the radio"
      Then the bridge runs org.mpris.MediaPlayer2.Quit of the radio

    Scenario: A method said by its title runs by itself once declared direct
      Given the configuration declares org.mpris.MediaPlayer2.Raise of the radio direct
      When the speaker says "radio raise"
      Then the bridge runs org.mpris.MediaPlayer2.Raise of the radio

  Rule: A default the configuration removes goes to the assistant

    Scenario: Stopping the radio goes to the assistant once removed
      Given the configuration removes org.mpris.MediaPlayer2.Player.Stop of the radio from direct
      When the speaker says "stop the radio"
      Then the words go to the assistant

    Scenario: A pause without a name goes to the assistant once removed
      Given the configuration removes org.mpris.MediaPlayer2.Player.Pause of the radio from direct
      When the speaker says "pause"
      Then the words go to the assistant

  Rule: A request to read information goes to the assistant

    Scenario: Reading the position goes to the assistant even declared direct
      Given the configuration declares org.mpris.MediaPlayer2.Player.GetPosition of the radio direct
      When the speaker says "radio get position"
      Then the words go to the assistant
