.PHONY: setup quickstart quickstart-demo demo promo-video readme-gif run-backend run-worker run-beat run-frontend test test-backend test-e2e lint security-scan clean sync-docs verify bootstrap-demo reset-demo simulate-gws-joiner simulate-gws-leaver

quickstart:
	@bash scripts/deploy/quickstart.sh

quickstart-demo:
	@bash scripts/deploy/quickstart.sh --demo

demo: quickstart-demo

setup:
	@echo "Setting up development environment..."
	@bash scripts/dev/setup_dev.sh

sync-docs:
	@echo "Validating OpenAPI 3.0 Schema & CLI Descriptors..."
	@source backend/venv/bin/activate && ([ ! -f AGENT_CONTEXT.md ] || python scripts/ci/generate_agent_context.py)
	@source backend/venv/bin/activate && pytest backend/tests/integration/test_docs_sync.py

verify: test-backend lint sync-docs
	@echo "Project verification complete. All tests, lint checks, and descriptors passed."

bootstrap-demo:
	@echo "Bootstrapping realistic enterprise demo environment..."
	@source backend/venv/bin/activate && python scripts/demo/bootstrap_demo.py

reset-demo:
	@echo "Resetting demo database to a clean 'Pre-Demo' state..."
	@source backend/venv/bin/activate && cd backend && python manage.py flush --no-input
	@source backend/venv/bin/activate && python scripts/demo/bootstrap_demo.py

simulate-gws-joiner:
	@echo "Simulating signed Google Workspace CREATE_USER webhook (Joiner Provisioning)..."
	@source backend/venv/bin/activate && python scripts/demo/simulate_gws_webhook.py --event CREATE_USER --email maya.patel@steekasecurity.demo --name "Maya Patel" --department Engineering --title "Senior Security Engineer"

simulate-gws-leaver:
	@echo "Simulating signed Google Workspace SUSPEND_USER webhook (Leaver Deprovisioning)..."
	@source backend/venv/bin/activate && python scripts/demo/simulate_gws_webhook.py --event SUSPEND_USER --email jordan.lee@steekasecurity.demo --name "Jordan Lee" --department Engineering --title "Staff Platform Engineer"

run-backend:
	@echo "Starting backend server..."
	@source backend/venv/bin/activate && python backend/manage.py runserver 0.0.0.0:8000

run-worker:
	@echo "Starting Celery worker..."
	@source backend/venv/bin/activate && cd backend && celery -A config worker -l info

run-beat:
	@echo "Starting Celery beat scheduler..."
	@source backend/venv/bin/activate && cd backend && celery -A config beat -l info

run-frontend:
	@echo "Starting frontend server..."
	@cd frontend && npm run dev

test: test-backend

test-backend:
	@echo "Running backend & CLI tests..."
	@source backend/venv/bin/activate && pytest

test-e2e:
	@echo "Running full Analyst & Administrator E2E suites (Backend + CLI + Vitest + Playwright)..."
	@bash scripts/e2e/run_all_e2e_suites.sh

promo-video:
	@echo "Generating 1080p Promotional & Live Product Demo Video..."
	@docker compose exec -T backend python manage.py bootstrap_demo
	@cd frontend && node scripts/generate_promo_video.mjs

readme-gif:
	@echo "Generating crisp looping walkthrough GIF for README.md..."
	@docker compose exec -T backend python manage.py bootstrap_demo
	@cd frontend && node scripts/generate_readme_gif.mjs

lint:
	@echo "Running Ruff linter on backend & packages..."
	@source backend/venv/bin/activate && ruff check backend/apps backend/config packages/cli/ohlad packages/mcp-server/ohlad_mcp --select F821,E9,F63,F7

security-scan:
	@bash scripts/ci/security_scan.sh

clean:
	@echo "Cleaning up..."
	@rm -rf backend/venv
	@rm -rf frontend/node_modules
	@find . -type f -name '*.pyc' -delete
	@find . -type d -name '__pycache__' -delete
