"""NEXUS DB - Streamlit application shell (Task 1: foundation only)."""

import streamlit as st

from nexus_db import __version__, config

st.set_page_config(page_title="NEXUS DB", page_icon="🧠", layout="wide")

st.markdown(
    """
    <style>
    .block-container {padding-top: 2rem;}
    .nx-title {font-size: 2.4rem; font-weight: 800; color: #00D4FF; margin-bottom: 0;}
    .nx-sub {color: #8FA3C0; margin-bottom: 1.5rem;}
    .nx-card {background:#131C2E; border:1px solid #22314D; border-radius:12px; padding:1rem 1.2rem; height:100%;}
    .nx-card h4 {margin:0 0 .3rem 0; color:#E6EDF7;}
    .nx-card p {margin:0; color:#8FA3C0; font-size:.9rem;}
    .nx-badge {display:inline-block; padding:2px 10px; border-radius:999px;
               background:#1B2A45; color:#F5B642; font-size:.75rem; margin-top:.6rem;}
    </style>
    """,
    unsafe_allow_html=True,
)

MODULES = [
    ("Sharding", "Range and hash logical sharding across partitions."),
    ("Query Routing", "Smart routing with scatter-gather execution."),
    ("Caching", "LRU, LFU, TTL and adaptive cache policies."),
    ("Optimizer", "Workload classification and hotspot detection."),
    ("Explainability", "Human-readable reasons behind routing decisions."),
    ("Benchmarking", "Compare strategies and measure performance."),
]

with st.sidebar:
    st.markdown("## 🧠 NEXUS DB")
    st.caption(f"Version {__version__}")
    page = st.radio("Navigation", ["Overview", "System Status"])

st.markdown('<p class="nx-title">NEXUS DB</p>', unsafe_allow_html=True)
st.markdown(
    '<p class="nx-sub">Intelligent, Workload-Aware Distributed Database Optimization Platform</p>',
    unsafe_allow_html=True,
)

if page == "Overview":
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Shards (configured)", config.app.num_shards)
    c2.metric("Cache capacity", config.app.cache_capacity)
    c3.metric("Cache TTL (s)", config.app.cache_ttl_seconds)
    c4.metric("Modules active", "0 / 6")

    st.subheader("Planned modules")
    cols = st.columns(3)
    for i, (name, desc) in enumerate(MODULES):
        cols[i % 3].markdown(
            f'<div class="nx-card"><h4>{name}</h4><p>{desc}</p>'
            f'<span class="nx-badge">Planned</span></div>',
            unsafe_allow_html=True,
        )
        if i % 3 == 2:
            cols = st.columns(3)
else:
    st.subheader("System status")
    st.info("Live database checks will be added in a later task.")
    st.write("**PostgreSQL:**", config.postgres.safe_summary())
    st.write("**MongoDB database:**", config.mongo.dbname)
    st.caption("Credentials are loaded from `.env` and never displayed.")
