# Learning Notes

My study guide for TrialMatch: concepts, diagrams and interview Q&A, one section per milestone.

---

## Lesson 0: The big picture (2026-12-19)

### The problem
Clinical trials test new medicines and each has 10–40 eligibility rules. Doctors can't read thousands of trials, so patients miss options and trials can't recruit. TrialMatch compares a patient's record with each trial's rules and shows which are met, not met or unknown.

### The pieces
| Piece | What it does |
|---|---|
| Frontend (React) | Pages to log in, enter a patient, watch progress, see results |
| Backend API (FastAPI) | Validates the request, saves it, replies immediately |
| Queue (Redis) | Jobs waiting to run |
| Worker (arq) | Does the slow work (search + LLM calls) |
| Database (Postgres + pgvector) | Users, runs, progress events, results, trial embeddings |
| AI workflow (LangGraph) | Fixed steps with branches, parallel work and a pause to ask a doctor |
| LLM (Groq / Gemini / Ollama) | Reads notes and rules; its answers get verified |

```
Browser ──"start a run"──▶ API ───job────▶ Redis ──▶ Worker runs LangGraph steps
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
- **Queue**: a list of jobs in Redis. The API adds jobs, workers take them in order.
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
- **Session cookie**: a random ID. The server looks it up in the `sessions` table on every request. Logout deletes the row, so the ID stops working immediately.
- **JWT**: signed data (user, expiry). The server checks the signature without a lookup, so it stays valid until it expires, even after logout.
- We chose sessions: see [ADR 0001](decisions/0001-session-cookies.md).

### Path of a request
```
request → RequestContextMiddleware (adds request_id) → route → response
                                                         └─ error → error handler → {"error": {code, message, request_id}}
```

### Glossary
- **Middleware**: code that runs before and after every request.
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
A migration is a numbered file with two functions: `upgrade` (make the change) and `downgrade` (undo it). It is stored in git with the code. The `alembic_version` table remembers the last one applied.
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
- **Constraint**: a rule the database refuses to break. **Index**: a sorted structure that lets Postgres find rows without reading the whole table.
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
- **Proxy**: a server that forwards requests to another server.
- **Mock**: a fake version of something, here the API, used in tests.

### Interview Q&A
**Q: Someone edits your JavaScript to skip the login check. What do they see?**
A: An empty shell. The page hides things only for convenience. Every request for data still needs a valid session, and the API returns 401 without one.

**Q: Why not keep the login token in localStorage?**
A: Any script on the page can read localStorage, so one injected script could steal it. JavaScript can't read an HttpOnly cookie.

---

## M1, part 4: Background runs (2026-12-25)

### What happens when a run starts
```mermaid
sequenceDiagram
    participant B as Browser
    participant A as API
    participant P as Postgres
    participant R as Redis
    participant W as Worker
    B->>A: POST /runs + Idempotency-Key
    A->>P: INSERT run (status = queued)
    A->>R: enqueue execute_run(run_id)
    A-->>B: 202 Accepted + run id
    W->>R: take next job
    W->>P: status = running
    loop each LangGraph step
        W->>P: event step_started
        W->>W: do the slow work
        W->>P: checkpoint (LangGraph state)
        W->>P: event step_completed + progress
    end
    W->>P: status = completed + result
    B->>A: GET /runs/{id}
    A->>P: SELECT run
    A-->>B: status, step, progress, result
```

### What is stored where
| Place | Holds | Written by |
|---|---|---|
| `runs` | Latest state: status, step, progress, result | API creates, worker updates |
| `run_events` | Every progress event, numbered per run | Worker |
| `checkpoints` tables | LangGraph's state after each step | LangGraph |
| Redis `arq:queue` | IDs of jobs waiting or in progress | API adds, worker removes |

### Status changes
```mermaid
stateDiagram-v2
    [*] --> queued: POST /runs
    queued --> running: worker takes the job
    running --> running: worker restarts, continues from checkpoint
    running --> completed
    running --> failed
```

### Worker stopped during step 2 (measured)
```
seq  event           step          time
 1   started                       55:25
 2   step_started    read_note     55:25
 3   step_completed  read_note     55:28   ← checkpoint saved
 4   step_started    find_trials   55:28   ← worker stopped here
 5   resumed                       55:34   ← worker back, loads the checkpoint
 6   step_started    find_trials   55:34   ← only the unfinished step runs again
```
How it decides: `graph.aget_state(config)` looks up checkpoints by `thread_id` (our run id). If there are any, we call `astream(None, config)`, and `None` tells LangGraph to continue from the saved state.

### Glossary
- **202 Accepted**: the request is valid and saved, but the work isn't finished.
- **Idempotency key**: a random value sent with a request. Sending the same key again returns the first result instead of doing the work twice.
- **Checkpoint**: the workflow's state saved after a step. **thread_id**: the key it is saved under.
- **Graph / node / edge / state** (LangGraph): the workflow / one step / the order between steps / the data passed along.

### Interview Q&A
**Q: The user double-clicks "Start". How do you avoid two runs?**
A: Both requests carry the same idempotency key. A unique constraint on (user_id, idempotency_key) lets only one row in, and the second request gets that same run back.

**Q: The worker dies halfway. What happens?**
A: The job is still in Redis, so a worker picks it up again. It loads the last checkpoint and continues with the unfinished step. That step runs twice, so its side effects must be safe to repeat.

**Q: Why commit the run before adding the job to the queue?**
A: The worker could take the job before the row is visible to it, find nothing and skip it.

---

## M1, part 5: Live progress (2026-12-25)

### How an event reaches the page
```mermaid
sequenceDiagram
    participant W as Worker
    participant P as Postgres
    participant R as Redis pub/sub
    participant A as API
    participant B as Browser
    B->>A: GET /runs/{id}/events (stays open)
    A->>R: SUBSCRIBE run:{id}
    A->>P: SELECT events with seq > 0
    A-->>B: id: 1, id: 2
    W->>P: INSERT event 3
    W->>R: PUBLISH run:{id}
    R-->>A: wake up
    A->>P: SELECT events with seq > 2
    A-->>B: id: 3
```
- **Postgres holds the events, Redis only announces them.** If an announcement is lost, the next check (every 5 s) still finds the event.
- **Subscribe first, then read.** In the other order, an event recorded between the two would be missed.
- **The API gives its database connection back before streaming.** Otherwise every open page would hold one until the run ended, and the pool would run out.

### Four ways a connection breaks
| What happens | How the page notices | What it does |
|---|---|---|
| Page refresh | New page load | Opens a stream from event 1 and rebuilds the page |
| Connection drops | `onerror`, state CONNECTING | The browser reconnects by itself and sends `Last-Event-ID` |
| API replies with an error | `onerror`, state CLOSED | We open a new stream after 3 s and skip events we already have |
| Connection dies silently | No event or ping for 12 s | We close it and open a new one |

The silent case was a real bug, found by stopping the API during a run. The run finished, but the page stayed at 0% because nobody told the browser that the connection was dead. The server now sends a `ping` every 5 s.

### SSE, polling or WebSockets
| | Direction | Reconnects by itself | Good for |
|---|---|---|---|
| Polling | Browser asks repeatedly | Not needed | Simple status, small delay is fine (our run list) |
| **SSE** | Server → browser | Yes, with `Last-Event-ID` | Progress, notifications (our run page) |
| WebSocket | Both ways | No, you write it | Chat, games, shared editing |

### Glossary
- **SSE (Server-Sent Events)**: an HTTP response that stays open while the server writes events into it.
- **EventSource**: the browser's built-in SSE client.
- **Pub/sub**: a publisher sends a message to a channel, and everyone subscribed at that moment gets it. Nothing is stored.

### Interview Q&A
**Q: The user refreshes during a run. What happens?**
A: The run isn't affected, because it lives in the worker. The run ID is in the URL, so the page opens the stream again, receives all saved events, rebuilds its state and continues live.

**Q: Why not send the events through Redis only?**
A: Pub/sub doesn't store messages. A page that connects late or drops for a moment would lose events for good.

---

## M2, part 1: Searching real trials (2026-12-28)

### What happens when you click Search
```mermaid
sequenceDiagram
    participant B as Browser
    participant A as Our API
    participant R as Redis
    participant C as ClinicalTrials.gov
    B->>A: POST /trials/search {condition, age, sex, city}
    A->>A: check every field (Pydantic)
    A->>R: same search in the last 10 minutes?
    alt yes
        R-->>A: saved results
    else no
        A->>A: build the parameters
        A->>C: GET /api/v2/studies?query.cond=...
        C-->>A: nested JSON, 10 trials
        A->>A: keep what we show, find the nearest open site
        A->>R: save for 10 minutes
    end
    A-->>B: total, trials, next_page_token
```

### How each field becomes a parameter
| Field | Parameter |
|---|---|
| Condition | `query.cond=type 2 diabetes` (the API knows synonyms: "T2D" works too) |
| Always | `filter.overallStatus=RECRUITING` |
| Age 58 | `filter.advanced=(AREA[MinimumAge]RANGE[MIN, 58 years] OR AREA[MinimumAge]MISSING) AND ...` |
| Sex | `AREA[Sex](ALL OR FEMALE)` |
| City + distance | `filter.geo=distance(37.7749,-122.4194,50mi)` |

### What the real API taught us
- **Missing is not "no".** Many trials state no maximum age. Without `OR ... MISSING`, a search for age 58 found 426 trials. With it, 802.
- **The search text is a small language.** Brackets, quotes and `NOT` have a meaning, and a stray `(` is an error. We remove them, so a user can't break or change the search.
- **It has a request limit.** Many requests at once got `429 Too Many Requests`. All our users share one server address, so we cache answers.
- **Only page 1 has the total.** Our fake API in the tests sent it on every page, so the tests passed while "Show more" was broken. Trying the real website found it.

### Why it is built this way
- **POST, although it only reads.** A GET puts the condition and age in the address, and addresses end up in browser history and server logs.
- **Timeouts.** 5 s to connect, 10 s to wait for data. Without them, a slow website would keep our requests open.
- **One retry, only for temporary problems** (no connection, 5xx). Not for 429, because asking again makes it worse.
- **The database connection is given back first.** Otherwise a slow outside website would use up our connections.
- **Tests use `httpx.MockTransport`.** It replaces the network, so tests are fast and don't depend on another website.

### Glossary
- **Upstream**: a service that our server depends on.
- **Cache / TTL**: a saved answer, and how long it may be used (here 10 minutes).
- **Pagination token**: a value from the API that says where the next page starts.
- **Backoff**: waiting a short, partly random time before a retry.

### Interview Q&A
**Q: The outside API is down. What does the user see?**
A: We try once more. Then we return 503 with a clear message and a request ID, and the page shows "Try again". Failures are never cached.

**Q: Why not let an LLM write the URL?**
A: It could invent parameters, and it would be hard to test. An LLM may fill in the fields, but they go through the same checks, and our code builds the URL.

---

## M2, part 2: The trial page (2026-12-28)

### Where a trial comes from
```mermaid
flowchart TD
    A[GET /trials/NCT...] --> B{Saved less than<br/>a day ago?}
    B -- yes --> S[Use our copy]
    B -- no --> C[Ask ClinicalTrials.gov]
    C -- found --> U[Save or replace it, then use it]
    C -- no such trial --> N[404 TRIAL_NOT_FOUND]
    C -- not answering --> O{Any older copy?}
    O -- yes --> S2[Use it. The page shows its date]
    O -- no --> E[503 TRIALS_UNAVAILABLE]
```

### Redis or Postgres?
| | Search results | One trial |
|---|---|---|
| Where | Redis | Postgres |
| How long | 10 minutes, then gone | Stays, refreshed after a day |
| Why | Only saves requests | The AI steps will need the rules again |

### Saving with an upsert
Two people can open the same new trial at the same moment. "Check if it exists, then insert" would fail for the second one. One statement does both:
```sql
INSERT INTO trials (nct_id, data, fetched_at) VALUES (...)
ON CONFLICT (nct_id) DO UPDATE SET data = ..., fetched_at = ...
```

### Splitting the rules text
Researchers type the rules as free text. The code reads it line by line and asks: is this a heading, or a rule?

| Line | What the code does |
|---|---|
| `Inclusion Criteria:` | Start a "who can join" list |
| `* HbA1c \>7%` | Add a rule (and turn `\>` into `>`) |
| `  * under another rule` | Add it one level deeper |
| `Offspring exclusion criteria include:` | Start a "who can't join" list for this group |
| `Patients with X may be eligible if:` | Add as a rule. It is an exception, not a new list |

Measured on 200 real trials: 187 have the usual two lists, the other 13 have a different layout, and no rule text was lost. **This measures layout, not correctness: nobody has checked all 200 by hand.**

The first version put 32 exclusion rules under "who can join", because of a line like the last one in the table. In a medical tool a wrong answer is worse than a missing one, so when the code isn't sure, it stays in the current list.

### A bug that only the real browser showed
- **A blank page.** `useEffect(() => window.scrollTo(0, 0))` returns what `scrollTo` returns. In new browsers that is a promise, but React expects a cleanup function or nothing. Our fake `scrollTo` returned nothing, so the tests passed.
- **Lesson:** a fake must behave like the real thing. We changed the fake first, saw the test fail, and then fixed the code.

### Glossary
- **Upsert**: insert a row, or update it if it already exists, in one statement.
- **JSONB**: a Postgres column type that stores JSON.
- **Stale data**: a saved copy that may be out of date.
- **Regression test**: a test that fails if a fixed bug comes back.

### Interview Q&A
**Q: Why save the raw API reply and not only the fields you show?**
A: If we improve how we read it, saved trials improve too, without downloading them again. The cost is more storage.

**Q: Why not use an LLM to split the rules?**
A: Two headings cover most trials, so code is free, instant and always gives the same result. An LLM is worth its cost for the next step: understanding what a single rule means.
