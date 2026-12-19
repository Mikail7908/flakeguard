"""FlakeGuard - flaky-test risk dashboard (prototype).

Run:  streamlit run app.py
Shows out-of-fold predictions only: every score is for a test the model did NOT train on.
"""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

OUT = Path(__file__).resolve().parent / "outputs"
THRESHOLD = 0.5

st.set_page_config(page_title="FlakeGuard", page_icon="🧪", layout="wide")


@st.cache_data
def load():
    pred = pd.read_csv(OUT / "predictions.csv")
    metrics = json.loads((OUT / "metrics.json").read_text())
    baseline = json.loads((OUT / "baseline.json").read_text())
    triage_path = OUT / "triage.json"
    triage = json.loads(triage_path.read_text()) if triage_path.exists() else {}
    triage = dict(triage)  # copy: the tab pops metadata, and cached data must not be mutated
    return pred, metrics, baseline, triage


pred, metrics, baseline, triage = load()
rf_cv = metrics["Random forest (FlakeGuard)"]["cv"]

st.title("🧪 FlakeGuard")
st.caption("Predicting flaky tests from code and coverage features, without rerunning them. "
           "Prototype trained on the FlakeFlagger dataset (Alshammari et al., 2021): 26,619 tests from 27 open-source Java projects.")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Precision", f"{rf_cv['precision']:.0%}", help="Of tests flagged, share that really are flaky")
c2.metric("Recall", f"{rf_cv['recall']:.0%}", help="Of flaky tests, share FlakeGuard catches")
c3.metric("F1 score", f"{rf_cv['f1']:.2f}")
c4.metric("Reruns needed to match", f"{baseline['reruns_needed_to_match_flakeguard']:,}",
          help="Full-suite reruns a rerun-based approach needs to find as many flaky tests")

tab_risk, tab_why, tab_rerun, tab_ai, tab_value = st.tabs(
    ["🎯 Risky tests", "🔍 Why flagged?", "⚖️ Rerun vs predict", "🤖 AI root-cause triage", "💷 Business value"])

with tab_risk:
    projects = sorted(pred.project.unique(), key=lambda p: -pred.loc[pred.project == p, "label"].sum())
    project = st.selectbox("Repository", projects, index=0)
    sub = pred[pred.project == project].sort_values("risk", ascending=False)
    flagged = sub[sub.risk >= THRESHOLD]
    a, b, c, d = st.columns(4)
    a.metric("Tests in repo", f"{len(sub):,}")
    b.metric("Confirmed flaky (ground truth)", int(sub.label.sum()),
             help="Really flaky according to the public dataset's 10,000 reruns")
    c.metric("Caught by FlakeGuard", int(flagged.label.sum()),
             help="Confirmed flaky tests that FlakeGuard flagged")
    d.metric("Total flagged", len(flagged),
             help="Everything FlakeGuard flagged; the difference from 'Caught' is false alarms")
    show = sub.head(25).assign(
        Test=lambda d: d.testClassName.str.split(".").str[-1] + "." + d.testMethodName,
        Risk=lambda d: d.risk,
        Flagged=lambda d: (d.risk >= THRESHOLD).map({True: "⚠️ yes", False: ""}),
        Confirmed=lambda d: d.label.map({1: "✅ flaky", 0: "-"}),
        **{"Observed failure rate": lambda d: d.flake_rate.map(lambda r: "" if pd.isna(r) or r == 0 else f"1 in {round(1 / r):,}")},
    )[["Test", "Risk", "Flagged", "Confirmed", "Observed failure rate"]]
    st.dataframe(show, hide_index=True, use_container_width=True,
                 column_config={"Risk": st.column_config.ProgressColumn("Risk score", min_value=0, max_value=1, format="%.2f")})
    st.caption("Ground truth = flagged by iDFlakies/DeFlaker or both passed and failed across 10,000 reruns.")

with tab_why:
    st.subheader("What makes a test look flaky?")
    st.image(str(OUT / "feature_importance.png"), use_container_width=True)
    st.markdown("Long-running tests that touch many production classes, in code that changes often, are "
                "the strongest signals. This matches the FlakeFlagger findings and gives developers a reason, not just a score.")

with tab_rerun:
    st.subheader("Finding flaky tests: rerunning vs predicting")
    st.image(str(OUT / "rerun_vs_ml.png"), use_container_width=True)
    st.markdown(
        f"* Half of flaky tests fail less than **1 in {baseline['runs_to_expect_first_failure_at_median']}** runs.\n"
        f"* **{baseline['share_never_failed_in_10000_reruns']:.0%}** never failed in 10,000 reruns (order-dependent), "
        f"yet FlakeGuard still flags **{baseline['flakeguard_recall_on_never_failed']:.0%}** of them.\n"
        f"* Matching FlakeGuard's recall by rerunning would take about **{baseline['cpu_hours_needed_to_match_flakeguard']:,} CPU-hours**.")
    st.info("Caveat: these figures are for projects the model has seen. On a brand-new repository with no history, "
            "accuracy drops sharply, so FlakeGuard is trained on each organisation's own CI history.")

with tab_ai:
    st.subheader("Generative AI: explain the likely root cause")
    if not triage:
        st.warning("No triage results yet. Run `python src/llm_triage.py` with an Anthropic API key.")
    else:
        provenance = triage.pop("_generated_by", None)
        name = st.selectbox("Flagged test", list(triage))
        t = triage[name]
        left, right = st.columns([1.1, 1])
        left.code(t["source"], language="java")
        with right:
            st.markdown(f"**Root cause:** `{t['category']}` · confidence **{t['confidence']}**")
            st.markdown(f"**Evidence:** {t['evidence']}")
            st.markdown(f"**Suggested fix:** {t['suggested_fix']}")
            st.markdown("**Draft PR comment:**")
            st.info(t["pr_comment"])
        st.caption("Categories follow the flaky-test root-cause taxonomy of Luo et al. (2014). A developer reviews every suggestion."
                   + (f" Results generated by {provenance}." if provenance else ""))

with tab_value:
    st.subheader("Estimated annual value for one engineering team")
    st.caption("Every input is an assumption you can change. Defaults are illustrative, not measured.")
    l, r = st.columns(2)
    failures = l.slider("Flaky CI failures per week", 1, 100, 20)
    investigate = l.slider("Developer minutes lost per flaky failure", 5, 120, 30)
    rate = l.slider("Loaded developer cost (£/hour)", 25, 120, 45)
    pipeline = r.slider("Pipeline rerun length (minutes)", 5, 90, 20)
    ci_cost = r.number_input("CI cost (£ per runner-minute)", 0.0, 1.0, 0.01, step=0.005, format="%.3f")
    weeks = r.slider("Working weeks per year", 40, 52, 46)

    recall, precision = rf_cv["recall"], rf_cv["precision"]
    dev_cost = failures * investigate / 60 * rate * weeks
    ci = failures * pipeline * ci_cost * weeks
    prevented = recall * (dev_cost + ci)
    fp_review = failures * recall * (1 - precision) / precision * (15 / 60) * rate * weeks
    net = prevented - fp_review
    hours = recall * failures * investigate / 60 * weeks

    m1, m2, m3 = st.columns(3)
    m1.metric("Current annual cost of flakiness", f"£{dev_cost + ci:,.0f}")
    m2.metric("Net annual saving with FlakeGuard", f"£{net:,.0f}")
    m3.metric("Developer hours returned per year", f"{hours:,.0f}")
    st.caption(f"Saving = recall ({recall:.0%}) × (developer time + CI reruns) − 15 min review per false alarm "
               f"(precision {precision:.0%}). Excludes harder-to-price benefits: trust in CI, faster releases, lower carbon from fewer reruns.")

st.divider()
with st.expander("CI history features (synthetic sample, pseudonymised at ingestion)"):
    ci_path = OUT / "ci_features.csv"
    if ci_path.exists():
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
        from ingest_ci import dashboard_view  # allow-list: per-test columns only

        st.dataframe(dashboard_view(pd.read_csv(ci_path)), hide_index=True, width="stretch")
        st.caption("One row per test, never per developer. Names, emails and usernames are replaced by keyed "
                   "pseudonyms when CI history is ingested and are not used as features, so they cannot "
                   "appear here (src/ingest_ci.py). The data in data/sample_ci/ is synthetic.")
    else:
        st.caption("Run `python src/ingest_ci.py` to derive features from CI history.")
