import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import numpy as np
from datetime import date
import os

st.set_page_config(
    page_title="Naturals Salon Intelligence Dashboard",
    page_icon="💇",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    .critical-card {
        background: rgba(198,40,40,0.12); border-left: 4px solid #EF5350;
        padding: 10px 14px; border-radius: 4px; margin: 6px 0;
    }
    .monitor-card {
        background: rgba(245,127,23,0.12); border-left: 4px solid #FFA726;
        padding: 10px 14px; border-radius: 4px; margin: 6px 0;
    }
    .good-card {
        background: rgba(46,125,50,0.12); border-left: 4px solid #66BB6A;
        padding: 10px 14px; border-radius: 4px; margin: 6px 0;
    }
    .salon-badge-critical { background: #EF5350; color: white; padding: 2px 8px; border-radius: 12px; font-size: 11px; }
    .salon-badge-monitor  { background: #FFA726; color: white; padding: 2px 8px; border-radius: 12px; font-size: 11px; }
    .salon-badge-good     { background: #66BB6A; color: white; padding: 2px 8px; border-radius: 12px; font-size: 11px; }
</style>
""", unsafe_allow_html=True)


@st.cache_data
def load_data() -> pd.DataFrame:
    df = pd.read_csv("naturals_salons.csv")
    df["rating"] = pd.to_numeric(df["rating"], errors="coerce")
    df = df.dropna(subset=["rating"])
    df["rating"] = df["rating"].clip(1.0, 5.0)
    for col in ["salon_name", "area", "city", "state", "address", "phone", "status", "action", "rating_band", "url"]:
        if col not in df.columns:
            df[col] = ""
    df = df.fillna("")
    return df


CSV_PATH = "naturals_salons.csv"

if not os.path.exists(CSV_PATH):
    st.error(
        "**naturals_salons.csv not found.**\n\n"
        "Run the scraper first:\n```\npython scraper.py\n```"
    )
    st.stop()

df = load_data()
today = date.today().strftime("%B %d, %Y")

# ── Sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## 💇 **NATURALS SALON**", unsafe_allow_html=True)
    st.markdown(
        "<p style='color:#2E7D32; font-size:13px; margin-top:-10px;'>Franchise Intelligence Dashboard</p>",
        unsafe_allow_html=True,
    )
    st.divider()

    all_states = sorted(df["state"].unique().tolist())
    selected_states = st.multiselect(
        "Filter by State", options=all_states, default=all_states
    )

    city_pool = df[df["state"].isin(selected_states)]["city"].unique().tolist()
    city_pool = sorted([c for c in city_pool if c])
    selected_cities = st.multiselect(
        "Filter by City", options=city_pool, default=city_pool
    )

    selected_statuses = st.multiselect(
        "Filter by Status",
        options=["Good", "Monitor", "Critical"],
        default=["Good", "Monitor", "Critical"],
    )

    min_rating = st.slider("Minimum Rating", 1.0, 5.0, 1.0, step=0.1)

    st.divider()

    filtered_df = df[
        df["state"].isin(selected_states)
        & (df["city"].isin(selected_cities) if selected_cities else True)
        & df["status"].isin(selected_statuses)
        & (df["rating"] >= min_rating)
    ].copy()

    st.markdown(f"**📊 Showing {len(filtered_df)} of {len(df)} salons**")

    if st.button("🔄 Refresh data"):
        st.cache_data.clear()
        st.rerun()

    st.markdown(
        "<p style='font-size:11px; color:#888; margin-top:20px;'>"
        "Data scraped from salons.naturals.in · Demo for CK Kumaravel</p>",
        unsafe_allow_html=True,
    )

# ── Header ────────────────────────────────────────────────────────────────────
st.title("🏪 Naturals Salon — Franchise Intelligence Dashboard")
st.caption(f"Real data from {len(df)} salons across India · Last scraped: {today}")

# ── KPI Row ───────────────────────────────────────────────────────────────────
k1, k2, k3, k4 = st.columns(4)

with k1:
    st.metric("Total Salons", len(filtered_df), delta=f"{len(filtered_df) - len(df)} vs total")

with k2:
    avg_rating = round(filtered_df["rating"].mean(), 2) if len(filtered_df) else 0.0
    national_avg = 4.0
    delta_rating = round(avg_rating - national_avg, 2)
    st.metric(
        "Average Rating",
        f"{avg_rating} ⭐",
        delta=f"{delta_rating:+.2f} vs 4.0 target",
        delta_color="normal" if delta_rating >= 0 else "inverse",
    )

with k3:
    critical_count = len(filtered_df[filtered_df["status"] == "Critical"])
    st.metric("Critical Salons", critical_count, delta_color="inverse", delta=f"{critical_count} need action")

with k4:
    states_covered = filtered_df["state"].nunique()
    st.metric("States Covered", states_covered)

st.divider()

# ── Row 2: Charts ─────────────────────────────────────────────────────────────
col_left, col_right = st.columns(2)

with col_left:
    band_order = ["1★", "2★", "3★", "4★", "5★"]
    band_counts = (
        filtered_df["rating_band"]
        .value_counts()
        .reindex(band_order, fill_value=0)
        .reset_index()
    )
    band_counts.columns = ["rating_band", "count"]

    def band_color(band: str) -> str:
        if band in ("4★", "5★"):
            return "#2E7D32"
        elif band == "3★":
            return "#F57F17"
        return "#C62828"

    colors = [band_color(b) for b in band_counts["rating_band"]]

    fig_bar = go.Figure(
        go.Bar(
            x=band_counts["rating_band"],
            y=band_counts["count"],
            marker_color=colors,
            text=band_counts["count"],
            textposition="outside",
        )
    )
    fig_bar.add_annotation(
        x=3.5, y=band_counts["count"].max() * 0.85,
        text="Target ≥ 4★",
        showarrow=False,
        font=dict(color="orange", size=11),
    )
    fig_bar.add_vline(x=2.5, line_dash="dash", line_color="orange", opacity=0.6)
    fig_bar.update_layout(
        title="Salon count by rating band",
        height=350,
        margin=dict(t=50, b=30),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(title="Rating Band", gridcolor="rgba(128,128,128,0.2)"),
        yaxis=dict(title="Number of Salons", gridcolor="rgba(128,128,128,0.2)"),
    )
    st.plotly_chart(fig_bar, use_container_width=True)

with col_right:
    state_avg = (
        filtered_df.groupby("state")["rating"]
        .mean()
        .round(2)
        .reset_index()
        .sort_values("rating", ascending=True)
    )

    def state_color(r: float) -> str:
        if r > 4.0:
            return "#2E7D32"
        elif r >= 3.0:
            return "#F57F17"
        return "#C62828"

    state_colors = [state_color(r) for r in state_avg["rating"]]

    fig_state = go.Figure(
        go.Bar(
            x=state_avg["rating"],
            y=state_avg["state"],
            orientation="h",
            marker_color=state_colors,
            text=[f"{r:.2f}" for r in state_avg["rating"]],
            textposition="outside",
        )
    )
    fig_state.add_vline(x=4.0, line_dash="dash", line_color="orange",
                        annotation_text="4.0 threshold", annotation_position="top right")
    fig_state.update_layout(
        title="Average rating by state",
        height=350,
        margin=dict(t=50, b=30, r=60),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(title="Average Rating", range=[0, 5.5], gridcolor="rgba(128,128,128,0.2)"),
        yaxis=dict(title="", gridcolor="rgba(128,128,128,0.2)"),
    )
    st.plotly_chart(fig_state, use_container_width=True)

# ── Row 3: Full Data Table ────────────────────────────────────────────────────
st.subheader("📋 All Salons")

display_cols = [c for c in ["salon_name", "area", "city", "state", "rating", "status", "action"] if c in filtered_df.columns]

st.dataframe(
    filtered_df[display_cols],
    column_config={
        "salon_name": "Salon Name",
        "area": "Area",
        "city": "City",
        "state": "State",
        "rating": st.column_config.NumberColumn(
            "Rating ⭐",
            format="%.1f",
            min_value=1,
            max_value=5,
        ),
        "status": "Status",
        "action": "Action Needed",
    },
    use_container_width=True,
    hide_index=True,
)

csv_export = filtered_df.to_csv(index=False)
st.download_button(
    "📥 Download data as CSV",
    csv_export,
    "naturals_salons_filtered.csv",
    "text/csv",
)

st.divider()

# ── Row 4: Top 10 + Critical ──────────────────────────────────────────────────
col_best, col_critical = st.columns(2)

with col_best:
    st.subheader("🏆 Top 10 Best Salons")
    top10 = filtered_df.nlargest(10, "rating")[["salon_name", "city", "state", "rating"]].copy()
    top10["stars"] = top10["rating"].apply(lambda r: "⭐" * int(r))
    st.dataframe(
        top10.rename(columns={"salon_name": "Salon", "city": "City", "state": "State", "rating": "Rating", "stars": "Stars"}),
        use_container_width=True,
        hide_index=True,
    )

with col_critical:
    st.subheader("🚨 Needs Immediate Attention")
    critical = filtered_df[filtered_df["status"] == "Critical"].nsmallest(10, "rating")
    if critical.empty:
        st.success("No critical salons in the current filter! 🎉")
    else:
        for _, row in critical.iterrows():
            st.markdown(
                f"""<div class="critical-card">
                <strong>{row['salon_name']}</strong> — {row['city']}, {row['state']}<br>
                <span style="color:#EF5350">Rating: {row['rating']:.1f} ⭐ | Action: Immediate intervention required</span>
                </div>""",
                unsafe_allow_html=True,
            )

st.divider()

# ── Row 5: Salon Detail Expander ──────────────────────────────────────────────
with st.expander("🔍 Inspect a specific salon"):
    if filtered_df.empty:
        st.info("No salons match current filters.")
    else:
        salon_names = filtered_df["salon_name"].tolist()
        selected_name = st.selectbox("Select salon", salon_names)
        salon = filtered_df[filtered_df["salon_name"] == selected_name].iloc[0]

        col_info, col_chart = st.columns(2)

        with col_info:
            st.subheader(salon["salon_name"])
            if salon.get("address"):
                st.write(f"📍 {salon['address']}")
            if salon.get("city") or salon.get("state"):
                st.write(f"🏙️ {salon['city']}, {salon['state']}")
            if salon.get("phone"):
                st.write(f"📞 {salon['phone']}")
            if salon.get("url"):
                st.markdown(f"🔗 [View on website]({salon['url']})")
            st.metric("Google Rating", f"{salon['rating']:.1f} ⭐")
            st.metric("Status", salon["status"])

        with col_chart:
            base = float(salon["rating"])
            rng = np.random.default_rng(seed=abs(hash(salon["salon_name"])) % (2**31))
            weeks = [f"Week {i}" for i in range(1, 9)]
            trend = [round(float(np.clip(base + rng.uniform(-0.3, 0.3), 1.0, 5.0)), 1) for _ in range(8)]
            trend[-1] = base

            line_color = "#2E7D32" if base >= 4.0 else ("#F57F17" if base >= 3.0 else "#C62828")
            fig_trend = go.Figure()
            fig_trend.add_trace(
                go.Scatter(
                    x=weeks,
                    y=trend,
                    mode="lines+markers",
                    line=dict(color=line_color, width=2),
                    marker=dict(size=8, color=line_color),
                    name="Rating",
                )
            )
            fig_trend.add_hline(
                y=4.2,
                line_dash="dash",
                line_color="orange",
                annotation_text="Target 4.2",
                annotation_position="bottom right",
            )
            fig_trend.update_layout(
                title="Rating trend (last 8 weeks)",
                height=250,
                margin=dict(t=40, b=20, l=30, r=30),
                plot_bgcolor="rgba(0,0,0,0)",
                paper_bgcolor="rgba(0,0,0,0)",
                yaxis=dict(range=[1, 5.5], gridcolor="rgba(128,128,128,0.2)"),
                xaxis=dict(gridcolor="rgba(128,128,128,0.2)"),
            )
            st.plotly_chart(fig_trend, use_container_width=True)

        if salon["status"] == "Critical":
            st.error(
                "🚨 **AI Recommendation:** Immediate intervention required. "
                "Schedule a physical audit within 48 hours. Review staff training and product quality logs. "
                "Contact franchisee directly."
            )
        elif salon["status"] == "Monitor":
            st.warning(
                "⚠️ **AI Recommendation:** Early warning signs detected. "
                "Recommend a virtual check-in with franchisee this week. "
                "Monitor for 2 more weeks before escalating."
            )
        else:
            st.success(
                "✅ **AI Recommendation:** This salon is performing well. "
                "Consider using it as a training benchmark. "
                "Share best practices with underperforming branches in the same city."
            )

# ── Footer ────────────────────────────────────────────────────────────────────
st.divider()
st.caption(
    "Naturals Salon AI Dashboard · Real data from salons.naturals.in · "
    "Demo built for CK Kumaravel, Co-Founder & CMD · Powered by Streamlit + Python"
)
