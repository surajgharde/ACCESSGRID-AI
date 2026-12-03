.PHONY: dev down seed backend-tests frontend-tests frontend-build client-build expo-check migrate demo-graph benchmark gcp-validate gcp-plan docker-deploy docker-validate docker-down cloudrun-validate cloudrun-build

dev:
	./scripts/dev.sh

down:
	docker compose down

seed:
	./scripts/seed.sh

migrate:
	cd backend && .venv/bin/alembic upgrade head

backend-tests:
	./scripts/test-backend.sh

frontend-tests:
	cd client && pnpm test

client-build:
	cd client && pnpm build

expo-check:
	cd client/expo && npx tsc --noEmit && npx expo-doctor

frontend-build:
	cd client && pnpm build

demo-graph:
	cd backend && .venv/bin/python ../scripts/load_demo_graph.py

benchmark:
	backend/.venv/bin/python scripts/benchmark_repair_optimizer.py

gcp-validate:
	./deploy/gcp/validate.sh

gcp-plan:
	cd infrastructure/gcp && terraform init -input=false && terraform plan

docker-deploy:
	./deploy/docker/deploy.sh

docker-validate:
	./deploy/docker/validate.sh

docker-down:
	cd deploy/docker && docker compose down

cloudrun-validate:
	./deploy/cloudrun/validate.sh

cloudrun-build:
	docker build -f Dockerfile . -t accessgrid-cloudrun:local
