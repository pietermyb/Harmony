.PHONY: help build up down restart logs \
       backend frontend db \
       test test-unit test-e2e \
       lint lint-backend lint-frontend format format-backend format-frontend \
       clean reset-db reindex shell-backend shell-db

# ── Defaults ──────────────────────────────────────────────
COMPOSE   := docker compose
VENV      := backend/.venv/bin
PYTHON    := $(VENV)/python
PIP       := $(VENV)/pip
BACKEND   := cd backend && .venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
FRONTEND  := cd frontend && npm run dev

# ── Help ──────────────────────────────────────────────────
help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

# ── Docker Compose (full stack) ──────────────────────────
build: ## Build all Docker containers
	$(COMPOSE) build

up: ## Start the full stack (db + backend + frontend)
	$(COMPOSE) up -d

up-build: ## Build and start the full stack
	$(COMPOSE) up -d --build

down: ## Stop all services
	$(COMPOSE) down

restart: ## Restart all services
	$(COMPOSE) restart

logs: ## Tail logs from all services
	$(COMPOSE) logs -f

logs-backend: ## Tail backend logs only
	$(COMPOSE) logs -f backend

logs-db: ## Tail database logs only
	$(COMPOSE) logs -f db

status: ## Show running containers
	$(COMPOSE) ps

# ── Run Individual Services (local dev) ──────────────────
db: ## Start only the database container
	$(COMPOSE) up -d db

backend: db ## Run the backend locally (requires DB running)
	DATABASE_URL=postgresql+asyncpg://vault:vault@localhost:$${POSTGRES_HOST_PORT:-5434}/knowledgevault \
	LOG_FORMAT=console \
	$(BACKEND)

frontend: ## Run the frontend dev server locally
	$(FRONTEND)

dev: db ## Run backend + frontend locally in parallel (DB in Docker)
	@echo "Starting backend and frontend..."
	@trap 'kill 0' EXIT; \
	DATABASE_URL=postgresql+asyncpg://vault:vault@localhost:$${POSTGRES_HOST_PORT:-5434}/knowledgevault \
	LOG_FORMAT=console \
	$(BACKEND) & \
	$(FRONTEND) & \
	wait

# ── Testing ──────────────────────────────────────────────
test: test-unit test-e2e ## Run all tests

test-unit: ## Run backend unit tests
	cd backend && .venv/bin/python -m pytest tests/ -v --tb=short -q

test-e2e: ## Run end-to-end tests (stack must be running)
	./scripts/test-e2e.sh

test-e2e-full: ## Start stack, run E2E tests, stop stack
	./scripts/test-e2e.sh --start

lint: lint-backend lint-frontend ## Run all linters

lint-backend: ## Lint backend (black --check + flake8)
	$(VENV)/black --check --diff backend/app/
	$(VENV)/flake8 --config backend/.flake8 backend/app/

lint-frontend: ## Lint frontend (ESLint)
	cd frontend && npm run lint

format: format-backend format-frontend ## Auto-format all code

format-backend: ## Format backend with black
	$(VENV)/black backend/app/

format-frontend: ## Fix frontend lint issues
	cd frontend && npm run lint:fix

# ── Utilities ────────────────────────────────────────────
install-backend: ## Install backend Python dependencies
	$(PIP) install -r backend/requirements.txt

install-frontend: ## Install frontend npm dependencies
	cd frontend && npm install

install: install-backend install-frontend ## Install all dependencies

reset-db: ## Reset the database (drops volume, restarts)
	./scripts/reset-db.sh

reindex: ## Trigger re-indexing for all vaults
	./scripts/reindex.sh

reindex-vault: ## Trigger re-indexing for a specific vault (usage: make reindex-vault VAULT=backbase-io)
	./scripts/reindex.sh $(VAULT)

clean: ## Remove Docker volumes and build artifacts
	$(COMPOSE) down -v --remove-orphans
	rm -rf frontend/dist frontend/node_modules/.vite
	find backend -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

shell-backend: ## Open a shell in the running backend container
	$(COMPOSE) exec backend bash

shell-db: ## Open a psql shell in the running database
	$(COMPOSE) exec db psql -U vault -d knowledgevault
