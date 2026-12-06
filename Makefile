PY ?= python

.PHONY: install data sample db-up db-load test lint

install:   ## установить зависимости и пакет
	$(PY) -m pip install -r requirements.txt
	$(PY) -m pip install -e .

data:      ## сгенерировать синтетические данные в data/raw
	$(PY) -m bankanalytics.generate_data --clients 40000

sample:    ## выгрузить небольшую выборку в data/sample
	$(PY) -m bankanalytics.make_sample

db-up:     ## запустить PostgreSQL в Docker
	docker compose up -d

db-load:   ## загрузить данные в PostgreSQL: raw → очистка → core → проверки
	$(PY) -m bankanalytics.load_postgres

test:
	$(PY) -m pytest -q

lint:
	$(PY) -m ruff check src tests
