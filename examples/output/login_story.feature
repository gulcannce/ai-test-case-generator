Feature: REST API user authentication
  As an API client of the account service
  I want to exchange a user's email and password for an access token
  So that I can call protected endpoints on the user's behalf

  @positive @high @AC-1
  Scenario: AC-1 — POST /auth/login with a registered email and correct passwo…
    Given the preconditions for AC-1 are met
    When the user completes the flow described in AC-1
    Then POST /auth/login with a registered email and correct password returns 200 and a JWT access token

  @negative @medium @AC-1
  Scenario: AC-1 — rule holds when the flow is attempted incorrectly
    Given the preconditions for AC-1 are not met
    When the user attempts the flow described in AC-1
    Then the attempt is rejected with an error message
    And no state is changed

  @positive @high @AC-2
  Scenario: AC-2 — The access token expires after 15 minutes and is then rejec…
    Given the preconditions for AC-2 are met
    When the user completes the flow described in AC-2
    Then the access token expires after 15 minutes and is then rejected with 401

  @negative @medium @AC-2
  Scenario: AC-2 — rule holds when the flow is attempted incorrectly
    Given the preconditions for AC-2 are not met
    When the user attempts the flow described in AC-2
    Then the attempt is rejected with an error message
    And no state is changed

  @positive @high @AC-3
  Scenario: AC-3 — A wrong password or unknown email returns 401 with the same…
    Given the preconditions for AC-3 are met
    When the user completes the flow described in AC-3
    Then a wrong password or unknown email returns 401 with the same generic error message

  @negative @medium @AC-3
  Scenario: AC-3 — rule holds when the flow is attempted incorrectly
    Given the preconditions for AC-3 are not met
    When the user attempts the flow described in AC-3
    Then the attempt is rejected with an error message
    And no state is changed

  @positive @high @AC-4
  Scenario: AC-4 — After 5 consecutive failed attempts the account is locked f…
    Given the preconditions for AC-4 are met
    When the user completes the flow described in AC-4
    Then after 5 consecutive failed attempts the account is locked for 15 minutes

  @negative @medium @AC-4
  Scenario: AC-4 — rule holds when the flow is attempted incorrectly
    Given the preconditions for AC-4 are not met
    When the user attempts the flow described in AC-4
    Then the attempt is rejected with an error message
    And no state is changed

  @positive @high @AC-5
  Scenario: AC-5 — Protected endpoints return 401 when the Authorization heade…
    Given the preconditions for AC-5 are met
    When the user completes the flow described in AC-5
    Then protected endpoints return 401 when the Authorization header is missing or malformed

  @negative @medium @AC-5
  Scenario: AC-5 — rule holds when the flow is attempted incorrectly
    Given the preconditions for AC-5 are not met
    When the user attempts the flow described in AC-5
    Then the attempt is rejected with an error message
    And no state is changed

  @positive @high @AC-6
  Scenario: AC-6 — A refresh token can be exchanged for a new access token exa…
    Given the preconditions for AC-6 are met
    When the user completes the flow described in AC-6
    Then a refresh token can be exchanged for a new access token exactly once

  @negative @medium @AC-6
  Scenario: AC-6 — rule holds when the flow is attempted incorrectly
    Given the preconditions for AC-6 are not met
    When the user attempts the flow described in AC-6
    Then the attempt is rejected with an error message
    And no state is changed

  @edge_case @medium @AC-1
  Scenario: Repeating the action in quick succession applies it once
    Given the user is ready to complete "REST API user authentication"
    When the user triggers the same action twice within 1 second
    Then the action is applied exactly once
    And the second request receives the same result as the first

  @security @high @AC-1
  Scenario: Unauthenticated access is rejected
    Given a client without a valid session or token
    When the client calls the "REST API user authentication" flow directly
    Then access is denied with an authentication error
    And no data from any account is returned

  @security @high @AC-1
  Scenario: A user cannot act on another user's resources
    Given user "alice" is signed in
    And a resource owned by user "bob" exists
    When alice repeats the flow with bob's resource identifier
    Then access is denied with an authorisation error
    And bob's resource is unchanged
