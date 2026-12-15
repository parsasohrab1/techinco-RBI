.PHONY: install download-data ingest seed run test maturity5 clean

install:
	pip install -r requirements.txt

download-data:
	python3 scripts/download_phmsa.py

ingest:
	python3 scripts/ingest_phmsa_incidents.py

seed:
	python3 seed.py

run:
	uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

test:
	python3 -m pytest

# One-command maturity level 5 evidence (download → ingest → study + lab → results.json)
maturity5: download-data ingest
	python3 -m validation.run_maturity5

clean:
	rm -f rbi.db && find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
