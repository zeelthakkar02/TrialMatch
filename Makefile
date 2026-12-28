.PHONY: up down logs migrate migration web test e2e lint typecheck

# Reads POSTGRES_PASSWORD. Exported below rather than written in commands, so it is never printed.
-include .env
DB_URL = postgresql+asyncpg://trialmatch:$(POSTGRES_PASSWORD)@127.0.0.1:5442/trialmatch
migrate migration: export DATABASE_URL = $(DB_URL)
test: export TEST_ADMIN_DATABASE_URL = $(DB_URL)

up:         ## Build and start everything, wait until healthy, update the tables
	docker compose up --build --detach --wait
	$(MAKE) migrate

down:       ## Stop everything (data is kept)
	docker compose down

logs:
	docker compose logs --follow

migrate:    ## Apply new migrations to the local database
	cd backend && uv run alembic upgrade head

migration:  ## Create a migration from model changes: make migration name="add runs table"
	cd backend && uv run alembic revision --autogenerate -m "$(name)"
	cd backend && uv run ruff format -q migrations

web:        ## Start the website at http://localhost:5173 (needs `make up` first)
	cd frontend && npm run dev

test:       ## Needs `make up` first
	cd backend && uv run pytest
	cd frontend && npm test

e2e:        ## Browser tests. Need `make up` first, and once: cd frontend && npx playwright install chromium
	cd frontend && npm run e2e

lint:
	cd backend && uv run ruff check . && uv run ruff format --check .
	cd frontend && npm run lint

typecheck:
	cd backend && uv run mypy app tests
	cd frontend && npm run typecheck
