include tests/.env
export

IMAGE_NAME = my-postgres-test
CONTAINER_NAME = postgres_test_container
BROWSER		  ?= python -m http.server -d

.PHONY: help
help:
	echo "init: install poetry and activate venv"
	echo "lint: run flake8"
	echo "test: run pytests"
	echo "docs: run Sphinx"
	echo "db-build: build postgres image"
	echo "db-run: run postgres container"
	echo "db-clean: stop and remove container and image"
	echo "all-test: start local test"

.PHONY: lint
lint:
	poetry run flake8 .

.PHONY: init
init:
	poetry shell
	poetry install
	poetry run pre-commit install

.PHONY: test
test:
	echo "running tests"
	poetry run pytest -v tests/unit
	poetry run pytest -v tests/api/test_plans.py
# 	poetry run pytest -v tests/api
.PHONY: load-test
load-test:
	echo "running load test"
	@cd tests/load && poetry run python3 script_schedule.py

.PHONY: docs
docs:
	$(MAKE) -C docs clean
	$(MAKE) -C docs html
	$(BROWSER) docs/build/html

# Database commands
.PHONY: db-build
db-build:
	docker build \
		--build-arg DB_NAME=$${DB_NAME} \
		--build-arg DB_USER=$${DB_USER} \
		--build-arg DB_PASSWORD=$${DB_PASSWORD} \
		-t $(IMAGE_NAME) tests/

.PHONY: db-run
db-run:
	docker run -d \
		-p 5432:5432 \
		--env POSTGRES_PASSWORD=$${DB_PASSWORD} \
		--env POSTGRES_USER=$${DB_USER} \
		--env POSTGRES_DB=$${DB_NAME} \
		--env-file tests/.env \
		--name $(CONTAINER_NAME) \
		$(IMAGE_NAME)
	sleep 5

.PHONY: db-fill
db-fill:
	poetry run python3 fill_db.py update_migrations
	poetry run python3 fill_db.py fill_workshops
	poetry run python3 fill_db.py fill_deviation_domains
	poetry run python3 fill_db.py create_admin
	poetry run python3 fill_db.py fill_pallet_check_types

.PHONY: db-clean
db-clean:
	poetry run python3 fill_db.py clean

.PHONY: db-delete
db-delete:
	docker rm -f $(CONTAINER_NAME) || true

.PHONY: test-local
test-local: db-delete db-run minio-delete minio-run test

# MinIO commands
MINIO_CONTAINER_NAME = minio_dev_container
MINIO_IMAGE_NAME = minio/minio
MINIO_PORT = 9000
MINIO_CONSOLE_PORT = 9001

.PHONY: minio-run
minio-run:
	docker run -d \
		-p $(MINIO_PORT):9000 \
		-p $(MINIO_CONSOLE_PORT):9001 \
		--name $(MINIO_CONTAINER_NAME) \
		--env POSTGRES_USER=$${DB_USER} \
		--env MINIO_ACCESS_KEY=$${MINIO_ACCESS_KEY} \
		--env MINIO_SECRET_KEY=$${MINIO_SECRET_KEY} \
		--env-file tests/.env \
		$(MINIO_IMAGE_NAME) server /data --console-address ":9001"
	sleep 2
	@echo "MinIO запущен и доступен по адресу ${MINIO_ENDPOINT:-$(MINIO_CONTAINER_NAME):$(MINIO_PORT)}"
	@echo "Консоль MinIO доступна по адресу localhost:$(MINIO_CONSOLE_PORT)"

.PHONY: minio-init
minio-init:
	docker exec -it $(MINIO_CONTAINER_NAME) mkdir -p /data/reports
	@echo "Бакет 'reports' создан"
	docker exec -it $(MINIO_CONTAINER_NAME) mkdir -p /data/deviation-photo
	@echo "Бакет 'deviation-photo' создан"
	docker exec -it $(MINIO_CONTAINER_NAME) mkdir -p /data/quantity-control
	@echo "Бакет 'quantity-control' создан"

.PHONY: minio-delete
minio-delete:
	docker rm -f $(MINIO_CONTAINER_NAME) || true


.PHONY: coverage-local
coverage-local: db-delete db-run minio-delete minio-run
	@echo "Запускаем unit-тесты…"
	poetry run pytest \
		--cov=src \
		--cov-report=term-missing \
		tests/unit
	@echo "Добавляем api-тесты в покрытие…"
	poetry run pytest \
		--cov=src \
		--cov-append \
		--cov-report=term-missing \
		--cov-report=html \
		tests/api
	@echo "HTML-отчёт в htmlcov/ готов"
	$(MAKE) db-clean minio-delete