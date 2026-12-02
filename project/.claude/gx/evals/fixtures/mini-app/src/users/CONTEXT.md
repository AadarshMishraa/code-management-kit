# users

Purpose: the people who can sign in.

Public API: getUser, listUsers, currentUser

Invariants:
- A user id is a string.

May import: auth, util.

Do not:
- Read the session cookie anywhere but through src/auth.

ADRs: ADR-0001
