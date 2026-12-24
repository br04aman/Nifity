"""Rule-based pros/cons generator (Module 9).

Applies a transparent rule engine to the latest financial-ratios row of every
company (with a multi-year view for persistence checks) to emit human-readable
pros and cons. A relative-ranking fallback guarantees that every company ends
up with at least one pro and one con. Each text receives a sentiment polarity
score (NLTK VADER when available, otherwise a keyword lexicon).
"""

from __future__ import annotations

import re
from typing import Callable, Optional

import pandas as pd

from src import common

logger = common.get_logger(__name__)

# Columns pulled from financial_ratios for the rule engine.
RATIO_COLUMNS = [
    "return_on_equity_pct", "return_on_capital_employed_pct", "debt_to_equity",
    "interest_coverage", "free_cash_flow_cr", "cfo_pat_ratio", "revenue_cagr_5yr",
    "pat_cagr_5yr", "revenue_cagr_10yr", "operating_profit_margin_pct",
    "net_profit_margin_pct", "net_profit", "dividend_payout_ratio_pct", "sales",
]

# Short keys used inside each company context.
METRIC_KEYS = {
    "roe": "return_on_equity_pct",
    "roce": "return_on_capital_employed_pct",
    "de": "debt_to_equity",
    "icr": "interest_coverage",
    "fcf": "free_cash_flow_cr",
    "cfo_pat": "cfo_pat_ratio",
    "r5": "revenue_cagr_5yr",
    "p5": "pat_cagr_5yr",
    "r10": "revenue_cagr_10yr",
    "opm": "operating_profit_margin_pct",
    "npm": "net_profit_margin_pct",
    "np": "net_profit",
    "dp": "dividend_payout_ratio_pct",
    "sales": "sales",
}

# (context key, human label) used by the relative-ranking fallback.
FALLBACK_METRICS: list[tuple[str, str]] = [
    ("roe", "return on equity"),
    ("roce", "return on capital employed"),
    ("r5", "5-year revenue CAGR"),
    ("p5", "5-year PAT CAGR"),
    ("npm", "net profit margin"),
    ("opm", "operating profit margin"),
]

FINANCIALS_SECTOR = "financials"

# ---------------------------------------------------------------------------
# Sentiment
# ---------------------------------------------------------------------------
try:  # pragma: no cover - depends on optional NLTK VADER data being present
    from nltk.sentiment.vader import SentimentIntensityAnalyzer

    _VADER: Optional[SentimentIntensityAnalyzer] = SentimentIntensityAnalyzer()
except Exception:  # nltk or its lexicon absent -> keyword fallback
    _VADER = None

_POS_WORDS = {
    "strong", "healthy", "growth", "grow", "high", "above", "good", "efficient",
    "robust", "leadership", "expanding", "comfortably", "resilient", "quality",
    "strength", "outperform", "debt free", "positive", "consistent",
}
_NEG_WORDS = {
    "weak", "weakness", "decline", "declining", "low", "below", "loss", "negative",
    "risk", "pressure", "poor", "trails", "shortfall", "deterior", "soft",
    "stressed", "constrained", "accrual", "overvalued",
}


def _keyword_sentiment(text: str) -> float:
    """Return a lexicon polarity score in [-1, 1] from keyword counts."""
    low = text.lower()
    pos = sum(1 for word in _POS_WORDS if word in low)
    neg = sum(1 for word in _NEG_WORDS if word in low)
    total = pos + neg
    if total == 0:
        return 0.0
    return max(-1.0, min(1.0, (pos - neg) / total))


def _sentiment(text: str) -> float:
    """Return a VADER compound score when available, else a keyword score."""
    if _VADER is not None:
        try:
            return float(_VADER.polarity_scores(text)["compound"])
        except Exception:  # pragma: no cover - defensive
            pass
    return _keyword_sentiment(text)


# ---------------------------------------------------------------------------
# Context helpers
# ---------------------------------------------------------------------------
def _ok(value: object) -> bool:
    """Return True when ``value`` is a usable, non-NaN number."""
    return value is not None and pd.notna(value)


def _conf_up(value: float, threshold: float, scale: float) -> float:
    """Confidence for a metric that exceeds a threshold (higher is stronger)."""
    return float(min(100.0, max(60.0, 60.0 + (value - threshold) * scale)))


def _conf_down(value: float, threshold: float, scale: float) -> float:
    """Confidence for a metric that undershoots a threshold (lower is weaker)."""
    return float(min(100.0, max(60.0, 60.0 + (threshold - value) * scale)))


# ---------------------------------------------------------------------------
# Rule engine - each rule returns (rule_id, confidence, text) or None.
# ---------------------------------------------------------------------------
Rule = Callable[[dict], Optional[tuple[str, float, str]]]


def _pro_roe(ctx: dict) -> Optional[tuple[str, float, str]]:
    """ROE above 20%."""
    v = ctx["roe"]
    if _ok(v) and v > 20:
        return ("P01", _conf_up(v, 20, 1.5),
                f"Return on equity of {v:.1f}% signals strong shareholder returns, "
                "comfortably above the 20% benchmark.")
    return None


def _pro_roce(ctx: dict) -> Optional[tuple[str, float, str]]:
    """ROCE above 20%."""
    v = ctx["roce"]
    if _ok(v) and v > 20:
        return ("P02", _conf_up(v, 20, 1.5),
                f"Return on capital employed of {v:.1f}% shows efficient use of capital, "
                "above the 20% threshold.")
    return None


def _pro_debt_free(ctx: dict) -> Optional[tuple[str, float, str]]:
    """Debt-to-equity equal to zero."""
    v = ctx["de"]
    if _ok(v) and v == 0:
        return ("P03", 92.0, "The company is virtually debt free (debt-to-equity of 0), "
                "reducing financial risk.")
    return None


def _pro_fcf_persistent(ctx: dict) -> Optional[tuple[str, float, str]]:
    """Positive free cash flow for at least five consecutive years."""
    fcf = ctx["fcf_history"]
    if len(fcf) >= 5 and all(x > 0 for x in fcf[-5:]):
        avg = sum(fcf[-5:]) / 5
        conf = _conf_up(avg, 0, 0.01) if avg else 80.0
        return ("P04", conf, "Free cash flow has stayed positive for at least the last "
                "five consecutive years, indicating self-funding operations.")
    return None


def _pro_revenue_cagr_5(ctx: dict) -> Optional[tuple[str, float, str]]:
    """5-year revenue CAGR above 15%."""
    v = ctx["r5"]
    if _ok(v) and v > 15:
        return ("P05", _conf_up(v, 15, 1.5),
                f"Revenue has grown at a {v:.1f}% CAGR over the last five years, "
                "outpacing nominal economic growth.")
    return None


def _pro_pat_cagr_5(ctx: dict) -> Optional[tuple[str, float, str]]:
    """5-year PAT CAGR above 15%."""
    v = ctx["p5"]
    if _ok(v) and v > 15:
        return ("P06", _conf_up(v, 15, 1.5),
                f"Profit after tax has compounded at {v:.1f}% over five years, "
                "reflecting strong earnings momentum.")
    return None


def _pro_npm(ctx: dict) -> Optional[tuple[str, float, str]]:
    """Net profit margin above 15%."""
    v = ctx["npm"]
    if _ok(v) and v > 15:
        return ("P07", _conf_up(v, 15, 2.0),
                f"Net profit margin of {v:.1f}% indicates a high-quality, "
                "profitable business model.")
    return None


def _pro_opm(ctx: dict) -> Optional[tuple[str, float, str]]:
    """Operating profit margin above 20%."""
    v = ctx["opm"]
    if _ok(v) and v > 20:
        return ("P08", _conf_up(v, 20, 1.5),
                f"Operating profit margin of {v:.1f}% points to strong pricing power "
                "and cost efficiency.")
    return None


def _pro_cfo_pat(ctx: dict) -> Optional[tuple[str, float, str]]:
    """CFO/PAT above 1 (high-quality earnings)."""
    v = ctx["cfo_pat"]
    if _ok(v) and v > 1:
        return ("P09", _conf_up(v, 1, 15),
                f"Cash flow from operations is {v:.2f}x net profit, signalling "
                "high-quality, cash-backed earnings.")
    return None


def _pro_revenue_cagr_10(ctx: dict) -> Optional[tuple[str, float, str]]:
    """10-year revenue CAGR above 10%."""
    v = ctx["r10"]
    if _ok(v) and v > 10:
        return ("P10", _conf_up(v, 10, 2.0),
                f"A durable {v:.1f}% ten-year revenue CAGR demonstrates a long track "
                "record of growth.")
    return None


def _pro_icr(ctx: dict) -> Optional[tuple[str, float, str]]:
    """Interest coverage ratio above 5."""
    v = ctx["icr"]
    if _ok(v) and v > 5:
        return ("P11", _conf_up(v, 5, 3.0),
                f"Interest coverage of {v:.1f}x offers a comfortable cushion to "
                "service debt obligations.")
    return None


def _pro_profit_positive(ctx: dict) -> Optional[tuple[str, float, str]]:
    """Net profit positive in the latest year."""
    v = ctx["np"]
    if _ok(v) and v > 0:
        margin = ctx["npm"] if _ok(ctx["npm"]) else None
        conf = _conf_up(margin, 0, 1.0) if margin is not None else 70.0
        return ("P12", conf, "The company reported a net profit in the latest year, "
                "confirming baseline profitability.")
    return None


def _con_roe(ctx: dict) -> Optional[tuple[str, float, str]]:
    """ROE below 8%."""
    v = ctx["roe"]
    if _ok(v) and v < 8:
        return ("C01", _conf_down(v, 8, 1.5),
                f"Return on equity of {v:.1f}% is weak, falling below the 8% "
                "comfort threshold.")
    return None


def _con_roce(ctx: dict) -> Optional[tuple[str, float, str]]:
    """ROCE below 10%."""
    v = ctx["roce"]
    if _ok(v) and v < 10:
        return ("C02", _conf_down(v, 10, 1.5),
                f"Return on capital employed of {v:.1f}% is below the 10% mark, "
                "suggesting modest capital productivity.")
    return None


def _con_leverage(ctx: dict) -> Optional[tuple[str, float, str]]:
    """Debt-to-equity above 2 for non-financial companies."""
    v = ctx["de"]
    if _ok(v) and v > 2 and ctx["is_financial"] is False:
        return ("C03", _conf_up(v, 2, 10),
                f"Debt-to-equity of {v:.2f} is elevated, raising balance-sheet risk "
                "for a non-financial business.")
    return None


def _con_fcf_latest(ctx: dict) -> Optional[tuple[str, float, str]]:
    """Negative free cash flow in the latest year."""
    v = ctx["fcf"]
    if _ok(v) and v < 0:
        return ("C04", _conf_down(v, 0, 0.02),
                f"Free cash flow was negative at Rs.{abs(v):,.0f} crore in the latest "
                "year, straining internal funding.")
    return None


def _con_fcf_3yr(ctx: dict) -> Optional[tuple[str, float, str]]:
    """Negative free cash flow for three consecutive years."""
    fcf = ctx["fcf_history"]
    if len(fcf) >= 3 and all(x < 0 for x in fcf[-3:]):
        return ("C05", 75.0, "Free cash flow has been negative for three consecutive "
                "years, indicating sustained cash burn.")
    return None


def _con_revenue_cagr_5(ctx: dict) -> Optional[tuple[str, float, str]]:
    """5-year revenue CAGR below 0."""
    v = ctx["r5"]
    if _ok(v) and v < 0:
        return ("C06", _conf_down(v, 0, 1.0),
                f"Revenue has contracted at a {v:.1f}% CAGR over the last five years, "
                "signalling weak demand.")
    return None


def _con_pat_cagr_5(ctx: dict) -> Optional[tuple[str, float, str]]:
    """5-year PAT CAGR below 0."""
    v = ctx["p5"]
    if _ok(v) and v < 0:
        return ("C07", _conf_down(v, 0, 1.0),
                f"Profit after tax has declined at a {v:.1f}% CAGR over five years, "
                "reflecting earnings pressure.")
    return None


def _con_npm(ctx: dict) -> Optional[tuple[str, float, str]]:
    """Net profit margin below 3%."""
    v = ctx["npm"]
    if _ok(v) and v < 3:
        return ("C08", _conf_down(v, 3, 3.0),
                f"Net profit margin of {v:.1f}% is thin, leaving little buffer for "
                "cost shocks.")
    return None


def _con_opm(ctx: dict) -> Optional[tuple[str, float, str]]:
    """Operating profit margin below 8%."""
    v = ctx["opm"]
    if _ok(v) and v < 8:
        return ("C09", _conf_down(v, 8, 3.0),
                f"Operating profit margin of {v:.1f}% is low, signalling limited "
                "operating leverage.")
    return None


def _con_cfo_pat(ctx: dict) -> Optional[tuple[str, float, str]]:
    """CFO/PAT below 0.5 (accrual risk)."""
    v = ctx["cfo_pat"]
    if _ok(v) and v < 0.5:
        return ("C10", _conf_down(v, 0.5, 40),
                f"Cash flow from operations is only {v:.2f}x net profit, suggesting "
                "earnings may be supported by accruals rather than cash.")
    return None


def _con_icr(ctx: dict) -> Optional[tuple[str, float, str]]:
    """Interest coverage below 2 for non-financial companies."""
    v = ctx["icr"]
    if _ok(v) and v < 2 and ctx["is_financial"] is False:
        return ("C11", _conf_down(v, 2, 5),
                f"Interest coverage of {v:.1f}x is low, exposing the company to "
                "refinancing and rate risk.")
    return None


def _con_net_loss(ctx: dict) -> Optional[tuple[str, float, str]]:
    """Net loss in the latest year."""
    v = ctx["np"]
    if _ok(v) and v < 0:
        return ("C12", _conf_down(v, 0, 0.01),
                f"The company posted a net loss of Rs.{abs(v):,.0f} crore in the latest "
                "year.")
    return None


def _con_dividend(ctx: dict) -> Optional[tuple[str, float, str]]:
    """Dividend payout ratio above 100%."""
    v = ctx["dp"]
    if _ok(v) and v > 100:
        return ("C13", _conf_up(v, 100, 0.2),
                f"Dividend payout of {v:.0f}% exceeds earnings, which may be "
                "unsustainable over time.")
    return None


PRO_RULES: list[Rule] = [
    _pro_roe, _pro_roce, _pro_debt_free, _pro_fcf_persistent, _pro_revenue_cagr_5,
    _pro_pat_cagr_5, _pro_npm, _pro_opm, _pro_cfo_pat, _pro_revenue_cagr_10,
    _pro_icr, _pro_profit_positive,
]

CON_RULES: list[Rule] = [
    _con_roe, _con_roce, _con_leverage, _con_fcf_latest, _con_fcf_3yr,
    _con_revenue_cagr_5, _con_pat_cagr_5, _con_npm, _con_opm, _con_cfo_pat,
    _con_icr, _con_net_loss, _con_dividend,
]


# ---------------------------------------------------------------------------
# Data loading & context
# ---------------------------------------------------------------------------
def _build_contexts(db_path=None) -> tuple[list[str], dict[str, dict], dict[str, float]]:
    """Load ratios, build a context per company and universe medians."""
    companies = common.read_sql("SELECT id AS company_id FROM companies", db_path=db_path)
    company_ids: list[str] = companies["company_id"].tolist()

    fr = common.read_sql(
        "SELECT company_id, year, " + ", ".join(RATIO_COLUMNS) + " FROM financial_ratios",
        db_path=db_path,
    )
    fr = fr.sort_values(["company_id", "year"])
    # Drop fully-empty partial periods (e.g. a stray quarter row) before picking latest.
    usable = fr.dropna(subset=["net_profit", "return_on_equity_pct", "sales"], how="all")
    latest = usable.groupby("company_id").tail(1).set_index("company_id")

    sectors = common.read_sql(
        "SELECT company_id, broad_sector FROM sectors", db_path=db_path
    ).set_index("company_id")

    contexts: dict[str, dict] = {}
    for cid in company_ids:
        row = latest.loc[cid] if cid in latest.index else None
        ctx: dict[str, object] = {
            key: (float(row[column]) if (row is not None and pd.notna(row[column])) else None)
            for key, column in METRIC_KEYS.items()
        }
        group = fr[fr["company_id"] == cid].dropna(subset=["free_cash_flow_cr"])
        ctx["fcf_history"] = [float(x) for x in group["free_cash_flow_cr"].tolist()]
        broad = sectors["broad_sector"].get(cid) if cid in sectors.index else None
        ctx["is_financial"] = (
            isinstance(broad, str) and broad.strip().lower() == FINANCIALS_SECTOR
        )
        contexts[cid] = ctx

    medians = {
        key: float(latest[column].median())
        for key, column in METRIC_KEYS.items()
        if key in {k for k, _ in FALLBACK_METRICS} and pd.notna(latest[column].median())
    }
    return company_ids, contexts, medians


# ---------------------------------------------------------------------------
# Fallback generators (guarantee the minimum one pro / one con)
# ---------------------------------------------------------------------------
def _fallback_pro(ctx: dict, medians: dict[str, float]) -> tuple[str, float, str]:
    """Pick the company's strongest metric relative to the universe median."""
    best_key, best_gap, best_val, best_med = None, None, None, None
    for key, label in FALLBACK_METRICS:
        value, median = ctx.get(key), medians.get(key)
        if not _ok(value) or median is None:
            continue
        gap = value - median
        if best_gap is None or gap > best_gap:
            best_key, best_gap, best_val, best_med, best_label = key, gap, value, median, label
    if best_gap is not None and best_gap > 0:
        return ("F-PRO", min(75.0, 60.0 + best_gap),
                f"Relative strength: {best_label} of {best_val:.1f}% stands above the "
                f"universe median of {best_med:.1f}%.")
    if best_gap is not None:
        return ("F-PRO", 60.0,
                f"Least-stretched metric: {best_label} of {best_val:.1f}% is the "
                f"closest to the universe median of {best_med:.1f}%.")
    return ("F-PRO", 60.0, "Established large-cap scale provides baseline operational "
            "resilience.")


def _fallback_con(ctx: dict, medians: dict[str, float]) -> tuple[str, float, str]:
    """Pick the company's weakest metric relative to the universe median."""
    worst_key, worst_gap, worst_val, worst_med = None, None, None, None
    for key, label in FALLBACK_METRICS:
        value, median = ctx.get(key), medians.get(key)
        if not _ok(value) or median is None:
            continue
        gap = value - median
        if worst_gap is None or gap < worst_gap:
            worst_key, worst_gap, worst_val, worst_med, worst_label = key, gap, value, median, label
    if worst_gap is not None and worst_gap < 0:
        return ("F-CON", min(75.0, 60.0 + abs(worst_gap)),
                f"Relative weakness: {worst_label} of {worst_val:.1f}% trails the "
                f"universe median of {worst_med:.1f}%.")
    if worst_gap is not None:
        return ("F-CON", 60.0,
                f"Relative soft spot: {worst_label} of {worst_val:.1f}% is the "
                f"company's narrowest margin over the universe median of {worst_med:.1f}%.")
    return ("F-CON", 60.0, "Limited disclosure of key KPIs constrains relative "
            "performance assessment.")


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------
def generate_pros_cons(db_path=None) -> pd.DataFrame:
    """Return all triggered pros and cons for every company (with fallbacks)."""
    company_ids, contexts, medians = _build_contexts(db_path)

    rows: list[dict[str, object]] = []
    for cid in company_ids:
        ctx = contexts[cid]
        fired_pro = [r(ctx) for r in PRO_RULES]
        fired_con = [r(ctx) for r in CON_RULES]
        fired_pro = [r for r in fired_pro if r is not None]
        fired_con = [r for r in fired_con if r is not None]

        if not fired_pro:
            fired_pro = [_fallback_pro(ctx, medians)]
        if not fired_con:
            fired_con = [_fallback_con(ctx, medians)]

        for rule_id, conf, text in fired_pro:
            rows.append(
                {"company_id": cid, "type": "pro", "rule_triggered": rule_id,
                 "text": text, "confidence_pct": round(float(conf), 1)}
            )
        for rule_id, conf, text in fired_con:
            rows.append(
                {"company_id": cid, "type": "con", "rule_triggered": rule_id,
                 "text": text, "confidence_pct": round(float(conf), 1)}
            )

    out = pd.DataFrame(
        rows,
        columns=["company_id", "type", "rule_triggered", "text", "confidence_pct"],
    )
    out["sentiment"] = out["text"].map(_sentiment).round(3)
    out = out[["company_id", "type", "rule_triggered", "text", "confidence_pct", "sentiment"]]

    outdir = common.ROOT / "output"
    outdir.mkdir(exist_ok=True)
    out.to_csv(outdir / "pros_cons_generated.csv", index=False)

    counts = out.groupby(["company_id", "type"]).size().unstack(fill_value=0)
    min_pro = int(counts["pro"].min()) if "pro" in counts else 0
    min_con = int(counts["con"].min()) if "con" in counts else 0
    logger.info(
        "pros_cons_generated rows=%d companies=%d min_pro=%d min_con=%d "
        "(vader=%s)",
        len(out), out["company_id"].nunique(), min_pro, min_con, _VADER is not None,
    )
    return out


def main() -> None:
    """Generate pros/cons and persist the output CSV."""
    generate_pros_cons()


if __name__ == "__main__":
    main()
