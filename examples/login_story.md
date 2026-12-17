# REST API user authentication

As an API client of the account service
I want to exchange a user's email and password for an access token
So that I can call protected endpoints on the user's behalf

## Acceptance Criteria
- POST /auth/login with a registered email and correct password returns 200 and a JWT access token
- The access token expires after 15 minutes and is then rejected with 401
- A wrong password or unknown email returns 401 with the same generic error message
- After 5 consecutive failed attempts the account is locked for 15 minutes
- Protected endpoints return 401 when the Authorization header is missing or malformed
- A refresh token can be exchanged for a new access token exactly once
