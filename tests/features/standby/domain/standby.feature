Feature: Sleep across a change of transport
  The bridge sleeps when nobody is there and no work runs, and wakes when a communication starts.
  A change of transport forgets who was there: the new transport announces again the people it sees,
  and whether it tells presence is now the new transport's.

  Rule: A change of transport forgets who was there and takes the new transport's presence

    Scenario: A change of transport during a conversation starts the grace delay
      Given the bridge talks with marc on a transport that tells presence
      When the transport changes for one that tells no presence
      Then the grace delay starts

    Scenario: A turn under way puts the grace delay off across a change of transport
      Given the bridge talks with marc on a transport that tells presence
      And a turn runs
      When the transport changes for one that tells no presence
      Then nothing is ordered

    Scenario: Someone the new transport announces again keeps the conversation going
      Given the bridge talks with marc on a transport that tells presence
      When the transport changes for one that tells presence
      And marc arrives
      Then no grace delay is awaited

    Scenario: A change of transport during the grace delay starts no other one
      Given the bridge talks with marc on a transport that tells presence
      And marc leaves
      When the transport changes for one that tells no presence
      Then nothing is ordered

    Scenario: A change of transport while asleep wakes nothing
      Given the bridge sleeps on a transport that tells presence
      When the transport changes for one that tells no presence
      Then nothing is ordered

    Scenario: A goodbye puts to sleep a bridge moved to a transport that tells no presence
      Given the bridge talks with marc on a transport that tells presence
      When the transport changes for one that tells no presence
      And the conversation ends
      Then the bridge sleeps

    Scenario: Someone who stays after a goodbye keeps awake a bridge moved to a transport that tells presence
      Given a session started on a transport that tells no presence
      When the transport changes for one that tells presence
      And marc arrives
      And the conversation ends
      Then nothing is ordered

    Scenario: A bridge moved to a transport where nobody is there sleeps once the grace delay has lasted
      Given a session started on a transport that tells no presence
      When the transport changes for one that tells presence
      And the grace delay lasts
      Then the bridge sleeps

  Rule: A confirmed end of the session puts the bridge to sleep at once

    Scenario: A confirmed end puts the bridge to sleep though the speaker is still there
      Given the bridge talks with marc on a transport that tells presence
      When the speaker confirms the end of the session
      Then the bridge sleeps

    Scenario: A confirmed end puts the bridge to sleep though a turn runs
      Given the bridge talks with marc on a transport that tells presence
      And a turn runs
      When the speaker confirms the end of the session
      Then the bridge sleeps

    Scenario: A confirmed end puts to sleep a bridge whose transport tells no presence
      Given a session started on a transport that tells no presence
      When the speaker confirms the end of the session
      Then the bridge sleeps

    Scenario: The agent that quits after a confirmed end orders nothing more
      Given the bridge talks with marc on a transport that tells presence
      When the speaker confirms the end of the session
      And the agent quits
      Then nothing is ordered

    Scenario: A speaker who calls again after a confirmed end wakes the bridge
      Given the bridge talks with marc on a transport that tells presence
      When the speaker confirms the end of the session
      And marc leaves
      And marc arrives
      Then the bridge wakes

    Scenario: A confirmed end while asleep orders nothing
      Given the bridge sleeps on a transport that tells presence
      When the speaker confirms the end of the session
      Then nothing is ordered
