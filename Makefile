PY ?= python

.PHONY: install data sample test lint all

install:          ## установить зависимости и пакет в режиме разработки
	$(PY) -m pip install -r requirements.txt
	$(PY) -m pip install -e .

data:             ## сгенерировать синтетические данные в data/raw
	$(PY) -m bankanalytics.generate_data --clients 40000

sample:           ## выгрузить небольшую выборку в data/sample (CSV для просмотра на GitHub)
	$(PY) -m bankanalytics.make_sample

test:             ## запустить тесты
	$(PY) -m pytest -q

lint:
	$(PY) -m ruff check src tests

all: data sample test
