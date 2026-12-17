# Cart checkout with card payment

As a signed-in shopper
I want to pay for the items in my cart with a saved card
So that I can complete my order without re-entering my details

## Acceptance Criteria
- The order total equals the sum of line items plus shipping, minus any applied coupon
- Free shipping applies when the cart subtotal is at least 50.00 EUR
- A coupon code can be applied once per order and is rejected when expired
- Checkout is blocked when any item in the cart is out of stock, and the item is highlighted
- A declined card shows the decline reason and leaves the cart unchanged
- On successful payment the shopper receives an order confirmation email within 2 minutes

## Notes
Payments go through an external payment service provider (PSP) that may time out.
