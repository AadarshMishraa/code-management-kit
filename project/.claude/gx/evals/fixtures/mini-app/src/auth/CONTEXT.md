# auth

Purpose: sign in state for the web app. Nothing else.

Public API: createSession, readSession

Invariants:
- Sessions are signed HttpOnly cookies (ADR-0001).

May import: nothing.

Do not:
- Issue JWTs or keep tokens in browser storage.

ADRs: ADR-0001
