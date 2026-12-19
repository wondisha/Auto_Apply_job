import os
from datetime import datetime, timezone

import httpx
import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text

st.set_page_config(page_title="Career Platform Admin", layout="wide")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@db:5432/career_app",
)
API_BASE_URL = os.getenv("API_BASE_URL", "http://api:8000")

@st.cache_resource
def get_engine():
    return create_engine(DATABASE_URL, pool_pre_ping=True)

def check_api_health() -> dict:
    try:
        r = httpx.get(f"{API_BASE_URL}/healthz", timeout=3.0)
        return {"ok": r.status_code == 200, "status_code": r.status_code, "body": r.json()}
    except Exception as exc:
        return {"ok": False, "status_code": 0, "body": {"error": str(exc)}}

st.title("Career Automation — Admin Ops Console")
st.caption(f"Internal monitoring view • Last full load: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")

# ---------------------------------------------------------------------------
# Panel 1: Live API & Core Counts (auto-refreshes every 30s)
# ---------------------------------------------------------------------------
@st.fragment(run_every="30s")
def live_health_panel():
    health = check_api_health()
    engine = get_engine()

    with engine.connect() as conn:
        counts = conn.execute(text("""
            SELECT
                (SELECT count(*) FROM users) AS users,
                (SELECT count(*) FROM jobs WHERE is_active = TRUE) AS active_jobs,
                (SELECT count(*) FROM applications) AS applications,
                (SELECT count(*) FROM resumes) AS resumes,
                (SELECT count(*) FROM device_tokens WHERE is_active = TRUE) AS devices
        """)).mappings().first()

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("FastAPI Health", "OK" if health["ok"] else "DOWN", f"HTTP {health['status_code']}")
    c2.metric("Users", counts["users"])
    c3.metric("Active Jobs", counts["active_jobs"])
    c4.metric("Applications", counts["applications"])
    c5.metric("Resumes", counts["resumes"])
    c6.metric("Push Devices", counts["devices"])

live_health_panel()
st.divider()

# ---------------------------------------------------------------------------
# Panel 2: Phase 3 Approval Queue & Failure Diagnostics
# ---------------------------------------------------------------------------
st.subheader("Approval Queue Status")
engine = get_engine()

with engine.connect() as conn:
    queue_summary = pd.read_sql(
        text("""
            SELECT status, count(*) AS count
            FROM approval_queue
            GROUP BY status
            ORDER BY count DESC
        """),
        conn,
    )
    failures_df = pd.read_sql(
        text("""
            SELECT q.id, j.title, j.company, q.error_message, q.updated_at
            FROM approval_queue q
            JOIN jobs j ON j.id = q.job_id
            WHERE q.status = 'failed'
            ORDER BY q.updated_at DESC
            LIMIT 20
        """),
        conn,
    )

col_left, col_right = st.columns([1, 2])
with col_left:
    if queue_summary.empty:
        st.info("No items in approval_queue yet.")
    else:
        st.dataframe(queue_summary, use_container_width=True, hide_index=True)

with col_right:
    if failures_df.empty:
        st.success("Zero failed customization jobs.")
    else:
        st.warning(f"{len(failures_df)} recent failed queue items")
        st.dataframe(failures_df, use_container_width=True, hide_index=True)

# ---------------------------------------------------------------------------
# Panel 3: Active Weekday Search Schedules
# ---------------------------------------------------------------------------
st.subheader("Active Weekday Search Schedules")
with engine.connect() as conn:
    schedules_df = pd.read_sql(
        text("""
            SELECT u.email, s.query, s.date_posted, s.min_match_score,
                   s.cron_expression, s.is_active, s.last_run_at
            FROM search_schedules s
            JOIN users u ON u.id = s.user_id
            ORDER BY s.is_active DESC, s.last_run_at DESC NULLS LAST
        """),
        conn,
    )

if schedules_df.empty:
    st.info("No scheduled searches configured.")
else:
    st.dataframe(schedules_df, use_container_width=True, hide_index=True)
