"""Retail bank analytics dashboard (stage 7).

Run locally:   streamlit run dashboard/app.py
Data:          dashboard/data/*.csv (created by `python -m bankanalytics.export_dashboard_data`)
               reports/ab_test/*.csv (created by `python -m bankanalytics.ab_test`)
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "dashboard" / "data"
AB = ROOT / "reports" / "ab_test"
REPORT_DATE = "2026-06-30"

BLUE = "#1f5aa6"
RED = "#d1495b"
GREY = "#9aa5b1"
SEGMENT_ORDER = ["Mass", "Affluent", "Premium"]
RFM_ORDER = ["Champions", "Loyal", "Potential Loyalists", "New / Promising", "Need Attention",
             "At Risk", "Can't Lose Them", "Hibernating", "Lost"]

st.set_page_config(page_title="Retail Bank Analytics", page_icon="🏦", layout="wide")


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------
@st.cache_data
def load() -> dict[str, pd.DataFrame]:
    d = {
        "loans": pd.read_csv(DATA / "loans.csv", parse_dates=["issue_date"]),
        "clients": pd.read_csv(DATA / "clients.csv", parse_dates=["registration_month"]),
        "portfolio": pd.read_csv(DATA / "portfolio_monthly.csv", parse_dates=["report_month"]),
        "activity": pd.read_csv(DATA / "activity_monthly.csv", parse_dates=["activity_month"]),
        "cohorts": pd.read_csv(DATA / "cohort_retention.csv", parse_dates=["cohort_month"]),
        "vintage": pd.read_csv(DATA / "vintage_curves.csv", parse_dates=["issue_quarter"]),
    }
    for name in ["primary", "secondary", "segments", "srm", "balance", "impact"]:
        path = AB / f"{name}.csv"
        d[f"ab_{name}"] = pd.read_csv(path) if path.exists() else pd.DataFrame()
    return d


def fmt_rub(x: float) -> str:
    if abs(x) >= 1e9:
        return f"{x / 1e9:,.2f}B RUB"
    if abs(x) >= 1e6:
        return f"{x / 1e6:,.1f}M RUB"
    return f"{x:,.0f} RUB"


def pct(x: float, digits: int = 1) -> str:
    return f"{x * 100:.{digits}f}%"


data = load()
loans_all, clients_all = data["loans"], data["clients"]

# ---------------------------------------------------------------------------
# Sidebar filters
# ---------------------------------------------------------------------------
st.sidebar.title("🏦 Filters")
st.sidebar.caption(f"Report date: {REPORT_DATE}")
products = st.sidebar.multiselect("Product", sorted(loans_all["product_type"].unique()))
segments = st.sidebar.multiselect("Bank segment", SEGMENT_ORDER)
districts = st.sidebar.multiselect("Federal district", sorted(clients_all["federal_district"].unique()))
channels = st.sidebar.multiselect("Acquisition channel", sorted(clients_all["acquisition_channel"].unique()))
st.sidebar.markdown("---")
st.sidebar.caption("Synthetic data. Source code: SQL (PostgreSQL) + Python. "
                   "Product filter applies to loan views only.")


def apply_filters(df: pd.DataFrame, use_product: bool = True) -> pd.DataFrame:
    out = df
    if use_product and products and "product_type" in out:
        out = out[out["product_type"].isin(products)]
    if segments and "bank_segment" in out:
        out = out[out["bank_segment"].isin(segments)]
    if districts and "federal_district" in out:
        out = out[out["federal_district"].isin(districts)]
    if channels and "acquisition_channel" in out:
        out = out[out["acquisition_channel"].isin(channels)]
    return out


loans = apply_filters(loans_all)
clients = apply_filters(clients_all, use_product=False)

st.title("Retail Bank: Customer Base & Credit Portfolio")
tabs = st.tabs(["📊 Overview", "👥 Customers & retention", "🎯 RFM segments",
                "💳 Credit portfolio", "⚠️ Delinquency", "🧪 A/B test"])

# ---------------------------------------------------------------------------
# 1. Overview
# ---------------------------------------------------------------------------
with tabs[0]:
    live = loans[loans["balance_now"] > 0]
    portfolio = live["balance_now"].sum()
    npl = live.loc[live["is_npl_now"], "balance_now"].sum() / portfolio if portfolio else 0
    seasoned = loans[loans["has_12m_history"]]
    bad12 = seasoned["bad_12m"].mean() if len(seasoned) else 0

    c = st.columns(6)
    c[0].metric("Clients", f"{len(clients):,}")
    c[1].metric("Active card users (90 days)", pct(clients["is_active_90d"].mean()))
    c[2].metric("Loan portfolio", fmt_rub(portfolio))
    c[3].metric("Active loans", f"{len(live):,}")
    c[4].metric("NPL 90+", pct(npl, 2))
    c[5].metric("Bad rate 12m", pct(bad12, 2))

    left, right = st.columns(2)
    with left:
        st.subheader("Portfolio and NPL over time")
        p = data["portfolio"]
        if products:
            p = p[p["product_type"].isin(products)]
        m = p.groupby("report_month")[["balance", "balance_90plus"]].sum().reset_index()
        m["npl_pct"] = m["balance_90plus"] / m["balance"] * 100
        fig = go.Figure()
        fig.add_bar(x=m["report_month"], y=m["balance"] / 1e6, name="Portfolio, M RUB", marker_color="#c6dbef")
        fig.add_scatter(x=m["report_month"], y=m["npl_pct"], name="NPL 90+, %", yaxis="y2",
                        line={"color": RED, "width": 2.5})
        fig.update_layout(yaxis={"title": "M RUB"}, yaxis2={"title": "NPL, %", "overlaying": "y", "side": "right"},
                          legend={"orientation": "h", "y": 1.1}, height=380, margin={"t": 30})
        st.plotly_chart(fig, width="stretch")
    with right:
        st.subheader("Portfolio structure by product")
        by_prod = (live.groupby("product_type")["balance_now"].sum() / 1e6).reset_index()
        fig = px.pie(by_prod, names="product_type", values="balance_now", hole=0.55,
                     color_discrete_sequence=px.colors.sequential.Blues_r)
        fig.update_traces(texttemplate="%{label}<br>%{percent}")
        fig.update_layout(showlegend=False, height=380, margin={"t": 30})
        st.plotly_chart(fig, width="stretch")

    st.subheader("Card activity: monthly active clients")
    a = data["activity"]
    if segments:
        a = a[a["bank_segment"].isin(segments)]
    fig = px.area(a, x="activity_month", y="active_clients", color="bank_segment",
                  category_orders={"bank_segment": SEGMENT_ORDER},
                  color_discrete_map={"Mass": "#9ecae1", "Affluent": "#3182bd", "Premium": "#08306b"})
    fig.update_layout(height=320, xaxis_title=None, yaxis_title="Active clients", legend_title=None)
    st.plotly_chart(fig, width="stretch")

# ---------------------------------------------------------------------------
# 2. Customers & retention
# ---------------------------------------------------------------------------
with tabs[1]:
    c1, c2, c3 = st.columns(3)
    c1.metric("Median income", fmt_rub(clients["monthly_income"].median()))
    c2.metric("Salary clients", pct(clients["is_salary_client"].mean()))
    c3.metric("Clients with a deposit", pct(clients["has_deposit"].mean()))

    left, right = st.columns(2)
    with left:
        st.subheader("New clients per year by channel")
        g = clients.groupby(["registration_year", "acquisition_channel"]).size().reset_index(name="clients")
        fig = px.bar(g, x="registration_year", y="clients", color="acquisition_channel",
                     color_discrete_sequence=px.colors.qualitative.Safe)
        fig.update_layout(height=360, xaxis_title=None, legend_title=None)
        st.plotly_chart(fig, width="stretch")
    with right:
        st.subheader("Clients by federal district")
        g = clients.groupby("federal_district").size().sort_values().reset_index(name="clients")
        fig = px.bar(g, x="clients", y="federal_district", orientation="h", color_discrete_sequence=[BLUE])
        fig.update_layout(height=360, yaxis_title=None)
        st.plotly_chart(fig, width="stretch")

    st.subheader("Cohort retention: share of clients with card activity N months after joining")
    coh = data["cohorts"]
    years = sorted(coh["cohort_month"].dt.year.unique())
    year = st.select_slider("Cohort year", options=years, value=years[-2])
    m = coh[(coh["cohort_month"].dt.year == year) & (coh["month_number"] <= 18)]
    matrix = m.pivot(index="cohort_month", columns="month_number", values="retention_rate") * 100
    matrix.index = matrix.index.strftime("%Y-%m")
    fig = px.imshow(matrix, color_continuous_scale="Blues", zmin=0, zmax=100, aspect="auto",
                    text_auto=".0f", labels={"x": "Months since registration", "y": "Cohort", "color": "%"})
    fig.update_layout(height=420)
    st.plotly_chart(fig, width="stretch")
    st.caption("Retention is computed for all clients (filters do not apply to this chart). "
               "Month 0 is a partial month, so it is lower than month 1.")

# ---------------------------------------------------------------------------
# 3. RFM
# ---------------------------------------------------------------------------
with tabs[2]:
    rfm = clients.dropna(subset=["rfm_segment"])
    seg = rfm.groupby("rfm_segment").agg(clients=("client_id", "count"),
                                         turnover=("monetary_24m", "sum"),
                                         recency=("recency_days", "mean")).reindex(RFM_ORDER).dropna()
    seg["share_clients"] = seg["clients"] / seg["clients"].sum() * 100
    seg["share_turnover"] = seg["turnover"] / seg["turnover"].sum() * 100

    at_risk = rfm[rfm["rfm_segment"].isin(["At Risk", "Can't Lose Them"])]
    c = st.columns(4)
    champ = seg.loc["Champions"] if "Champions" in seg.index else None
    c[0].metric("Champions", f"{int(champ['clients']):,}" if champ is not None else "0",
                f"{champ['share_turnover']:.0f}% of turnover" if champ is not None else None, delta_color="off")
    c[1].metric("Valuable clients slipping away", f"{len(at_risk):,}", "At Risk + Can't Lose Them", delta_color="off")
    c[2].metric("Their 24-month turnover", fmt_rub(at_risk["monetary_24m"].sum()))
    c[3].metric("Lost clients", pct((rfm["rfm_segment"] == "Lost").mean()))

    left, right = st.columns([3, 2])
    with left:
        st.subheader("Share of clients vs share of card turnover")
        long = seg.reset_index().melt(id_vars="rfm_segment", value_vars=["share_clients", "share_turnover"],
                                      var_name="metric", value_name="pct")
        long["metric"] = long["metric"].map({"share_clients": "% of clients", "share_turnover": "% of turnover"})
        fig = px.bar(long, x="pct", y="rfm_segment", color="metric", barmode="group", orientation="h",
                     color_discrete_sequence=["#9ecae1", BLUE], category_orders={"rfm_segment": RFM_ORDER})
        fig.update_layout(height=430, yaxis_title=None, xaxis_title="%", legend_title=None)
        st.plotly_chart(fig, width="stretch")
    with right:
        st.subheader("RFM segment by channel")
        g = (rfm.groupby(["acquisition_channel", "rfm_segment"]).size()
             / rfm.groupby("acquisition_channel").size()).reset_index(name="share")
        g["share"] *= 100
        fig = px.bar(g, x="acquisition_channel", y="share", color="rfm_segment",
                     category_orders={"rfm_segment": RFM_ORDER},
                     color_discrete_sequence=px.colors.sequential.Blues_r + ["#d9d9d9", "#bdbdbd"])
        fig.update_layout(height=430, xaxis_title=None, yaxis_title="% of clients", legend_title=None)
        st.plotly_chart(fig, width="stretch")

    st.subheader("Retention priority list: valuable clients who stopped using the card")
    top = at_risk.sort_values("monetary_24m", ascending=False).head(50)[
        ["client_id", "rfm_segment", "recency_days", "frequency_24m", "monetary_24m", "bank_segment",
         "acquisition_channel", "is_salary_client", "has_deposit"]]
    st.dataframe(top, hide_index=True, width="stretch",
                 column_config={"monetary_24m": st.column_config.NumberColumn("Turnover 24m, RUB", format="%.0f")})

# ---------------------------------------------------------------------------
# 4. Credit portfolio
# ---------------------------------------------------------------------------
with tabs[3]:
    live = loans[loans["balance_now"] > 0]
    st.subheader(f"Portfolio by days past due at {REPORT_DATE}")
    buckets = ["0", "1-30", "31-60", "61-90", "90+"]
    t = live.pivot_table(index="product_type", columns="dpd_bucket_now", values="balance_now",
                         aggfunc="sum", fill_value=0).reindex(columns=buckets, fill_value=0)
    share = t.div(t.sum(axis=1), axis=0) * 100
    share.columns = ["Current", "1-30", "31-60", "61-90", "90+ (NPL)"]
    share.insert(0, "Balance, M RUB", t.sum(axis=1) / 1e6)
    st.dataframe(share.style.format("{:.1f}").background_gradient(subset=["90+ (NPL)"], cmap="Reds"),
                 width="stretch")

    left, right = st.columns(2)
    with left:
        st.subheader("Issued volume by year and product")
        g = loans.groupby(["issue_year", "product_type"])["amount"].sum().reset_index()
        g["amount"] /= 1e6
        fig = px.bar(g, x="issue_year", y="amount", color="product_type",
                     color_discrete_sequence=px.colors.qualitative.Safe)
        fig.update_layout(height=380, xaxis_title=None, yaxis_title="M RUB", legend_title=None)
        st.plotly_chart(fig, width="stretch")
    with right:
        st.subheader("Vintage curves: cumulative 90+ default rate")
        v = data["vintage"].copy()
        v["issue_year"] = v["issue_quarter"].dt.year
        v = v[v["mob"] <= 24]
        g = v.groupby(["issue_year", "mob"]).agg(loans=("loans", "sum"), d=("cumulative_defaults", "sum"))
        g = g.reset_index()
        counts = v.groupby(["issue_year", "mob"])["issue_quarter"].nunique().reset_index(name="q")
        full = v.groupby("issue_year")["issue_quarter"].nunique().rename("q_total")
        g = g.merge(counts, on=["issue_year", "mob"]).merge(full, on="issue_year")
        g = g[(g["q"] == g["q_total"]) & (g["issue_year"] < 2026)]
        g["default_pct"] = g["d"] / g["loans"] * 100
        fig = px.line(g, x="mob", y="default_pct", color=g["issue_year"].astype(str),
                      color_discrete_sequence=px.colors.sequential.Viridis)
        fig.update_layout(height=380, xaxis_title="Months on book", yaxis_title="%", legend_title="Issue year")
        st.plotly_chart(fig, width="stretch")
        st.caption("Vintage curves use all loans (filters do not apply).")

    st.subheader("Credit losses by product")
    loss = loans.groupby("product_type").agg(issued=("amount", "sum"), written_off=("writeoff_amount", "sum"),
                                             recovered=("recovered_amount", "sum"))
    loss["Recovery rate, %"] = loss["recovered"] / loss["written_off"].where(loss["written_off"] > 0) * 100
    loss["Net loss rate, %"] = (loss["written_off"] - loss["recovered"]) / loss["issued"] * 100
    loss[["issued", "written_off", "recovered"]] /= 1e6
    loss.columns = ["Issued, M RUB", "Written off, M RUB", "Recovered, M RUB", "Recovery rate, %",
                    "Net loss rate, %"]
    st.dataframe(loss.sort_values("Net loss rate, %", ascending=False).style.format("{:.1f}"),
                 width="stretch")

# ---------------------------------------------------------------------------
# 5. Delinquency
# ---------------------------------------------------------------------------
with tabs[4]:
    s = loans[loans["has_12m_history"]]
    st.info("**Bad rate 12m** = share of loans that reached 90+ days past due within 12 months after issue. "
            "Only loans issued before 2025-07-01 are used, so every loan has a full year of history.")

    def bad_rate(by: str, min_loans: int = 50) -> pd.DataFrame:
        g = s.groupby(by).agg(loans=("loan_id", "count"), bad_rate=("bad_12m", "mean")).reset_index()
        g = g[g["loans"] >= min_loans]
        g["bad_rate"] *= 100
        return g

    def bar(df: pd.DataFrame, x: str, title: str, sort: bool = False, horizontal: bool = False) -> None:
        if sort:
            df = df.sort_values("bad_rate")
        avg = s["bad_12m"].mean() * 100
        if horizontal:
            fig = px.bar(df, x="bad_rate", y=x, orientation="h", text=df["bad_rate"].round(1),
                         hover_data=["loans"], color_discrete_sequence=[BLUE])
            fig.add_vline(x=avg, line_dash="dash", line_color=RED, annotation_text=f"avg {avg:.1f}%")
            fig.update_layout(yaxis_title=None, xaxis_title="Bad rate 12m, %")
        else:
            fig = px.bar(df, x=x, y="bad_rate", text=df["bad_rate"].round(1), hover_data=["loans"],
                         color_discrete_sequence=[BLUE])
            fig.add_hline(y=avg, line_dash="dash", line_color=RED, annotation_text=f"avg {avg:.1f}%")
            fig.update_layout(xaxis_title=None, yaxis_title="Bad rate 12m, %")
        fig.update_layout(title=title, height=360, margin={"t": 50})
        st.plotly_chart(fig, width="stretch")

    if len(s) == 0:
        st.warning("No loans for the selected filters.")
    else:
        c1, c2 = st.columns(2)
        with c1:
            bar(bad_rate("product_type"), "product_type", "By product", sort=True, horizontal=True)
        with c2:
            bar(bad_rate("acquisition_channel"), "acquisition_channel", "By acquisition channel",
                sort=True, horizontal=True)
        c1, c2 = st.columns(2)
        with c1:
            g = bad_rate("score_band")
            g["score_band"] = g["score_band"].str.split(". ", n=1).str[-1]
            bar(g, "score_band", "By credit bureau score")
        with c2:
            g = bad_rate("dti_band")
            g["dti_band"] = g["dti_band"].str.split(". ", n=1).str[-1]
            bar(g, "dti_band", "By debt-to-income")
        c1, c2 = st.columns(2)
        with c1:
            g = bad_rate("income_band")
            g["income_band"] = g["income_band"].str.split(". ", n=1).str[-1]
            bar(g, "income_band", "By monthly income, RUB")
        with c2:
            s = s.assign(amount_band=pd.qcut(s["amount"], 5, labels=["Q1 smallest", "Q2", "Q3", "Q4",
                                                                     "Q5 largest"]))
            bar(bad_rate("amount_band"), "amount_band", "By loan amount quintile")
        bar(bad_rate("region", min_loans=100), "region", "By region (100+ loans)", sort=True, horizontal=True)

# ---------------------------------------------------------------------------
# 6. A/B test
# ---------------------------------------------------------------------------
with tabs[5]:
    p, sec, segs = data["ab_primary"], data["ab_secondary"], data["ab_segments"]
    if p.empty:
        st.warning("Run `python -m bankanalytics.ab_test` to create the A/B test results.")
    else:
        p, sec = p.iloc[0], sec.iloc[0]
        st.markdown("**Campaign:** push notification with a personal credit card rate, March 2026. "
                    "Active clients without a credit card were randomly split 50/50. "
                    "**Metric:** opened a credit card within 30 days. *(Filters do not apply.)*")
        c = st.columns(5)
        c[0].metric("Control conversion", pct(p["control_rate"], 2))
        c[1].metric("Treatment conversion", pct(p["treatment_rate"], 2),
                    f"{p['abs_diff'] * 100:+.2f} p.p.")
        c[2].metric("Relative lift", f"{p['rel_lift'] * 100:+.1f}%")
        c[3].metric("p-value", f"{p['p_value']:.4f}")
        c[4].metric("Spend per client", f"{sec['treatment_mean']:,.0f} RUB",
                    f"{sec['rel_lift'] * 100:+.0f}% vs control")
        verdict = "significant ✅" if p["p_value"] < 0.05 else "not significant"
        st.success(f"Uplift {p['abs_diff'] * 100:+.2f} p.p., 95% CI [{p['ci_low'] * 100:+.2f}; "
                   f"{p['ci_high'] * 100:+.2f}] p.p. The effect is {verdict} at α = 0.05. "
                   f"Test power: {p['power']:.0%}.")

        st.subheader("Effect by segment (Holm-adjusted p-values)")
        rows = [("All clients", p["abs_diff"], p["ci_low"], p["ci_high"], p["p_value"])]
        rows += [(r.segment, r.abs_diff, r.ci_low, r.ci_high, r.p_value_holm) for r in segs.itertuples()]
        fig = go.Figure()
        for label, d, lo, hi, pv in rows:
            fig.add_trace(go.Scatter(
                x=[d * 100], y=[label], mode="markers",
                marker={"size": 12, "color": BLUE if lo > 0 else GREY},
                error_x={"type": "data", "symmetric": False, "array": [(hi - d) * 100], "arrayminus": [(d - lo) * 100]},
                name=label, hovertemplate=f"{label}: %{{x:.2f}} p.p., p={pv:.3f}<extra></extra>"))
        fig.add_vline(x=0, line_color="black")
        fig.update_layout(showlegend=False, height=330, xaxis_title="Uplift, p.p. (95% CI)",
                          yaxis={"autorange": "reversed"})
        st.plotly_chart(fig, width="stretch")

        show = segs[["segment", "control_n", "treatment_n", "control_rate", "treatment_rate", "abs_diff",
                     "p_value_holm", "power", "n_needed_per_group"]].copy()
        for col in ["control_rate", "treatment_rate", "abs_diff", "power"]:
            show[col] = show[col] * 100
        st.dataframe(show, hide_index=True, width="stretch", column_config={
            "control_rate": st.column_config.NumberColumn("Control, %", format="%.2f"),
            "treatment_rate": st.column_config.NumberColumn("Treatment, %", format="%.2f"),
            "abs_diff": st.column_config.NumberColumn("Uplift, p.p.", format="%+.2f"),
            "p_value_holm": st.column_config.NumberColumn("p (Holm)", format="%.3f"),
            "power": st.column_config.NumberColumn("Power, %", format="%.0f"),
            "n_needed_per_group": st.column_config.NumberColumn("Clients per group needed", format="%.0f"),
        })
        st.markdown("**Recommendation:** roll out to the Mass segment for clients with a bureau score of 600+ "
                    "and DTI below 50%. Affluent and Premium need a larger test before a decision.")
