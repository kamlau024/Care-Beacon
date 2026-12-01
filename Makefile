# Care-Beacon Development Makefile
#
# Layout: two Vercel Services, `api/` (FastAPI, Python) and `web-client/`
# (Next.js). Local dev runs both behind the same route table via `vercel dev`.

PY := /opt/anaconda3/envs/care-beacon/bin/python

.PHONY: help setup env-activate test test-cov lint format dev deploy ingest qdrant-aliases qdrant-local migrate test-db clean-cache clean-logs clean-all check

help:  ## Show this help message
	@echo "Care-Beacon Development Commands:"
	@echo ""
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'

# Environment Setup
setup:  ## Run initial setup (create conda env and install dependencies)
	./setup.sh

env-activate:  ## Show command to activate conda environment
	@echo "Run: conda activate care-beacon"

# Testing
test:  ## Run all tests
	cd api && $(PY) -m pytest tests/ -v

test-cov:  ## Run tests with coverage report
	cd api && $(PY) -m pytest tests/ --cov=src --cov-report=html --cov-report=term

# Code Quality
lint:  ## Run code linting
	cd api && flake8 src/ tests/ && mypy src/

format:  ## Format code with black
	cd api && black src/ tests/

format-check:  ## Check code formatting without making changes
	cd api && black --check src/ tests/

# Local Development
dev:  ## Run both services locally via the Vercel route table
	vercel dev

# Production deploy
deploy:  ## Deploy to production from a clean main at origin/main, stamped v<version>.<latest merged PR#>
	@test "$$(git branch --show-current)" = main || (echo "make deploy runs from main"; exit 2)
	@test -z "$$(git status --porcelain)" || (echo "Uncommitted or untracked files would be uploaded; commit or remove them first"; exit 2)
	@git fetch -q origin main && test "$$(git rev-parse HEAD)" = "$$(git rev-parse origin/main)" || (echo "main is not at origin/main; run git pull first"; exit 2)
	@PR=$$(git log --first-parent --merges -1 --format=%s | sed -nE 's/^Merge pull request #([0-9]+).*/\1/p'); \
	test -n "$$PR" || (echo "No merged PR found on main"; exit 2); \
	echo "Deploying v$$(node -p 'require("./web-client/package.json").version').$$PR to production"; \
	vercel deploy --prod --yes --build-env CARE_BEACON_PR=$$PR

# Data Ingestion (local only)
ingest:  ## Build a NEW Qdrant collection: make ingest COLLECTION=care-beacon-medical-v2 [ARGS="--quantize"]
	@test -n "$(COLLECTION)" || (echo "Usage: make ingest COLLECTION=<new-collection> [ARGS=...]"; exit 2)
	cd api && $(PY) scripts/ingest.py --collection $(COLLECTION) $(ARGS)

qdrant-aliases:  ## Show Qdrant collections and which alias the app reads
	cd api && $(PY) scripts/qdrant_alias.py show

mcp-key:  ## Create a static /api/mcp key: make mcp-key NAME=claude-desktop-kam (prints the raw key once)
	@test -n "$(NAME)" || (echo "usage: make mcp-key NAME=<name>"; exit 2)
	cd api && $(PY) scripts/mcp_key.py $(NAME)

qdrant-local:  ## Start a local Qdrant (Docker, 127.0.0.1:6333, data in data/qdrant-local) for --target local
	@docker start care-beacon-qdrant 2>/dev/null || docker run -d --name care-beacon-qdrant \
		-p 127.0.0.1:6333:6333 -e QDRANT__SERVICE__API_KEY=local-dev-key \
		-v "$(CURDIR)/data/qdrant-local:/qdrant/storage" qdrant/qdrant:v1.16.3

# Postgres (Neon)
migrate:  ## Apply SQL migrations (uses DATABASE_URL_UNPOOLED, else DATABASE_URL)
	cd api && $(PY) scripts/migrate.py

test-db:  ## Run Postgres tests (TEST_DATABASE_URL must be an UNPOOLED URL, ideally a Neon test branch; isolated schema)
	cd api && $(PY) -m pytest tests/db -v

# Utilities
clean-cache:  ## Clear Python cache files
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	find . -type f -name "*.pyo" -delete
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true

clean-logs:  ## Clear log files
	rm -rf logs/*.log
	@echo "Log files cleared"

clean-all: clean-cache clean-logs  ## Clean everything
	@echo "All cleaned"

# Quick checks
check: test lint  ## Run tests and linting
	@echo "All checks passed!"
