# TrialMatch — Project Plan

> Living plan for TrialMatch. Mode: **learn first, then build.** Each milestone starts with the concepts, then the code, then an explain-back and interview Q&A (see Part F and `LEARNING_NOTES.md`).

---

## Decisions log
| Date | Decision |
|---|---|
| 2026-12-28 | Opened trials are saved in `trials` as the **raw API reply** (JSONB) and refreshed after a day. If ClinicalTrials.gov is down, the older copy is shown with its date. Code, not an LLM, splits the eligibility text into inclusion and exclusion groups; an LLM will split single rules in M3. |
| 2026-12-28 | Trial search starts with a **form, no LLM**. An LLM (or simple rules) can fill in the same `TrialSearch` fields from a sentence later. Search is `POST /trials/search`, so health details stay out of addresses and logs. Age limits are filtered by the API with `OR ... MISSING`, so trials without a limit stay in. Results are cached in Redis for 10 minutes; storing trials in Postgres comes with ingestion. |
| 2026-12-19 | Architecture (C1) agreed as-is. |
| 2026-12-19 | Primary LLM to start: **Groq free tier** (`LLM_PROVIDER=groq`). Embeddings: **Gemini free tier** (`gemini-embedding-001`, output dimensionality 768) behind `integrations/embeddings.py`. Ollama added later as fallback/bake-off candidate, run **natively on macOS** (Docker on macOS has no GPU access) and reached from containers at `http://host.docker.internal:11434`. Final defaults still decided by the M5 bake-off. |
| 2026-12-25 | `arq` 0.28 requires `redis<6`, so redis-py stays on 5.x. Checkpoint tables are managed by LangGraph and ignored by Alembic. Real steps replace the pretend graph in M3. |
| 2026-12-21 | Auth uses **server-side session cookies instead of JWT** ([ADR 0001](decisions/0001-session-cookies.md)). |
| 2026-12-19 | Local Python 3.12 managed with **uv**; the backend itself runs in Docker. |

---

## PART A: Background

### A1. Goal
A deep, resume-worthy AI/LLM engineering project using **Python FastAPI + React + Docker + LangGraph**, deployed with a live URL, an eval suite with results in the README, observability, durable agent runs, and a README covering architecture, tradeoffs and "what I'd do differently". Healthcare B2B agents (prior auth, referrals, trials) are an active startup area.

### A2. Scope
- Models: **free or local only** (Ollama locally; Groq and Gemini free tiers; no recurring cost).
- Hosting: **build and run locally first, host afterwards**, Vercel where it fits.
- Later features (not v1): a full patient-history copilot, and a "past results of similar trials" view.

### A3. TrialMatch: what it is
- A clinical trial tests a **new** medicine on volunteers. Each trial has 10–40 eligibility rules ("age 18–75", "HER2-positive", "no heart failure", "HbA1c < 8%").
- Doctors have no time to read thousands of trials, so patients miss options and trials can't recruit.
- **Analogy:** a trial is a job posting, its eligibility rules are the job requirements, the patient record is the resume, and TrialMatch is the job-matcher.
- TrialMatch does **not** find "a medicine that already worked". That's what the trial is trying to find out.
- **Users:**
  1. Patient or family: "Which trials near me could Mom join?"
  2. Oncologist: "This patient likely qualifies for 2 nearby trials."
  3. Trial coordinator: reverse matching, a stretch goal.
- **Not** a diagnosis tool. Output is "trials to discuss with your doctor, and why".
- **Demo patient:** "Maria, 58F, San Jose, stage III HER2+ breast cancer, finished docetaxel+carboplatin, type 2 diabetes on metformin, normal creatinine, heart history not mentioned" (synthetic).

### A4. Engineering rules
1. **Git:** Zeel is the only contributor. Repo-local `user.name`/`user.email` are set to Zeel's; no co-author or tool-attribution lines in commits, PRs, comments, docs or metadata. Neutral branch names (`feature/...`, `main`).
2. **Architecture:** a clear separation of frontend, backend API, AI workflows, integrations and the DB layer; clean, modular code; a documented AI workflow.
3. **Async:** every long operation runs in background jobs. Requests never block, and status is tracked.
4. **Persistence:** refreshing or closing the browser **reconnects** to running work and never restarts it. Status, history and intermediate results live in the DB.
5. **UI/UX:** modern, clean and responsive, with loading, progress, success and failure states.
6. **AI:** a real, complete LangGraph implementation using checkpointing, interrupts/HITL, conditional routing, parallel execution, retries, streaming. Verify signatures against the official docs or the installed `langgraph` package source.
7. **Models:** free or local only, evaluated before finalizing.
8. **Hosting:** evaluate Vercel, Cloudflare, Render and Hostinger (see C8). Decide after local works.
9. **Security:** authN/authZ, input validation, secret management, rate limiting, retries and timeouts, no leaked internals, a consistent error envelope, friendly messages.
10. **Quality:** reliability, security and maintainability. No half-done features or temporary hacks, and no premature complexity.

---

## PART B: Prerequisites
1. Empty GitHub repo `zeelthakkar02/trialmatch`.
2. Repo-local git identity set to Zeel's and verified with `git config user.name; git config user.email`.
3. Tools: Python 3.12+ (via uv), Node 20+, Docker Desktop; Ollama optional (later).
4. Lesson 0 (big picture) before any code.

---

## PART C: Implementation spec

### C1. Architecture
```
React SPA (Vite) ──REST /api/v1──▶ FastAPI "api" ──enqueue──▶ Redis ──▶ arq "worker"(s)
     ▲                               │     ▲                               │
     └─── SSE /runs/{id}/events ─────┘     └── Redis pub/sub (live) ◀──────┤
                                     │                                     ▼
                        Postgres 16 + pgvector  ◀──── LangGraph graph (AsyncPostgresSaver checkpoints)
                                                         ├─▶ LLM provider layer: Ollama | Groq(free) | Gemini(free)
                                                         ├─▶ ClinicalTrials.gov API v2 (public, no key)
                                                         └─▶ Presidio (PII redaction)
```
**Why arq:** it's asyncio-native, needs only Redis, and handles retries and job IDs. Celery isn't asyncio-native.

**Backend libraries:** FastAPI, Uvicorn, Pydantic v2, pydantic-settings, SQLAlchemy 2.0 async + asyncpg, Alembic, pgvector, arq, redis-py (asyncio), httpx, tenacity, langgraph, langgraph-checkpoint-postgres, langchain-core, langchain-ollama, langchain-groq, langchain-google-genai, presidio-analyzer/anonymizer, pwdlib[argon2], structlog, rank-bm25 (eval baseline), pytest, pytest-asyncio, respx, ruff, mypy.

**Frontend libraries:** React 18+, TypeScript, Vite, Tailwind, shadcn/ui, TanStack Query, React Router, zod, react-hook-form, sonner (toasts), lucide-react, Playwright (e2e).

### C2. Repo layout
```
trialmatch/
  backend/
    app/
      main.py                      # app factory, middleware, exception handlers, routers
      api/v1/{auth,runs,patients,trials,evals,health}.py
      core/{config,security,errors,logging,rate_limit,deps}.py
      db/{base,session}.py  db/models/{user,run,run_event,trial,trial_criterion,patient,audit_event}.py
      schemas/{auth,run,patient,trial,errors,events}.py
      services/{run_service,event_service,trial_service,patient_service,auth_service}.py
      integrations/{ctgov_client,llm_provider,embeddings,redaction}.py
      ai/{graph.py,state.py,nodes/*.py,subgraphs/evaluate_trial.py,prompts/*.md,rules/engine.py}
      workers/{settings.py,tasks.py,recovery.py}
    migrations/  tests/{unit,integration}  evals/{trec_loader,metrics,run_eval}.py
    pyproject.toml  Dockerfile
  frontend/
    src/{pages,components,features/{runs,auth,patients,trials},hooks,lib/{api,sse,errors}}
    package.json  Dockerfile
  data/{synthea/,seed/}  docs/{architecture.md, ai-workflow.md, decisions/}
  docker-compose.yml  Makefile  .env.example  .github/workflows/ci.yml  README.md  LICENSE
```

### C3. Database (Postgres + pgvector)
| Table | Key columns |
|---|---|
| `users` | id, email (unique), password_hash, created_at |
| `sessions` | id, user_id, token_hash (unique), created_at, expires_at |
| `patients` | id, user_id, label, raw_text (redacted), profile_json, source (synthea/paste/form) |
| `runs` | id (uuid = LangGraph thread_id), user_id, patient_id, status, current_step, progress_pct, interrupt_payload, result_json, error_code, error_message (user-safe), idempotency_key, heartbeat_at, created/updated/completed_at |
| `run_events` | id, run_id, seq (monotonic per run), type, payload_json, created_at (unique on run_id+seq) |
| `trials` | nct_id (pk), version/last_update, title, conditions[], phase, status, min_age, max_age, sex, locations_json, eligibility_text, raw_json, embedding vector(768) |
| `trial_criteria` | id, nct_id, trial_version, kind (inclusion/exclusion), text, category, rule_json (nullable), parse_model |
| `criterion_verdicts` | id, run_id, nct_id, criterion_id, verdict (met/not_met/unknown), evidence_quote, evidence_verified bool, method (rule/llm), confidence |
| `audit_events` | id, user_id, run_id, action, details_json, created_at |

LangGraph checkpoint tables are created by `AsyncPostgresSaver.setup()`.

### C4. API (all under `/api/v1`, JSON, one error envelope)
| Method | Path | Notes |
|---|---|---|
| POST | /auth/register, /auth/login, /auth/logout; GET /auth/me | opaque session ID in an httpOnly cookie; a demo account seeded |
| GET/POST | /patients, GET /patients/{id}, GET /patients/demo | Synthea demo patients listed |
| POST | /runs | `Idempotency-Key` header, returns **202 {run_id}** |
| GET | /runs, /runs/{id} | list plus snapshot (status, step, progress, partial results, interrupt questions) |
| GET | /runs/{id}/events | **SSE**; honors `Last-Event-ID`; replays from `run_events` then tails Redis; `ping` event every 5 s |
| POST | /runs/{id}/resume | body = answers to interrupt questions, returns 202 |
| POST | /runs/{id}/cancel | returns 202 |
| POST | /trials/search | condition, age, sex, city, radius; live from ClinicalTrials.gov, cached 10 min |
| GET | /trials/cities | cities that the search knows |
| GET | /trials/{nct_id} | trial plus parsed criteria |
| GET | /evals/latest | eval results table |
| GET | /health/live, /health/ready | readiness checks DB, Redis and the LLM provider |

**Error envelope:** `{"error": {"code": "RUN_NOT_FOUND", "message": "We couldn't find that run.", "request_id": "..."}}`. Codes include VALIDATION_ERROR, UNAUTHORIZED, FORBIDDEN, NOT_FOUND, RATE_LIMITED (+`Retry-After`), CONFLICT, LLM_UNAVAILABLE, UPSTREAM_TIMEOUT and INTERNAL_ERROR. 404 is used (not 403) for other users' resources.

**SSE event types:** `step_started`, `step_completed`, `progress` {done,total,label}, `trial_evaluated` {nct_id,status}, `awaiting_input` {questions}, `completed` {summary}, `failed` {code,message}, `cancelled`.

### C5. Async and persistence flow
1. `POST /runs` validates input, inserts the run (`queued`), enqueues the arq job `execute_run(run_id)` with job_id=run_id (dedupe) and returns 202. An idempotency key on repeat returns the same run_id.
2. The worker sets the status to `running`, then runs `graph.astream(input, config={"configurable":{"thread_id": run_id}}, stream_mode=["updates","custom"], durability="sync")`. Each custom event (from `get_stream_writer()`) and each node update goes to the event_service, which **inserts into `run_events` with the next seq** and publishes to Redis channel `run:{id}`. The `runs` snapshot fields are updated, and the heartbeat is written every 10 s.
3. **Frontend reconnect:** the URL `/runs/:id` is the source of truth and recent IDs are kept in localStorage. On mount the frontend fetches the snapshot, then opens an EventSource. The browser sends `Last-Event-ID` automatically, and the server replays seq > last before tailing. **Refresh means reconnect, never re-run.**
4. **Interrupt:** a node calls `interrupt(questions)`. The worker sees the `__interrupt__` in the stream, sets `awaiting_input` and stores the payload, then emits `awaiting_input`. `POST /resume` enqueues `resume_run(run_id, answers)`, which calls `graph.astream(Command(resume=answers), same config)`.
5. **Crash recovery:** on worker startup (and on a periodic cron), runs with status `running` and a heartbeat older than 60 s are re-enqueued. The worker calls `graph.astream(None, config)`, which continues from the last checkpoint.
6. **Cancel:** sets a flag in Redis and the DB. Nodes check it between steps and raise a Cancelled error, and the status becomes `cancelled`.
7. **Limits:** max 2 concurrent runs per user, a run timeout of 20 min (the UI shows the progress).

### C6. LangGraph workflow
**State (TypedDict):** `run_id, patient_raw, patient_redacted, profile: PatientProfile, search_plan, candidates: list[Trial], prefiltered, widen_attempts:int, evaluations: Annotated[list[TrialEvaluation], operator.add], ranked, questions, answers, affected_trials, report, errors: Annotated[list, operator.add]`.

**Nodes and edges:**
1. `redact_input`: Presidio removes names, SSNs, phones, emails and addresses (city is kept for geo).
2. `extract_profile`: the LLM structured output produces a `PatientProfile`, with fields age, sex, location (city and lat/lon via a small offline geocode table), conditions (name, stage, biomarkers), prior_treatments, medications, labs (value, unit, date), comorbidities and pregnancy. **Each field has `evidence` (a source quote). If something isn't stated, it's `null`, meaning unknown.**
3. `plan_search`: condition synonyms and search terms, plus filters (recruiting, radius 50 mi, sex, age).
4. **Parallel:** `search_ctgov` (API v2 `/api/v2/studies` with `query.cond`, `query.term`, `filter.overallStatus=RECRUITING`, `filter.geo=distance(lat,lon,50mi)`, pagination; results cached and upserted into `trials`) and `search_vectors` (pgvector cosine over trial embeddings). Both fan in to `merge_dedupe` by nct_id, with a cap of about 100.
5. `prefilter`: deterministic checks on age range, sex, status and distance. This narrows the set to about 30–40.
6. **Conditional:** if fewer than 3 candidates and `widen_attempts < 2`, go to `widen_search` (double the radius, relax terms) and loop back to step 4. Otherwise continue.
7. **Fan-out with `Send("evaluate_trial", {...})` per trial**, into the subgraph `evaluate_trial`:
   - `parse_criteria`: an LLM splits the eligibility text into criteria with kind, category and optional `rule_json` (e.g. `{"field":"labs.hba1c","op":"<","value":8,"unit":"%"}`). **Cached** in `trial_criteria` by (nct_id, version).
   - `check_criteria`: the `rules/engine.py` deterministic check runs first. For the rest, the LLM returns a verdict, an exact evidence quote and a confidence. For exclusion rules, "met" means the patient is excluded.
   - `verify_evidence`: each quote must be a substring of the (redacted) patient text or profile evidence. If not, the verdict becomes `unknown` and `evidence_verified=false` (logged).
   - A per-trial try/except records the failure as `could_not_evaluate` without failing the run.
8. `rank`: a trial is **likely eligible** if all inclusions are met and no exclusion is hit; **possibly eligible** if there are no failures but some unknowns; otherwise **not eligible**. Ties are broken by % met, fewer unknowns, vector similarity and distance.
9. **Conditional:** if the top 10 include possibly-eligible trials whose unknowns could flip them, `ask_clinician` builds deduplicated questions (max 5) and calls **`interrupt(questions)`**. On resume, the answers are merged into the profile, `affected_trials` is computed, and **only those** are re-sent to `evaluate_trial`, then back to `rank`. Otherwise go to `report`.
10. `report`: per-trial checklist, "questions to ask your doctor", nearest site and contact, link to clinicaltrials.gov, summary counts.

**LangGraph features used:** `StateGraph`, conditional edges, parallel branches, `Send` map-reduce, a subgraph; `RetryPolicy` (backoff) on LLM and HTTP nodes; `AsyncPostgresSaver` with `durability="sync"`; `interrupt` with `Command(resume=)`; `get_stream_writer()` custom events, `stream_mode=["updates","custom"]` with `subgraphs=True`.

**Caveats to respect:**
- On resume, the node containing `interrupt()` **re-executes from its start**, so keep side effects out of that node.
- A checkpointer requires `thread_id`.
- Call `AsyncPostgresSaver.setup()` once at startup or migration.
- Verify the exact signatures against the installed langgraph version.

### C7. Models (free/local only)
- **One interface** in `integrations/llm_provider.py`: `get_chat_model(task)` uses LangChain `init_chat_model` with the provider from env (`LLM_PROVIDER=ollama|groq|gemini`), `.with_structured_output(PydanticModel)` and `.with_fallbacks([...])`. Timeouts and retries come from settings.
- **Per-task models (env-configurable):** `MODEL_EXTRACT`, `MODEL_JUDGE`, `EMBED_MODEL` (768-dim).
- **Bake-off candidates:** qwen3:4b, qwen3:8b, gemma (≈9B), llama3.1:8b, granite 8B, medgemma 4B, plus Groq free-tier models and the Gemini free-tier flash model. Verify on our own eval set.
- **Rule:** final defaults are chosen by `make eval-models` (criterion accuracy, NDCG@10, s/run) and recorded in `docs/decisions/0002-model-selection.md`.

### C8. Hosting evaluation (decide after local works)
| Platform | Free tier facts (2026) | Fit |
|---|---|---|
| **Vercel** Hobby | Free, non-commercial only, functions max 300 s, no persistent processes | ✅ Frontend. ❌ Worker, DB, Redis, Ollama |
| **Cloudflare** | Pages free; free DNS, SSL, WAF rules; Workers AI 10k neurons/day free | ✅ Frontend alternative and edge protection |
| **Render** | Free web service sleeps after 15 min; no free background worker; free Postgres deleted after 30 days | ⚠️ Only usable when paid |
| **Hostinger** | VPS KVM 2 (2 vCPU/8 GB) ~$9/mo intro; KVM 4 (16 GB) for local 8B models | ✅ Whole backend via Docker Compose |
| Others | Oracle Always Free (2 OCPU/12 GB); HF Spaces; Neon/Upstash free tiers (unverified) | Possible $0 pieces |

**Likely final setup:** Vercel (frontend) + one VPS (api + worker + Postgres + Redis), LLM via Groq/Gemini free tier, Cloudflare DNS/WAF in front. Re-verify prices at decision time.

### C9. Security
- **Auth:** argon2 password hashing, random session ID in an httpOnly, Secure, SameSite=Lax cookie (only its hash is stored), an `Origin` check on state-changing requests (CSRF), and a one-click seeded demo user.
- **Authorization:** every query is filtered by `user_id`, and other users' resources return 404.
- **Validation:** Pydantic models with max lengths (patient text ≤ 20k chars, ≤ 5 answers, enums); zod on the frontend.
- **Rate limiting:** Redis fixed window per IP and per user (global 60/min; `POST /runs` 5/min; auth 10/min), max 2 concurrent runs per user; 429 with `Retry-After`.
- **Secrets:** `pydantic-settings` reads env vars, `.env` is git-ignored, `.env.example` documents every variable, secrets are never logged.
- **Errors:** global handlers for `HTTPException`, `RequestValidationError`, domain `AppError(code, http_status, user_message)` and a catch-all returning `INTERNAL_ERROR` with no details; structlog JSON logs with request_id (shown to the user for support); httpx timeouts (connect 5 s, read 30 s) and tenacity retries with jitter; LLM fallback provider, else `LLM_UNAVAILABLE`.
- **Other:** CORS allow-list, security headers, Presidio redaction before any LLM call, `audit_events` for every decision, "Research tool, not medical advice" banner.

### C10. Frontend UX
**Routes:** `/login`, `/` (run history), `/new` (demo patient, paste a note, or form; profile preview), `/runs/:id`, `/evals`, `/about`.

**Run page:** step timeline with live progress and elapsed time; "Answer these questions" card when `awaiting_input`; tabs Likely / Possibly / Not eligible; trial cards (title, phase, distance, "8/10 met", badge); detail drawer with checklist and evidence highlighting; export to PDF (print CSS).

**States:** skeletons, empty states, toasts, inline retry, error boundary, offline/reconnecting banner, friendly copy for every error code. Responsive and accessible.

**Hooks:** `useRun(id)` (TanStack Query snapshot) and `useRunEvents(id)` (EventSource with auto-reconnect merging into the query cache). The API client sends the session cookie, redirects to login on 401, and maps the error envelope.

### C11. Data and evals
- **Synthea:** ~20 synthetic patients (oncology-heavy) converted to short notes + profiles in `data/synthea/`; hand-written "Maria".
- **Trial ingestion:** `make ingest` pulls recruiting trials (breast, lung, colorectal cancer, type 2 diabetes) from ClinicalTrials.gov API v2, upserts and embeds them.
- **Evals:** TREC Clinical Trials 2021/2022 topics and qrels; NDCG@10, P@10, eligible-vs-excluded accuracy; BM25 and embeddings-only baselines; criterion-level accuracy on ~100 hand-labeled criteria; seconds and tokens per run. Output to `evals/results/*.json`, `GET /evals/latest`, README table. `make eval-smoke` (5 topics, cached LLM responses) runs in CI.

### C12. DevOps
- **docker-compose:** `db` (pgvector/pgvector:pg16), `redis`, `api`, `worker`, `web`, optional `ollama` profile; healthchecks and named volumes.
- **Makefile:** `up, down, logs, migrate, seed, ingest, test, lint, typecheck, eval, eval-smoke, eval-models, e2e`.
- **CI (GitHub Actions):** ruff + mypy + pytest (with services), tsc + eslint + vitest, eval-smoke, Playwright e2e (optional).
- **README:** demo GIF, architecture and AI workflow diagrams, eval table, how to run, model choice, tradeoffs, "what I'd do differently", disclaimer.

---

## PART D: Milestones (each ends with passing tests and a commit)
1. **M0 Scaffold:** repo, compose, configs, error envelope, logging, health, CI, empty UI shell.
2. **M1 Durable-run backbone with a dummy 3-step graph:** auth, runs API, arq worker, AsyncPostgresSaver, run_events, SSE replay; refresh/reconnect, cancel, interrupt/resume, crash recovery; e2e test proving refresh doesn't restart.
3. **M2 Data:** ClinicalTrials.gov client (respx-mocked tests), ingestion, embeddings, Synthea demo patients, rule engine with unit tests.
4. **M3 Real graph:** all nodes, evaluate_trial subgraph, verifier, HITL loop, criteria cache, audit.
5. **M4 UI polish:** all pages and states, evidence highlighting, export.
6. **M5 Evals and model bake-off:** TREC harness, baselines, model comparison, ADR.
7. **M6 Hardening:** rate limits, security tests, load sanity check, README and GIF.
8. **M7 Hosting:** re-verify prices, deploy, domain and Cloudflare. Behind a proxy, configure Uvicorn's trusted proxy headers so rate limits see real client IPs.

## PART E: Verification checklist
- `make up`, `make test`, `make lint`, `make typecheck`, `make eval-smoke` pass; CI green.
- **Playwright:** (1) reload mid-run keeps the same run_id, no duplicate job, events continue from last seq; (2) close/reopen browser shows the run live; (3) answering HITL questions moves a trial from Possibly to Likely; (4) cancel works.
- **Crash test:** `docker compose kill worker` mid-run, then `start`: run resumes from its checkpoint.
- **Security tests:** another user's run → 404; rapid `POST /runs` → 429 + `Retry-After`; forced exception → `INTERNAL_ERROR` with no stack trace; oversized input → `VALIDATION_ERROR`.
- **Attribution check:** `git log --format='%an <%ae>' | sort -u` shows only Zeel.

## PART F: Learning plan

### F1. Rules
Concept before code; small steps (one file or function at a time, run it, show the result); Zeel writes some parts herself as exercises; 2–3 check questions after each lesson; plain language with a glossary; explain errors and how to debug them; each milestone ends with a recap, an explain-back, one interview Q&A and a commit with a clear message; keep `docs/LEARNING_NOTES.md` up to date; don't move on until comfortable.

### F2. Lesson 0: the big picture
The problem (A3); the pieces of a real app (frontend, API, database, worker, queue, AI workflow, LLM); Maria's journey through C1; why companies care (evals, reliability, security).

### F3. Lessons per milestone
| Milestone | Concepts first |
|---|---|
| **M0** | Git/GitHub; repo structure and layers; Docker (image, container, compose); env vars and secrets; linting, type checking, CI |
| **M1** | HTTP methods and status codes (202); sync vs async; background worker + queue; DB, ORM, migrations; authN vs authZ; SSE vs polling vs WebSockets; refresh-resume; LangGraph state, nodes, edges, checkpointer, thread_id, interrupt/resume |
| **M2** | ClinicalTrials.gov API; HTTP clients, timeouts, retries; synthetic data; embeddings and vector search vs keyword search; rule engine vs LLM |
| **M3** | Structured output; "unknown ≠ no"; conditional routing; `Send` map-reduce; subgraphs; retries in graphs; hallucinations and the verifier; HITL; caching; PII redaction |
| **M4** | React components/state; routing; TanStack Query; SSE in React; forms + zod; UX states; accessibility; Tailwind + shadcn |
| **M5** | Why evals; test sets, labels, baselines; NDCG@10 and P@10; fair model comparison; ADRs |
| **M6** | Rate limiting; validation; error envelopes; request-ID logging; OWASP basics; unit/integration/e2e tests |
| **M7** | Deployment; DNS and HTTPS; host tradeoffs; monitoring; README and demo GIF |

### F4. Glossary (define on first use)
API, endpoint, JSON, HTTP status code, async/await, queue, worker, Redis, Postgres, ORM, migration, Docker image/container, compose, env var, session, cookie, CSRF, JWT, hashing, CORS, rate limit, SSE, idempotency, LLM, prompt, token, embedding, vector DB, RAG, agent, LangGraph state/node/edge, checkpoint, interrupt, map-reduce, hallucination, eval, baseline, NDCG, PII, CI/CD, ADR.

### F5. Interview prep
2–3 Q&As per milestone in `LEARNING_NOTES.md`; at the end a 60-second pitch, a 5-minute architecture walkthrough, 3 resume bullets with real eval numbers, and a LinkedIn post draft.
