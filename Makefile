PY ?= python

.PHONY: install data sample db-up db-load sql-analysis ab-test export-dashboard dashboard test lint

install:   ## install dependencies and the package
	$(PY) -m pip install -r requirements.txt
	$(PY) -m pip install -e .

data:      ## generate synthetic data into data/raw
	$(PY) -m bankanalytics.generate_data --clients 40000

sample:    ## export a small sample into data/sample
	$(PY) -m bankanalytics.make_sample

db-up:     ## start PostgreSQL in Docker
	docker compose up -d

db-load:   ## load data into PostgreSQL: raw -> cleaning -> core -> checks
	$(PY) -m bankanalytics.load_postgres

sql-analysis:  ## stage 3: run SQL analysis, save results to reports/sql_results
	$(PY) -m bankanalytics.run_sql_analysis

ab-test:   ## stage 6: A/B test statistics, results in reports/ab_test
	$(PY) -m bankanalytics.ab_test

export-dashboard:  ## stage 7: export dashboard data to dashboard/data
	$(PY) -m bankanalytics.export_dashboard_data

dashboard: ## stage 7: run the Streamlit app
	$(PY) -m streamlit run dashboard/app.py

test:
	$(PY) -m pytest -q

lint:
	$(PY) -m ruff check src tests dashboard
