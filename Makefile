.PHONY: install dev test docker-build docker-run lint clean

install:
	python -m pip install -U pip
	pip install -r requirements.txt

dev:
	uvicorn app.main:app --reload --port 8000

test:
	pytest

docker-build:
	docker build -t qgen-validator:latest .

docker-run:
	docker run --rm -p 8000:8000 --env-file .env qgen-validator:latest

clean:
	rm -rf .pytest_cache __pycache__ app/__pycache__ tests/__pycache__
