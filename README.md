# Nifty 100 Financial Intelligence Platform

A production-grade financial analytics platform covering 92 Nifty-100 companies across
11 modules: ETL, a 50+ KPI ratio engine, investment screener, peer comparison,
valuation, cash-flow intelligence, an interactive dashboard, PDF reporting,
NLP-based qualitative analysis, statistical clustering and a REST API.

## Architecture

Seven layers: Raw Ingestion -> ETL / Normalisation -> Persistent Storage (SQLite) ->
Analytics Engine -> Intelligence Layer -> Reporting -> Dashboard / API.

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (source .venv/bin/activate on *nix)
pip install -r requirements.txt

python -m src.etl.loader          # build data/nifty100.db (12 source files)
python -m src.analytics.ratios    # populate the financial_ratios KPI table
```

Or use the Makefile:

| Target            | Purpose                                                  |
|-------------------|----------------------------------------------------------|
| `make load`       | Run the ETL and build `data/nifty100.db`.                |
| `make ratios`     | Run the Financial Ratio Engine.                          |
| `make report`     | Generate 92 tearsheets + sector + portfolio + screener PDFs. |
| `make docs`       | Generate `docs/analyst_guide.pdf` and `docs/acceptance_checklist.pdf`. |
| `make dashboard`  | Start the Streamlit dashboard (port 8501).               |
| `make api`        | Start the FastAPI server (port 8000).                    |
| `make clean`      | Remove `__pycache__` and compiled caches (keeps the DB). |

## Layout

```
config/       screener_config.yaml, logging_config.yaml, .env.template
data/         nifty100.db + source Excel files (raw/ = core, supporting/ = supplementary)
src/etl/      loader.py, validator.py, normaliser.py, schema.sql
src/analytics/ ratios.py, cagr.py, cashflow_kpis.py, valuation.py,
               cashflow_intelligence.py, clustering.py, peer.py, screener/engine.py
src/nlp/      parser.py, pros_cons_generator.py
src/dashboard/ app.py + pages/ (8 screens)
src/api/      main.py + routers/ (16 endpoints)
src/reports/  tearsheet.py, sector_report.py, portfolio_report.py, screener_report.py,
               analyst_guide.py, acceptance_checklist.py
reports/      tearsheets/, sector/, portfolio/, radar_charts/
output/       screener_output.xlsx, peer_comparison.xlsx, valuation_summary.xlsx,
              cashflow_intelligence.xlsx, cluster_labels.csv, portfolio_stats.csv, ...
docs/         openapi.json, dashboard_guide.md, analyst_guide.pdf,
              acceptance_checklist.pdf, Nifty100_Project_Document_FINAL.pdf
```

## Environment variables

Copy `config/.env.template` to `.env` and set `DB_PATH`, `PORT`, `LOG_LEVEL` and
`SIMULATED_DATA_FLAG`.

## Notes on data

The dataset covers 92 of the Nifty-100 constituents. Source files carry mixed year
labels (`Mar-23`, `FY24`, `Dec 2012`); these are normalised to `YYYY-MM`. Sixteen
data-quality rules are applied at load time and violations are written to
`output/validation_failures.csv`. Where sector labels were missing or trailing
partial periods (e.g. `2024-09`) carry no earnings data, downstream modules select the
latest *complete* reporting period per company.
