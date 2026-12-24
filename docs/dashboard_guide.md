# Dashboard Guide

Navigation guide for the Nifty-100 Streamlit dashboard (Module 5).

## Launching

```
make dashboard
```

Then open http://localhost:8501. The app entry point is `src/dashboard/app.py`;
the eight screens below are reachable from the left navigation pane.

## Screens

| # | Screen | File | Purpose | Export |
|---|--------|------|---------|--------|
| 5.1 | Home / Overview | `app.py` | Portfolio KPIs, market-health banner, sector donut, average ROE by sector | - |
| 5.2 | Company Profile | `pages/01_profile.py` | Full P&L, balance-sheet and cash-flow history plus KPI trend for one ticker | Tearsheet PDF |
| 5.3 | Financial Screener | `pages/02_screener.py` | Ten metric sliders and preset screeners over the latest ratios | CSV / Excel |
| 5.4 | Peer Comparison | `pages/03_peer.py` | Percentile ranking against a peer group with a radar overlay | PNG / Excel |
| 5.5 | Trend Analysis | `pages/04_trend.py` | Multi-metric time-series overlay (up to three metrics) | CSV |
| 5.6 | Sector Analysis | `pages/05_sector.py` | Sector bubble chart and KPI table | PNG |
| 5.7 | Capital Allocation | `pages/06_capital.py` | CFO/CFI/CFF pattern map by year | CSV |
| 5.8 | Annual Reports | `pages/07_reports.py` | Annual-report link and availability status per company-year | - |

## Typical workflow

1. Start on **Home** to read the market-health banner and sector composition.
2. Use **Financial Screener** to shortlist candidates, then export the CSV.
3. Open **Company Profile** for a full statement history and download the tearsheet.
4. Compare the shortlist on **Peer Comparison** and **Trend Analysis**.
5. Use **Sector Analysis** and **Capital Allocation** to validate context.
6. Open **Annual Reports** to jump to the source filing.

## Screener notes

- Choose a preset from the sidebar, or move the metric sliders to build a custom screen.
- Reproduce the quality screen with ROE > 15 and D/E < 1.0.
- Click **Download CSV** in the results area to export the filtered table.

## Troubleshooting

| Symptom | Resolution |
|---------|------------|
| No data shown | Populate `data/nifty100.db` (`make load`) before launching. |
| A KPI reads `n/a` | The denominator was zero or history was too short; check the edge-case flag. |
| Screener returns nothing | Loosen the metric sliders or pick a different preset. |
| Charts look empty | Confirm the company has rows in `profitandloss` / `cashflow`. |

See `docs/analyst_guide.pdf` for the full KPI reference, screener detail and the REST API.
