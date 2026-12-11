Feature: One instance of a tool
  A tool runs once, the instance the bridge drives.
  A launch looks for that instance first: a running tool is not started again, and opens the targets itself
  when a command of its accepted sheet opens them.

  Rule: A tool that does not run is launched

    Scenario: A launch of a tool that does not run starts it
      Given the tool does not run
      When it is launched with "https://radio.example/fip"
      Then the tool is started

  Rule: A running tool is not started again

    Scenario: A launch without targets leaves the running tool as it is
      Given the tool runs
      When it is launched without targets
      Then the tool is left as it is

    Scenario: A launch with targets asks the running tool to open them
      Given the tool runs
      When it is launched with "https://radio.example/fip"
      Then the tool is asked to open them
