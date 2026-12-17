Feature: Energy system and in-app energy purchase
  As a player of a mobile puzzle game
  I want my energy to refill over time and to be able to buy energy packs
  So that I can keep playing without long interruptions

  @positive @high @AC-1
  Scenario: AC-1 — Starting a level costs 1 energy; a level cannot be started…
    Given the preconditions for AC-1 are met
    When the user completes the flow described in AC-1
    Then starting a level costs 1 energy; a level cannot be started with 0 energy

  @negative @medium @AC-1
  Scenario: AC-1 — rule holds when the flow is attempted incorrectly
    Given the preconditions for AC-1 are not met
    When the user attempts the flow described in AC-1
    Then the attempt is rejected with an error message
    And no state is changed

  @positive @high @AC-2
  Scenario: AC-2 — Energy refills by 1 point every 20 minutes up to a maximum…
    Given the preconditions for AC-2 are met
    When the user completes the flow described in AC-2
    Then energy refills by 1 point every 20 minutes up to a maximum of 5

  @negative @medium @AC-2
  Scenario: AC-2 — rule holds when the flow is attempted incorrectly
    Given the preconditions for AC-2 are not met
    When the user attempts the flow described in AC-2
    Then the attempt is rejected with an error message
    And no state is changed

  @boundary @high @AC-2
  Scenario Outline: AC-2 — boundary values around 5
    Given AC-2 sets a maximum of 5
    When the measured value is <value>
    Then AC-2 is <result>

    Examples:
      | value | result    |
      | 4     | satisfied |
      | 5     | satisfied |
      | 6     | violated  |

  @positive @high @AC-3
  Scenario: AC-3 — Refill continues while the app is closed, based on server t…
    Given the preconditions for AC-3 are met
    When the user completes the flow described in AC-3
    Then refill continues while the app is closed, based on server time

  @negative @medium @AC-3
  Scenario: AC-3 — rule holds when the flow is attempted incorrectly
    Given the preconditions for AC-3 are not met
    When the user attempts the flow described in AC-3
    Then the attempt is rejected with an error message
    And no state is changed

  @positive @high @AC-4
  Scenario: AC-4 — Buying the "Energy Pack" in-app product adds 10 energy, whi…
    Given the preconditions for AC-4 are met
    When the user completes the flow described in AC-4
    Then buying the "Energy Pack" in-app product adds 10 energy, which may exceed the maximum

  @negative @medium @AC-4
  Scenario: AC-4 — rule holds when the flow is attempted incorrectly
    Given the preconditions for AC-4 are not met
    When the user attempts the flow described in AC-4
    Then the attempt is rejected with an error message
    And no state is changed

  @positive @high @AC-5
  Scenario: AC-5 — Energy is granted only after the store purchase is verified…
    Given the preconditions for AC-5 are met
    When the user completes the flow described in AC-5
    Then energy is granted only after the store purchase is verified by the server

  @negative @medium @AC-5
  Scenario: AC-5 — rule holds when the flow is attempted incorrectly
    Given the preconditions for AC-5 are not met
    When the user attempts the flow described in AC-5
    Then the attempt is rejected with an error message
    And no state is changed

  @positive @high @AC-6
  Scenario: AC-6 — A purchase that fails or is cancelled in the store grants n…
    Given the preconditions for AC-6 are met
    When the user completes the flow described in AC-6
    Then a purchase that fails or is cancelled in the store grants no energy and shows a message

  @negative @medium @AC-6
  Scenario: AC-6 — rule holds when the flow is attempted incorrectly
    Given the preconditions for AC-6 are not met
    When the user attempts the flow described in AC-6
    Then the attempt is rejected with an error message
    And no state is changed

  @edge_case @medium @AC-1
  Scenario: Repeating the action in quick succession applies it once
    Given the user is ready to complete "Energy system and in-app energy purchase"
    When the user triggers the same action twice within 1 second
    Then the action is applied exactly once
    And the second request receives the same result as the first

  @security @high @AC-1
  Scenario: Unauthenticated access is rejected
    Given a client without a valid session or token
    When the client calls the "Energy system and in-app energy purchase" flow directly
    Then access is denied with an authentication error
    And no data from any account is returned

  @security @high @AC-1
  Scenario: A user cannot act on another user's resources
    Given user "alice" is signed in
    And a resource owned by user "bob" exists
    When alice repeats the flow with bob's resource identifier
    Then access is denied with an authorisation error
    And bob's resource is unchanged
