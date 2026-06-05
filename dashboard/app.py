"""Streamlit analytics dashboard for the Autonomous Flakiness Detector.

Run with:
    streamlit run dashboard/app.py
"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import select

from app.db import SessionLocal
from app.models import FlakinessResult, QuarantineRecord, TestExecution

st.set_page_config(
    page_title="Autonomous Flakiness Detector",
    page_icon="🧪",
    layout="wide",
)

RISK_COLORS = {
    "LOW": "#2ecc71",
    "MEDIUM": "#f1c40f",
    "HIGH": "#e67e22",
    "CRITICAL": "#e74c3c",
}


@st.cache_data(ttl=30)
def load_data() -> dict[str, pd.DataFrame]:
    db = SessionLocal()
    try:
        executions = pd.read_sql(
            select(TestExecution).order_by(TestExecution.timestamp).statement
            if False
            else select(TestExecution).statement,
            db.bind,
        )
        flaky = pd.read_sql(select(FlakinessResult).statement, db.bind)
        quarantine = pd.read_sql(
            select(QuarantineRecord).where(QuarantineRecord.active.is_(True)).statement,
            db.bind,
        )
        return {"executions": executions, "flaky": flaky, "quarantine": quarantine}
    finally:
        db.close()


def main() -> None:
    st.title("🧪 Autonomous Flakiness Detector")
    st.caption("Continuous CI analytics · statistical flakiness detection · auto-quarantine")

    if st.button("🔄 Refresh data"):
        st.cache_data.clear()

    data = load_data()
    executions, flaky, quarantine = data["executions"], data["flaky"], data["quarantine"]

    if executions.empty:
        st.warning("No data yet. Run `python -m scripts.generate_sample_data` first.")
        return

    total_tests = executions["test_name"].nunique()
    flaky_count = int(flaky["risk_level"].isin(["HIGH", "CRITICAL"]).sum()) if not flaky.empty else 0
    quarantined = len(quarantine)
    pass_rate = executions["passed"].mean()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Tests", f"{total_tests:,}")
    c2.metric("Flaky Tests", f"{flaky_count:,}")
    c3.metric("Quarantined", f"{quarantined:,}")
    c4.metric("Overall Pass Rate", f"{pass_rate:.1%}")

    st.divider()
    left, right = st.columns(2)

    # --- Risk distribution ---
    with left:
        st.subheader("Risk Distribution")
        if not flaky.empty:
            dist = flaky["risk_level"].value_counts().reindex(
                ["LOW", "MEDIUM", "HIGH", "CRITICAL"], fill_value=0
            )
            fig = px.bar(
                x=dist.index,
                y=dist.values,
                color=dist.index,
                color_discrete_map=RISK_COLORS,
                labels={"x": "Risk Level", "y": "Tests"},
            )
            fig.update_layout(showlegend=False, height=350)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Run an analysis to populate risk data.")

    # --- Build stability trend ---
    with right:
        st.subheader("Build Stability Trend")
        ex = executions.copy()
        ex["date"] = pd.to_datetime(ex["timestamp"]).dt.date
        trend = ex.groupby("date")["passed"].mean().reset_index()
        fig = px.line(trend, x="date", y="passed", labels={"passed": "Pass Rate"})
        fig.update_yaxes(range=[0, 1])
        fig.update_layout(height=350)
        st.plotly_chart(fig, use_container_width=True)

    st.divider()

    # --- Top unstable tests ---
    st.subheader("Top Unstable Tests")
    if not flaky.empty:
        top = flaky.sort_values("flakiness_score", ascending=False).head(15)[
            ["test_name", "suite", "flakiness_score", "confidence", "risk_level", "total_runs"]
        ]
        st.dataframe(top, use_container_width=True, hide_index=True)

        fig = px.bar(
            top.sort_values("flakiness_score"),
            x="flakiness_score",
            y="test_name",
            color="risk_level",
            color_discrete_map=RISK_COLORS,
            orientation="h",
        )
        fig.update_layout(height=500)
        st.plotly_chart(fig, use_container_width=True)

    st.divider()

    # --- Quarantine table ---
    st.subheader("🔒 Currently Quarantined")
    if not quarantine.empty:
        st.dataframe(
            quarantine[["test_name", "suite", "risk_level", "flakiness_score", "reason", "quarantined_at"]],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.success("No tests are currently quarantined. 🎉")


if __name__ == "__main__":
    main()
