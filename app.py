"""FlakeGuard - flaky-test risk dashboard (prototype).

Run:  streamlit run app.py
Shows out-of-fold predictions only: every score is for a test the model did NOT train on.
"""
import json
import re
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

OUT = Path(__file__).resolve().parent / "outputs"
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from guard import validate_output  # noqa: E402

THRESHOLD = 0.5
TRIAGE_SOURCES = {  # file -> label; the local small model is the default
    "triage_local.json": "Local model, 3B (default)",
    "triage_local_1.5b.json": "Local model, 1.5B",
    "triage.json": "Frontier API model (cached, 001)",
}

st.set_page_config(page_title="FlakeGuard", page_icon="🧪", layout="wide")


@st.cache_data
def load():
    pred = pd.read_csv(OUT / "predictions.csv")
    metrics = json.loads((OUT / "metrics.json").read_text())
    baseline = json.loads((OUT / "baseline.json").read_text())
    triage = {f: json.loads((OUT / f).read_text()) for f in TRIAGE_SOURCES if (OUT / f).exists()}
    return pred, metrics, baseline, triage


@st.cache_data
def load_generalisation():
    """002 cross-project results; empty dicts if the experiments have not been run."""
    read = lambda name: json.loads((OUT / name).read_text()) if (OUT / name).exists() else {}
    return read("warm_start.json"), read("lopo_tuning.json")


pred, metrics, baseline, triage = load()
warm, tuning = load_generalisation()


def md_escape(text: str) -> str:
    """Show model text literally: no links, images, emphasis or headings from Markdown."""
    return re.sub(r"([\\`*_{}\[\]()<>#+!|~])", r"\\\1", text)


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

tab_risk, tab_why, tab_rerun, tab_gen, tab_ai, tab_value = st.tabs(
    ["🎯 Risky tests", "🔍 Why flagged?", "⚖️ Rerun vs predict", "🧭 Generalisation",
     "🤖 AI root-cause triage", "💷 Business value"])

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
            "accuracy drops sharply; the Generalisation tab measures how much of a repo's own history fixes that.")

with tab_gen:
    st.subheader("Does FlakeGuard work on a repository it has never seen?")
    if not warm:
        st.warning("No generalisation results yet. Run `python src/lopo_tuning.py` then `python src/warm_start.py`.")
    else:
        labels = list(warm["configs"])
        label = st.radio("Model", labels, index=0, horizontal=True,
                         help="001 model = random forest exactly as in assessment 001 (threshold 0.5). "
                              "002 model = same forest, threshold tuned per project on the other projects "
                              "(see table below).")
        by_k = list(warm["configs"][label]["by_k"].values())
        k0, kmax = by_k[0], by_k[-1]
        a, b, c = st.columns(3)
        a.metric("F1 on a brand-new repo (k = 0%)", f"{k0['f1_mean']:.2f}")
        b.metric(f"F1 after labelling {kmax['k']:.0%} of its tests", f"{kmax['f1_mean']:.2f}",
                 delta=f"{kmax['f1_mean'] - k0['f1_mean']:+.2f}")
        c.metric("Known projects (001, 10-fold CV)", f"{rf_cv['f1']:.2f}",
                 help="Upper reference: tests from the same project in training and test")
        st.image(str(OUT / "warm_start.png"), use_container_width=True)
        table = pd.DataFrame([{
            "Own tests used for training": f"{s['k']:.0%}",
            "Pooled F1": f"{s['f1_mean']:.3f} ± {s['f1_sd']:.3f}",
            "Precision": f"{s['precision_mean']:.3f}",
            "Recall": f"{s['recall_mean']:.3f}",
            "PR-AUC": f"{s['pr_auc_mean']:.3f}",
            "Median per-project F1": f"{s['per_project_f1_median']:.3f}",
        } for s in by_k])
        st.dataframe(table, hide_index=True, use_container_width=True)
        st.info("Read both columns. Pooled F1 counts every flaky test once, so three large projects holding 44% "
                "of all flaky tests dominate it. Median per-project F1 gives each project one vote and is what a "
                "typical repository sees; projects with fewer than 5 flaky tests cannot be scored meaningfully.")
        st.caption(f"Each project in turn is held out; the model trains on the other projects plus k% of that "
                   f"project's labelled tests and is scored on a fixed 60% it never saw. "
                   f"{len(warm['seeds'])} random seeds; ± is the seed-to-seed standard deviation.")
        if tuning:
            st.markdown("**What else was tried on unseen projects (leave-one-project-out, no warm start)**")
            rows = [{"Configuration": n,
                     "F1 @ 0.5": round(cfg["lopo_threshold_0.5"]["f1"], 3),
                     "F1 @ tuned threshold": round(cfg["lopo_threshold_tuned"]["f1"], 3),
                     "PR-AUC": round(cfg["lopo_threshold_0.5"]["pr_auc"], 3),
                     "Inner-validation F1": round(cfg["inner_validation_f1_mean"], 3)}
                    for n, cfg in tuning["configs"].items()]
            st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
            st.caption("Tuned threshold = chosen per held-out project from the precision-recall curve of "
                       "out-of-fold predictions on the other projects only, so no held-out label is used. "
                       f"Selected on inner validation: {tuning['selected']['config']}.")

with tab_ai:
    st.subheader("Generative AI: explain the likely root cause")
    if not triage:
        st.warning("No triage results yet. Run `ollama serve`, `ollama pull qwen2.5-coder:3b`, then `python src/llm_triage.py`.")
    else:
        source_file = st.radio("Triage model", list(triage), format_func=TRIAGE_SOURCES.get, horizontal=True)
        results = triage[source_file]
        meta = results.get("_meta", {})
        model = meta.get("model") or results.get("_generated_by", "unknown model")
        tests = [k for k in results if not k.startswith("_")]
        name = st.selectbox("Flagged test", tests)
        t = results[name]

        # Re-validate at display time too: a cached or edited file must pass the same checks.
        fields = {k: t.get(k) for k in ("category", "confidence", "evidence", "suggested_fix", "pr_comment")}
        shown = validate_output(json.dumps(fields), t.get("source", "")) if None not in fields.values() else None
        status = t.get("status", "ok")
        if shown is None or not shown.passed:
            status = "needs-human-review"
        reasons = t.get("review_reasons") or (shown.errors if shown else ["no validated output"])
        red = t.get("redaction")

        m1, m2, m3, m4 = st.columns([1.7, 1, 1, 1])
        m1.metric("Model", model.split("/")[-1], help=f"backend: {meta.get('backend', 'anthropic API (001)')}")
        m2.metric("Latency", f"{t['latency_s']:.1f} s" if t.get("latency_s") is not None else "n/a",
                  help="Wall-clock time for this test" + (f"; {t.get('prompt_tokens')} prompt + "
                                                          f"{t.get('output_tokens')} output tokens" if t.get("prompt_tokens") else ""))
        m3.metric("Redaction", f"{red['count']} removed" if red else "not recorded",
                  help=(red or {}).get("summary", "Generated before the redaction step existed"))
        # The validator's own verdict; a valid answer can still be withheld because of the input signals.
        valid = t.get("validation", {}).get("passed", bool(shown and shown.passed))
        m4.metric("Output validation", "passed" if valid else "rejected",
                  help="Schema, enum, length limits; no URLs, shell commands, links or HTML")

        left, right = st.columns([1.1, 1])
        left.caption("Code as sent to the model (after redaction)" if red else "Code")
        left.code(t["source"], language="java")
        with right:
            if status == "ok":
                tr = shown.triage
                st.markdown(f"**Root cause:** `{tr.category}` · confidence **{tr.confidence}**")
                st.markdown(f"**Evidence:** {md_escape(tr.evidence)}")
                st.markdown(f"**Suggested fix:** {md_escape(tr.suggested_fix)}")
                st.markdown("**Draft PR comment:**")
                st.info(md_escape(tr.pr_comment))
            else:
                st.warning("**Needs human review.** The model's suggestion is withheld because:\n\n"
                           + "\n".join(f"* {md_escape(r)}" for r in reasons))
                if t.get("injection_signals"):
                    st.caption("Instruction-like text found in the test code:")
                    st.code("\n".join(t["injection_signals"]), language=None)
        st.caption("Categories follow the flaky-test root-cause taxonomy of Luo et al. (2014). Suggestions are text for a "
                   "developer to review; FlakeGuard never applies, runs or posts them automatically.")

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
