Feature: Confirming an order that ran
  Once an order to the user's tools has run, the bridge says what it did, in a short sentence of the
  language pack for that type of order: a pause, a resume, a stop, a volume set. An order aimed at a channel
  names the channel it reached, « Musique en pause. », « Alarme arrêtée. »; an order of the same type that
  reached a tool, or no channel the pack names, says what it did without naming one. An order of no known
  type, such as a command called by its title, is confirmed by the pack's general sentence. Here the pack
  says « Paused. » for a pause, « Music paused. » for a pause of the programs, « Alarm stopped. » for a stop
  of the alarm, and « Done. » in general.

  Rule: The confirmation says what was done

    Scenario: A pause aimed at the music confirms that the music is paused
      When a pause of the programs has run
      Then the bridge says "Music paused."

    Scenario: A stop aimed at the alarm confirms that the alarm is stopped
      When a stop of the alarm has run
      Then the bridge says "Alarm stopped."

    Scenario: A pause of a tool confirms the pause without naming a channel
      When a pause has run
      Then the bridge says "Paused."

    Scenario: A pause aimed at a channel the pack does not name confirms the pause alone
      When a pause of the notification has run
      Then the bridge says "Paused."

    Scenario: An order of no known type is confirmed by the general sentence
      When an order of no known type has run
      Then the bridge says "Done."

    Scenario: An order of a type the pack does not confirm is confirmed by the general sentence
      When a next has run
      Then the bridge says "Done."

  Rule: Every confirmation is voiced in advance

    Scenario: Every sentence of the confirmations is among the sentences voiced at startup
      Then every confirmation is voiced at startup
