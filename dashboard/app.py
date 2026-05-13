"""Streamlit dashboard for browsing results.

Run with:
    streamlit run dashboard/app.py
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

DEFAULT_DB = Path("results/results.db")

st.set_page_config(page_title="agent-eval-harness", layout="wide")
st.title("agent-eval-harness — results")

db_path = st.sidebar.text_input("Results DB path", value=str(DEFAULT_DB))
if not Path(db_path).exists():
    st.warning(f"No DB at {db_path}. Run `agent-eval run ...` first.")
    st.stop()

conn = sqlite3.connect(db_path)
df = pd.read_sql_query("SELECT * FROM rollouts", conn)
conn.close()

if df.empty:
    st.info("No rollouts in DB yet.")
    st.stop()

# Sidebar filters
runs = sorted(df["run_id"].unique())
selected_runs = st.sidebar.multiselect("Runs", runs, default=runs[-3:])
models = sorted(df["model"].unique())
selected_models = st.sidebar.multiselect("Models", models, default=models)

df = df[df["run_id"].isin(selected_runs) & df["model"].isin(selected_models)]

# KPIs
c1, c2, c3, c4 = st.columns(4)
c1.metric("Rollouts", len(df))
c2.metric("Pass rate", f"{df['passed'].mean() * 100:.1f}%")
c3.metric("Avg tool calls", f"{df['n_tool_calls'].mean():.1f}")
c4.metric("Avg wall time (s)", f"{df['wall_time_s'].mean():.1f}")

# Failure-mode distribution by model
st.subheader("Failure modes by model")
fm = df.groupby(["model", "failure_mode"]).size().reset_index(name="count")
fig = px.bar(fm, x="model", y="count", color="failure_mode", barmode="stack")
st.plotly_chart(fig, use_container_width=True)

# Pass rate by tier
st.subheader("Pass rate by tier")
tier = df.groupby(["model", "tier"])["passed"].mean().reset_index()
fig2 = px.bar(tier, x="tier", y="passed", color="model", barmode="group", range_y=[0, 1])
st.plotly_chart(fig2, use_container_width=True)

# Raw rollouts
st.subheader("Rollouts")
st.dataframe(df.sort_values("created_at", ascending=False), use_container_width=True)
