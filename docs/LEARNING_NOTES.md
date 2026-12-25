# Learning Notes

My study guide for TrialMatch: concepts, diagrams and interview Q&A, one section per milestone.

---

## Lesson 0: The big picture (2026-12-19)

### The problem
Clinical trials test new medicines and each has 10–40 eligibility rules. Doctors can't read thousands of trials, so patients miss options and trials can't recruit. TrialMatch is a **job-matcher**: trial = job posting, eligibility rules = requirements, patient record = resume.

### The pieces (restaurant analogy)
| Piece | Analogy | In TrialMatch |
|---|---|---|
| Frontend (React) | Dining room | Pages to log in, enter a patient, watch progress, see results |
| Backend API (FastAPI) | Waiter | Validates, records the order, replies immediately |
| Queue (Redis) | Order tickets | Jobs waiting to run |
| Worker (arq) | Kitchen | Does the slow work (search + LLM calls) |
| Database (Postgres + pgvector) | Filing cabinet | Users, runs, progress events, results, trial embeddings |
| AI workflow (LangGraph) | Recipe | Fixed steps with branches, parallel work and a pause to ask a doctor |
| LLM (Groq / Gemini / Ollama) | Clever assistant who sometimes invents things | Reads notes and rules; its answers get verified |

```
Browser ──"start a run"──▶ API ──ticket──▶ Redis ──▶ Worker runs LangGraph steps
   ▲                        │                             │
   └── live progress (SSE) ─┴──────── saved in Postgres ◀─┘
```

### Maria's journey
1. Submit note → API saves a run, enqueues a job, returns **202 Accepted + run_id** instantly.
2. Worker: redact PII → extract profile → search ClinicalTrials.gov + vector search → prefilter → evaluate each trial in parallel.
3. Every step saves an event to Postgres and announces it; the browser's SSE connection updates the progress bar.
4. Unknowns that matter → workflow **pauses** (interrupt) and asks the clinician, then resumes from the checkpoint.
5. Result: Likely / Possibly / Not eligible, with ✅/❌/❓ per rule and a verified quote as evidence.

### Key decisions
- Groq free tier for the LLM to start; Gemini free tier for embeddings; Ollama later (native on macOS for GPU).
- Refresh = reconnect, never re-run: run_id lives in the URL, events live in the DB.

### Glossary
- **API**: a set of URLs a program can call to ask another program to do something.
- **Queue**: a waiting line of jobs; the API adds jobs, workers take them.
- **Worker**: a separate process that does slow jobs from the queue.
- **LLM**: large language model; predicts text, useful for reading messy language, but can be wrong.
- **Embedding**: a list of numbers representing meaning, so similar texts have similar numbers.
- **PII**: personally identifiable information (names, phone numbers, SSNs…).

### Interview Q&A
**Q: Why does TrialMatch use a background worker instead of doing the work in the API request?**
A: A run takes minutes (many LLM calls and API searches). Holding an HTTP request open that long is fragile: timeouts, browser refreshes and server restarts would kill the work. The API instead records the run and returns 202 immediately; a worker does the slow part and saves progress to the database, so the browser can disconnect and reconnect without losing or repeating work.

---

## M0, part 1: The backend base (2026-12-21)

### What we built
Postgres, Redis and the API start together with `make up`. The API has settings, one error format, JSON logs and health checks.

### Sessions vs JWT
- **Session cookie** = coat check ticket: a meaningless number the server looks up. Logout crosses it out immediately.
- **JWT** = signed wristband: readable without a lookup, but valid until it expires, even after logout.
- We chose sessions: see [ADR 0001](decisions/0001-session-cookies.md).

### Path of a request
```
request → RequestContextMiddleware (adds request_id) → route → response
                                                         └─ error → error handler → {"error": {code, message, request_id}}
```

### Glossary
- **Middleware**: code that wraps every request, like a security desk everyone walks past.
- **Request ID**: a unique number per request. The user can quote it, and we can find the matching logs.
- **Liveness**: "is the process running?" **Readiness**: "can it reach its database and Redis?"
- **Health check**: a question Docker asks repeatedly to know whether a container works.
- **CSRF**: another website tricking your browser into sending a request with your cookie.
- **Lockfile** (`uv.lock`): exact versions of every library, so every computer installs the same ones.

### Interview Q&A
**Q: What does your API return when something unexpected breaks?**
A: A generic message, the code `INTERNAL_ERROR` and a request ID. The stack trace goes only to the server logs, because it can reveal secrets or how the system is built. Support finds the logs through the request ID.

**Q: Why separate liveness from readiness?**
A: If Redis is down, restarting the API won't help. It is alive but not ready, so traffic should wait instead.

---

## M1, part 1: Users and sessions tables (2026-12-21)

### Migrations
A migration is a numbered file with two functions: `upgrade` (make the change) and `downgrade` (undo it). It is like a git commit for the database. The `alembic_version` table remembers the last one applied.
```
change a model → make migration name="..." → READ the generated file → make migrate → make test
```
Never edit a migration that others have already run. Write a new one.

### Table design
```
users (id, email, password_hash, created_at)
  └──< sessions (id, user_id, token_hash, created_at, expires_at)     one user, many logged-in browsers
```
- **The database enforces the rules too.** Unique, lowercase emails are guaranteed even if our Python code has a bug.
- **We never store the real secrets**, only a hash of the password and a hash of the session ID.
- **`ON DELETE CASCADE`**: deleting a user also deletes their sessions.

### Glossary
- **ORM** (SQLAlchemy): lets us use Python classes instead of writing SQL by hand.
- **Primary key**: the column that uniquely identifies a row. **Foreign key**: a column pointing to a row in another table.
- **Constraint**: a rule the database refuses to break. **Index**: like a book's index, it finds rows without reading them all.
- **Hash**: a one-way scramble. Easy to compute, not practical to reverse.
- **Integration test**: tests our code together with a real service, here Postgres.

### Interview Q&A
**Q: Two people register the same email at the same moment. What happens?**
A: Checking first in Python isn't enough, because both checks can pass before either one saves. The unique constraint in Postgres lets only one succeed, and the API turns the other into a friendly error.

**Q: Why hash session IDs in the database?**
A: If the database leaks, raw session IDs would let an attacker log in as anyone with an active session. Hashes can't be used as cookies.

---

## M1, part 2: Register, login, logout (2026-12-21)

### Who does what
```
browser → api/v1/auth.py          HTTP: reads the request, sets the cookie
            → services/auth_service.py    rules: is the password right? start a session
                → core/security.py        hashing and random tokens
                → db/models               users and sessions tables
```
The service knows nothing about HTTP, so the rules could be reused or tested without a web server.

### Attack → defence
| Attack | Defence |
|---|---|
| Database is stolen | Only hashes of passwords and session tokens are stored |
| Guessing passwords | Argon2 is slow on purpose; 10 attempts per minute per address |
| Finding out who has an account through login | Same message and similar timing for wrong password and unknown email |
| Injected script steals the cookie | `HttpOnly`: JavaScript can't read it |
| Another website acts as you (CSRF) | `SameSite=Lax` and the `Origin` check |
| Copied cookie used after logout | Logout deletes the session on the server |

**Known gap:** *register* still says "already exists", so it reveals whether an email has an account. Hiding that needs email verification, which v1 doesn't have.

### Glossary
- **Authentication**: who are you? **Authorization**: are you allowed to do this?
- **Dependency** (FastAPI): something a route asks for, such as `CurrentUser`, which FastAPI prepares first.
- **Argon2**: a deliberately slow password hash. **SHA-256**: a fast hash, fine for long random tokens.
- **Rate limit**: the maximum number of requests allowed in a period.

### Interview Q&A
**Q: Why Argon2 for passwords but SHA-256 for session tokens?**
A: People choose guessable passwords, so each guess must be expensive. Session tokens are 256 random bits that can't be guessed, so a fast hash is safe, and we compute it on every request.

**Q: How do you protect a route?**
A: It asks for `CurrentUser`. That dependency looks up the session and returns 401 if there isn't a valid one, so the route's code never runs for strangers.

---

## M1, part 3: The login page (2026-12-21)

### Who does what
```
main.tsx → App.tsx (which page for which URL?)
             ├─ /login, /register → AuthPage → useSignIn ─┐
             └─ /  → RequireUser → HomePage → useLogout ──┼─→ lib/api.ts → /api/v1/...
                         └─ useUser ("who am I?") ────────┘
```

### Key ideas
- **The server decides who is logged in.** The page can't read the cookie, so it asks `GET /auth/me`. That is why a refresh keeps you logged in.
- **Frontend checks are for convenience, backend checks are for security.** Anyone can skip our page and call the API directly, so the API checks everything again.
- **Vite proxy**: the browser talks only to `localhost:5173`, and Vite passes `/api` calls on to the API. One address means the cookie works without extra setup.
- **Every state needs a design**: loading, wrong input, refused by the API, API unreachable, success.

### Glossary
- **Component**: a reusable piece of the page. **Hook**: a function starting with `use` that gives a component data or behaviour.
- **TanStack Query**: fetches server data and keeps a shared copy, so every component sees the same user.
- **zod**: describes what valid data looks like and checks it.
- **Proxy**: a middleman that passes requests on.
- **Mock**: a fake version of something, here the API, used in tests.

### Interview Q&A
**Q: Someone edits your JavaScript to skip the login check. What do they see?**
A: An empty shell. The page hides things only for convenience. Every request for data still needs a valid session, and the API returns 401 without one.

**Q: Why not keep the login token in localStorage?**
A: Any script on the page can read localStorage, so one injected script could steal it. JavaScript can't read an HttpOnly cookie.
