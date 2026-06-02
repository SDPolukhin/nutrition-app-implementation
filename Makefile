# Convenience targets for development and operator tasks.
# Thin wrapper over `docker compose`, `npm`, and the operator CLI.
# `make help` lists everything.

.DEFAULT_GOAL := help
SHELL := /bin/bash

FRONTEND_DIR := frontend
BACKEND_DIR  := backend
COMPOSE      := docker-compose.yml

FRONTEND_DEPS := $(FRONTEND_DIR)/node_modules
BACKEND_VENV  := $(BACKEND_DIR)/.venv

# ---------------------------------------------------------------------------
# Help
# ---------------------------------------------------------------------------

.PHONY: help
help:
	@echo "Usage: make <target>"
	@echo ""
	@echo "Development"
	@echo "  dev               Start backend stack (postgres + redis + app) in containers"
	@echo "  dev-frontend      Start Vite dev server on :5173 (auto-installs deps)"
	@echo "  dev-down          Stop the dev stack"
	@echo "  dev-logs          Tail logs from the app container"
	@echo "  codegen           Refresh frontend OpenAPI types from /openapi.json"
	@echo ""
	@echo "Operator"
	@echo "  admin-create EMAIL=...   Create an instance admin user (prompts for password)"
	@echo "  admin-promote EMAIL=...  Promote an existing user to instance admin"
	@echo "  admin-demote  EMAIL=...  Revoke instance-admin from a user"
	@echo "  admin-list               List all instance admins"
	@echo ""
	@echo "QA"
	@echo "  test              Backend unit pytest suite (requires 'make backend-venv' once)"
	@echo "  test-integration  Backend integration suite — HTTP-level tests against the dev compose"
	@echo "  test-all          Unit + integration in one go"
	@echo "  lint              Frontend ESLint + TypeScript build"
	@echo "  backend-venv      Create backend/.venv and install requirements-dev.txt"
	@echo ""
	@echo "Setup"
	@echo "  install           Install frontend deps (auto-runs from any target that needs them)"
	@echo "  clean             Remove frontend dist/ + node_modules and backend __pycache__"

# ---------------------------------------------------------------------------
# Setup (frontend deps auto-install whenever a dependent target runs)
# ---------------------------------------------------------------------------

# A node_modules directory that's older than package*.json is stale; this
# rule reruns npm install in that case.
$(FRONTEND_DEPS): $(FRONTEND_DIR)/package.json $(FRONTEND_DIR)/package-lock.json
	cd $(FRONTEND_DIR) && npm install
	@touch $@

.PHONY: install
install: $(FRONTEND_DEPS)

# ---------------------------------------------------------------------------
# Development
# ---------------------------------------------------------------------------

.PHONY: dev
dev:
	docker compose -f $(COMPOSE) up -d postgres redis app

.PHONY: dev-frontend
dev-frontend: $(FRONTEND_DEPS)
	cd $(FRONTEND_DIR) && npm run dev

.PHONY: dev-down
dev-down:
	docker compose -f $(COMPOSE) down

.PHONY: dev-logs
dev-logs:
	docker compose -f $(COMPOSE) logs -f app

.PHONY: codegen
codegen: $(FRONTEND_DEPS)
	cd $(FRONTEND_DIR) && npm run codegen

# ---------------------------------------------------------------------------
# Operator CLI passthroughs
# ---------------------------------------------------------------------------

# admin-* targets require EMAIL=user@example.com on the command line.
EMAIL ?=

define _require_email
	@test -n "$(EMAIL)" || { echo "Usage: make $@ EMAIL=you@example.com"; exit 1; }
endef

.PHONY: admin-create
admin-create:
	$(_require_email)
	docker compose -f $(COMPOSE) exec app python -m app.admin create-admin $(EMAIL)

.PHONY: admin-promote
admin-promote:
	$(_require_email)
	docker compose -f $(COMPOSE) exec app python -m app.admin promote $(EMAIL)

.PHONY: admin-demote
admin-demote:
	$(_require_email)
	docker compose -f $(COMPOSE) exec app python -m app.admin demote $(EMAIL)

.PHONY: admin-list
admin-list:
	docker compose -f $(COMPOSE) exec app python -m app.admin list-admins

# ---------------------------------------------------------------------------
# QA
# ---------------------------------------------------------------------------

# Backend venv is heavy (torch-cpu, sentence-transformers); we don't
# auto-create it from `make test` because a fresh install can take
# several minutes. Run `make backend-venv` explicitly the first time.
$(BACKEND_VENV): $(BACKEND_DIR)/requirements-dev.txt $(BACKEND_DIR)/requirements.txt
	cd $(BACKEND_DIR) && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt

.PHONY: backend-venv
backend-venv: $(BACKEND_VENV)

.PHONY: test
test:
	@test -x $(BACKEND_VENV)/bin/pytest || { \
		echo "Backend venv not found. Run: make backend-venv"; \
		exit 1; \
	}
	cd $(BACKEND_DIR) && .venv/bin/pytest -m "not integration" tests/unit

# Integration suite: HTTP-level tests that run the real FastAPI app
# against the running dev compose's postgres + redis. External services
# (LLM, OCR, OpenFoodFacts, Open Prices, sentence-transformers) are
# faked at the class level. A separate database `nutrition_test_db` is
# created and migrated on first run; truncated between tests.
.PHONY: test-integration
test-integration:
	@test -x $(BACKEND_VENV)/bin/pytest || { \
		echo "Backend venv not found. Run: make backend-venv"; \
		exit 1; \
	}
	@docker compose -f $(COMPOSE) ps postgres redis 2>/dev/null | grep -q "Up" \
		|| { echo "Dev stack not running. Run: make dev"; exit 1; }
	@bash scripts/ensure-test-db.sh
	cd $(BACKEND_DIR) && \
		TEST_DATABASE_URL=postgresql+psycopg://app_user:password@localhost:5432/nutrition_test_db \
		TEST_DATABASE_ADMIN_URL=postgresql+psycopg://nutrition_admin:password@localhost:5432/nutrition_test_db \
		TEST_REDIS_URL=redis://localhost:6379/15 \
		.venv/bin/pytest -m integration tests/integration

.PHONY: test-all
test-all: test test-integration

.PHONY: lint
lint: $(FRONTEND_DEPS)
	cd $(FRONTEND_DIR) && npm run lint
	cd $(FRONTEND_DIR) && npx tsc -b

# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------

.PHONY: clean
clean:
	rm -rf $(FRONTEND_DIR)/dist $(FRONTEND_DIR)/node_modules
	find $(BACKEND_DIR) -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true
	@echo "Removed frontend dist/, frontend node_modules, backend __pycache__/"
