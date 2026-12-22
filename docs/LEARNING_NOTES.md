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
