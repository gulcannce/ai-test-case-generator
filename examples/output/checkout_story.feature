Feature: Cart checkout with card payment
  As a signed-in shopper
  I want to pay for the items in my cart with a saved card
  So that I can complete my order without re-entering my details

  @positive @high @AC-1
  Scenario: AC-1 — The order total equals the sum of line items plus shipping,…
    Given the preconditions for AC-1 are met
    When the user completes the flow described in AC-1
    Then the order total equals the sum of line items plus shipping, minus any applied coupon

  @negative @medium @AC-1
  Scenario: AC-1 — rule holds when the flow is attempted incorrectly
    Given the preconditions for AC-1 are not met
    When the user attempts the flow described in AC-1
    Then the attempt is rejected with an error message
    And no state is changed

  @positive @high @AC-2
  Scenario: AC-2 — Free shipping applies when the cart subtotal is at least 50…
    Given the preconditions for AC-2 are met
    When the user completes the flow described in AC-2
    Then free shipping applies when the cart subtotal is at least 50.00 EUR

  @negative @medium @AC-2
  Scenario: AC-2 — rule holds when the flow is attempted incorrectly
    Given the preconditions for AC-2 are not met
    When the user attempts the flow described in AC-2
    Then the attempt is rejected with an error message
    And no state is changed

  @boundary @high @AC-2
  Scenario Outline: AC-2 — boundary values around 50 EUR
    Given AC-2 sets a minimum of 50 EUR
    When the measured value is <value>
    Then AC-2 is <result>

    Examples:
      | value     | result    |
      | 49.99 EUR | violated  |
      | 50 EUR    | satisfied |
      | 50.01 EUR | satisfied |

  @positive @high @AC-3
  Scenario: AC-3 — A coupon code can be applied once per order and is rejected…
    Given the preconditions for AC-3 are met
    When the user completes the flow described in AC-3
    Then a coupon code can be applied once per order and is rejected when expired

  @negative @medium @AC-3
  Scenario: AC-3 — rule holds when the flow is attempted incorrectly
    Given the preconditions for AC-3 are not met
    When the user attempts the flow described in AC-3
    Then the attempt is rejected with an error message
    And no state is changed

  @positive @high @AC-4
  Scenario: AC-4 — Checkout is blocked when any item in the cart is out of sto…
    Given the preconditions for AC-4 are met
    When the user completes the flow described in AC-4
    Then checkout is blocked when any item in the cart is out of stock, and the item is highlighted

  @negative @medium @AC-4
  Scenario: AC-4 — rule holds when the flow is attempted incorrectly
    Given the preconditions for AC-4 are not met
    When the user attempts the flow described in AC-4
    Then the attempt is rejected with an error message
    And no state is changed

  @positive @high @AC-5
  Scenario: AC-5 — A declined card shows the decline reason and leaves the car…
    Given the preconditions for AC-5 are met
    When the user completes the flow described in AC-5
    Then a declined card shows the decline reason and leaves the cart unchanged

  @negative @medium @AC-5
  Scenario: AC-5 — rule holds when the flow is attempted incorrectly
    Given the preconditions for AC-5 are not met
    When the user attempts the flow described in AC-5
    Then the attempt is rejected with an error message
    And no state is changed

  @positive @high @AC-6
  Scenario: AC-6 — On successful payment the shopper receives an order confirm…
    Given the preconditions for AC-6 are met
    When the user completes the flow described in AC-6
    Then on successful payment the shopper receives an order confirmation email within 2 minutes

  @negative @medium @AC-6
  Scenario: AC-6 — rule holds when the flow is attempted incorrectly
    Given the preconditions for AC-6 are not met
    When the user attempts the flow described in AC-6
    Then the attempt is rejected with an error message
    And no state is changed

  @boundary @high @AC-6
  Scenario Outline: AC-6 — boundary values around 2 minutes
    Given AC-6 sets a maximum of 2 minutes
    When the measured value is <value>
    Then AC-6 is <result>

    Examples:
      | value     | result    |
      | 1 minute  | satisfied |
      | 2 minutes | satisfied |
      | 3 minutes | violated  |

  @edge_case @medium @AC-1
  Scenario: Repeating the action in quick succession applies it once
    Given the user is ready to complete "Cart checkout with card payment"
    When the user triggers the same action twice within 1 second
    Then the action is applied exactly once
    And the second request receives the same result as the first

  @security @high @AC-1
  Scenario: Unauthenticated access is rejected
    Given a client without a valid session or token
    When the client calls the "Cart checkout with card payment" flow directly
    Then access is denied with an authentication error
    And no data from any account is returned

  @security @high @AC-1
  Scenario: A user cannot act on another user's resources
    Given user "alice" is signed in
    And a resource owned by user "bob" exists
    When alice repeats the flow with bob's resource identifier
    Then access is denied with an authorisation error
    And bob's resource is unchanged
