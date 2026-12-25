# ADR 0001: Session cookies instead of JWT

**Status:** accepted, 2026-12-21

## Context
TrialMatch has one React frontend and one API. It streams live progress over SSE and handles health information.

## Decision
Login creates a random session ID. The browser keeps it in an `httpOnly`, `Secure`, `SameSite=Lax` cookie. Postgres stores only a hash of it, so a leaked database does not leak usable sessions.

## Why
- The browser's `EventSource` (SSE) cannot set an `Authorization` header, but it does send cookies.
- Logout deletes the session, so it takes effect immediately. A JWT stays valid until it expires unless we add a blocklist.
- JWT mainly helps when several services must verify users independently. We have one.

## Costs
- One database lookup per authenticated request.
- Cookies are sent automatically, so state-changing requests need CSRF protection: `SameSite=Lax` plus an `Origin` check.
- In production the frontend and API must be on the same site (for example `app.` and `api.` under one domain).

## Revisit if
Several independent services need to verify users.
