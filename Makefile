# Nifty 100 Financial Intelligence Platform — task runner.
# Windows: run via `make <target>` if GNU make is available, otherwise run the
# underlying python commands directly.

PYTHON := .venv/Scripts/python.exe
ifeq ($(OS),)
	PYTHON := python
endif

.PHONY: help load ratios screener peer valuation cashflow nlp cluster report docs api dashboard clean

help:
	@echo "make load | ratios | screener | peer | valuation | cashflow | nlp | cluster"
	@echo "make report | docs | api | dashboard | clean"

load:
	$(PYTHON) -m src.etl.loader

ratios:
	$(PYTHON) -m src.analytics.ratios

screener:
	$(PYTHON) -m src.analytics.screener.engine

peer:
	$(PYTHON) -m src.analytics.peer

valuation:
	$(PYTHON) -m src.analytics.valuation

cashflow:
	$(PYTHON) -m src.analytics.cashflow_intelligence

nlp:
	$(PYTHON) -m src.nlp.parser
	$(PYTHON) -m src.nlp.pros_cons_generator

cluster:
	$(PYTHON) -m src.analytics.clustering

report:
	$(PYTHON) -m src.reports.tearsheet
	$(PYTHON) -m src.reports.sector_report
	$(PYTHON) -m src.reports.portfolio_report
	$(PYTHON) -m src.reports.screener_report

docs:
	$(PYTHON) -m src.reports.analyst_guide
	$(PYTHON) -m src.reports.acceptance_checklist

api:
	$(PYTHON) -m uvicorn src.api.main:app --port 8000

dashboard:
	$(PYTHON) -m streamlit run src/dashboard/app.py --server.port 8501

clean:
	-$(PYTHON) -c "import pathlib, shutil; [shutil.rmtree(p, ignore_errors=True) for p in pathlib.Path('.').rglob('__pycache__')]"
	-$(PYTHON) -c "import pathlib; [p.unlink() for p in pathlib.Path('.').rglob('*.pyc')]"
