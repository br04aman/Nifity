"""Peer endpoints: group percentile rankings and company-vs-peers radar data."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from src.analytics.peer import METRICS, radar_data
from src.api import deps
from src.api.schemas import PeerGroup, RadarResponse

router = APIRouter(tags=["peers"])


@router.get("/peers/{group_name}", response_model=PeerGroup)
def peer_group(group_name: str) -> dict:
    """Return the members of a peer group with their within-group percentile ranks."""
    df = deps.read_sql(
        "SELECT company_id, metric, percentile_rank FROM peer_percentiles "
        "WHERE peer_group_name = ?",
        (group_name,),
    )
    if df.empty:
        raise HTTPException(status_code=404, detail=f"Unknown peer group: {group_name}")
    names = dict(
        deps.read_sql("SELECT id, company_name FROM companies").itertuples(index=False)
    )
    members: list[dict] = []
    for company_id, grp in df.groupby("company_id", sort=True):
        percentiles = {
            str(row.metric): deps.clean_record(row.percentile_rank)
            for row in grp.itertuples(index=False)
        }
        members.append(
            {
                "company_id": company_id,
                "company_name": names.get(company_id),
                "percentiles": percentiles,
            }
        )
    return {
        "group_name": group_name,
        "metrics": list(METRICS),
        "member_count": len(members),
        "members": members,
    }


@router.get("/companies/{ticker}/peers/compare", response_model=RadarResponse)
def peers_compare(ticker: str) -> dict:
    """Return eight-metric radar data comparing a company against its peer average."""
    deps.require_company(ticker)
    try:
        return radar_data(ticker)
    except KeyError as exc:  # pragma: no cover - guarded by require_company
        raise HTTPException(status_code=404, detail=str(exc)) from exc
