"""Reusable Plotly chart builders for the Streamlit dashboard.

Every helper returns a configured :class:`plotly.graph_objects.Figure` so the
page code stays declarative. All figures are interactive (zoom, hover, legend
toggle) and share a common light theme.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

TEMPLATE = "plotly_white"
# Brand-forward palette: navy, maroon, teal, gold, forest, plum, ...
PALETTE: tuple[str, ...] = (
    "#17365D", "#8F1118", "#2E7D8F", "#C08A2E", "#3E6B48",
    "#6A4C93", "#2F80ED", "#B0603A", "#4A5568", "#0F6F8F",
)
NAVY = "#17365D"
INK = "#1F2A44"
GRID = "#EAEEF5"
AXIS = "#D5DBE5"


def _finalize(fig: go.Figure, title: str, height: int) -> go.Figure:
    """Apply the shared brand layout (template, fonts, margins, legend)."""
    fig.update_layout(
        template=TEMPLATE,
        title=dict(text=title or "", font=dict(size=15, color=NAVY, family="Georgia, serif")),
        height=height,
        margin=dict(l=48, r=24, t=60 if title else 30, b=44),
        legend=dict(
            orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0,
            bgcolor="rgba(255,255,255,0)", font=dict(size=12),
        ),
        colorway=list(PALETTE),
        font=dict(family="Segoe UI, Arial, sans-serif", size=13, color=INK),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        hoverlabel=dict(bgcolor=NAVY, font=dict(color="#FFFFFF", size=12)),
    )
    fig.update_xaxes(showgrid=False, zeroline=False, linecolor=AXIS, ticks="outside", tickcolor=AXIS)
    fig.update_yaxes(showgrid=True, gridcolor=GRID, zeroline=False, linecolor=AXIS)
    return fig


def bar_chart(
    df: pd.DataFrame,
    x: str,
    y: str | Sequence[str],
    title: str = "",
    barmode: str = "group",
    orientation: str = "v",
    height: int = 400,
) -> go.Figure:
    """Grouped/stacked bar chart for one or more columns of ``df``."""
    columns = [y] if isinstance(y, str) else list(y)
    fig = go.Figure()
    for col in columns:
        if orientation == "h":
            fig.add_bar(y=df[x], x=df[col], name=str(col), orientation="h")
        else:
            fig.add_bar(x=df[x], y=df[col], name=str(col), orientation="v")
    fig.update_layout(barmode=barmode)
    return _finalize(fig, title, height)


def line_chart(
    df: pd.DataFrame,
    x: str,
    y: str | Sequence[str],
    title: str = "",
    markers: bool = True,
    annotations: Iterable[Mapping] | None = None,
    height: int = 400,
) -> go.Figure:
    """Line chart for one or more series with optional text annotations.

    Each annotation mapping may contain ``x``, ``y``, ``text`` and an optional
    ``arrow`` flag to draw a callout (e.g. a YoY % change label).
    """
    columns = [y] if isinstance(y, str) else list(y)
    fig = go.Figure()
    for col in columns:
        fig.add_scatter(
            x=df[x],
            y=df[col],
            name=str(col),
            mode="lines+markers" if markers else "lines",
        )
    for ann in annotations or []:
        fig.add_annotation(
            x=ann["x"],
            y=ann["y"],
            text=ann["text"],
            showarrow=bool(ann.get("arrow", True)),
            arrowhead=2,
            ax=0,
            ay=-28,
            font=dict(size=11),
        )
    return _finalize(fig, title, height)


def radar_chart(
    categories: Sequence[str],
    series: Mapping[str, Sequence[float]],
    title: str = "",
    height: int = 460,
) -> go.Figure:
    """Filled radar/spider chart; ``series`` maps a label to per-axis values."""
    fig = go.Figure()
    closed_theta = list(categories) + [categories[0]]
    for name, values in series.items():
        vals = list(values)
        fig.add_trace(
            go.Scatterpolar(
                r=vals + [vals[0]],
                theta=closed_theta,
                fill="toself",
                name=str(name),
            )
        )
    fig.update_layout(polar=dict(radialaxis=dict(visible=True, range=[0, 100])))
    return _finalize(fig, title, height)


def donut_chart(
    labels: Sequence[str],
    values: Sequence[float],
    title: str = "",
    height: int = 400,
) -> go.Figure:
    """Donut chart with label + percent labels."""
    fig = go.Figure(
        go.Pie(
            labels=list(labels),
            values=list(values),
            hole=0.55,
            textinfo="label+percent",
            sort=True,
        )
    )
    return _finalize(fig, title, height)


def treemap_chart(
    df: pd.DataFrame,
    path: Sequence[str],
    values: str,
    title: str = "",
    color: str | None = None,
    height: int = 600,
) -> go.Figure:
    """Hierarchical treemap built from nested ``path`` columns."""
    fig = px.treemap(
        df,
        path=list(path),
        values=values,
        color=color if color in df.columns else None,
        color_continuous_scale="Blues",
    )
    return _finalize(fig, title, height)


def bubble_chart(
    df: pd.DataFrame,
    x: str,
    y: str,
    size: str,
    color: str,
    hover_name: str,
    title: str = "",
    height: int = 500,
) -> go.Figure:
    """Scatter bubble chart sized by ``size`` and coloured by ``color``."""
    fig = px.scatter(
        df,
        x=x,
        y=y,
        size=size,
        color=color,
        hover_name=hover_name,
        color_discrete_sequence=list(PALETTE),
        size_max=48,
    )
    return _finalize(fig, title, height)
