# TrialMatch

[![CI](https://github.com/zeelthakkar02/TrialMatch/actions/workflows/ci.yml/badge.svg)](https://github.com/zeelthakkar02/TrialMatch/actions/workflows/ci.yml)

Every clinical trial has 10–40 rules about who can join, and doctors don't have time to check thousands of trials. TrialMatch will compare a patient's notes with those rules and show which are met, not met or unknown, with a quote from the notes as evidence.

> A research tool, not medical advice. Use invented patients only.

## Status

In development. The base works, and you can search real recruiting trials. **Checking a patient against each trial's rules isn't built yet**: test runs go through timed placeholder steps and one example question.

| Part | State |
|---|---|
| Accounts and login | Working |
| Background runs that survive a crashed worker | Working |
| Live progress that survives a page refresh | Working |
| Pausing a run to ask a question, and cancelling it | Working |
| Searching recruiting trials on ClinicalTrials.gov by condition, age, sex and distance | Working |
| Reading a trial's rules, sites and contacts | Working |
| Reading patient notes and checking trial rules | Planned |
| Measuring accuracy | Planned |

## How it works

```mermaid
flowchart LR
    B[React website] -- start a run --> A[FastAPI]
    A -- job --> R[(Redis)]
    R --> W[Worker<br/>LangGraph steps]
    W -- progress and checkpoints --> P[(Postgres)]
    P --> A
    A -- live progress, SSE --> B
```

- **The API never does slow work.** It saves the run, queues a job and answers at once. A separate worker does the rest.
- **Refreshing the page reconnects, it never restarts.** Every progress event is saved in Postgres, so the page can catch up on what it missed.
- **Crashes don't lose work.** LangGraph saves a checkpoint after each step. A worker shows it is alive every 10 seconds. After 60 seconds of silence another worker takes the run over and continues from the checkpoint. A run that can't get past a step in 5 attempts is marked as failed.
- **Only one worker can change a run.** Each attempt holds a lease in Postgres. A worker that lost it, because the run was cancelled or taken over, can't write to the run any more.
- **A paused run costs nothing.** While it waits for an answer, no worker holds it.
- **Searches stay private and fast.** What a patient searches for is never put in our addresses or logs. Answers from ClinicalTrials.gov are kept for 10 minutes, because all users share its request limit.
- **Login uses session cookies, not JWT.** [Here is why](docs/decisions/0001-session-cookies.md).

## Run it

You need Docker, [uv](https://docs.astral.sh/uv/) and Node 22.12 or newer.

1. Copy the settings, then choose a `POSTGRES_PASSWORD` in `.env` (letters and numbers only):

   ```bash
   cp .env.example .env
   ```

2. Start the database, Redis, API and worker:

   ```bash
   make up
   ```

3. Install and start the website, then open http://localhost:5173:

   ```bash
   cd frontend && npm ci && cd .. && make web
   ```

`make down` stops everything and keeps your data.

## Check your changes

CI runs these on every push. The tests need `make up` first.

```bash
make lint typecheck test
```

The browser tests need Chromium once (`cd frontend && npx playwright install chromium`):

```bash
make e2e
```

## Where things are

| Folder | What is in it |
|---|---|
| `backend/app/api` | Routes |
| `backend/app/services` | The rules behind the routes |
| `backend/app/integrations` | Outside services, such as ClinicalTrials.gov |
| `backend/app/workers` | Background jobs |
| `backend/app/ai` | The LangGraph workflow |
| `frontend/src` | The website |
| `frontend/e2e` | Browser tests |
| `docs` | [Project plan](docs/PROJECT_PLAN.md), [learning notes](docs/LEARNING_NOTES.md) and decisions |

## License

[MIT](LICENSE)
