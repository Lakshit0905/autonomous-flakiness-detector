.PHONY: install dev test lint demo api dashboard up down seed analyze

install:
	pip install -r requirements.txt

dev:
	pip install -r requirements-dev.txt
	pre-commit install

test:
	AFD_DATABASE_URL=sqlite:///./test_afd.db AFD_SLACK_ENABLED=false pytest \
	  --cov=app --cov=analyzer --cov=collector --cov=quarantine --cov=alerts

lint:
	ruff check .

seed:
	python -m scripts.generate_sample_data --tests 1000 --months 6

analyze:
	python -m scripts.run_analysis --no-notify

api:
	uvicorn app.main:app --reload

dashboard:
	streamlit run dashboard/app.py

up:
	docker compose up --build

down:
	docker compose down -v

demo: seed analyze
	@echo "Demo data generated and analyzed. Start the dashboard with 'make dashboard'."
