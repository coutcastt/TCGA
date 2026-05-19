"""
TCGA-BRCA Survival Prediction Dashboard
========================================
Interactive Streamlit dashboard for exploring survival model results.
"""
import os
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

BASE = os.path.dirname(os.path.abspath(__file__))
TABLES = os.path.join(BASE, "results", "tables")
FIGURES = os.path.join(BASE, "results", "figures")
DATA = os.path.join(BASE, "data", "processed")

st.set_page_config(
    page_title="TCGA-BRCA Survival Prediction",
    page_icon="\U0001f9ec",
    layout="wide",
)


@st.cache_data
def load_data():
    required_files = {
        "comparison": (os.path.join(TABLES, "final_model_comparison.csv"), "csv"),
        "pathway_coef": (os.path.join(TABLES, "pathway_cox_coefficients.csv"), "csv"),
        "gene_coef": (os.path.join(TABLES, "gene_cox_coefficients.csv"), "csv"),
        "rsf_path_imp": (os.path.join(TABLES, "rsf_pathway_importance.csv"), "csv"),
        "rsf_gene_imp": (os.path.join(TABLES, "rsf_gene_importance.csv"), "csv"),
        "clinical": (os.path.join(DATA, "cohort_clinical_modeling.csv"), "csv"),
        "pathway_features": (os.path.join(DATA, "cohort_pathway_features.parquet"), "parquet"),
    }
    missing = [name for name, (path, _) in required_files.items() if not os.path.exists(path)]
    if missing:
        st.error(f"Missing required data files: {', '.join(missing)}. Run the pipeline first.")
        st.stop()
    result = {}
    for name, (path, fmt) in required_files.items():
        if fmt == "parquet":
            result[name] = pd.read_parquet(path)
        elif name == "clinical":
            result[name] = pd.read_csv(path)
        else:
            result[name] = pd.read_csv(path, index_col=0)
    return result


data = load_data()

# ============================================================
# SIDEBAR
# ============================================================
st.sidebar.title("Navigation")
page = st.sidebar.radio(
    "Section",
    [
        "Overview",
        "Cohort Explorer",
        "Model Comparison",
        "Cox Interpretation",
        "RSF Feature Importance",
        "Pathway Explorer",
    ],
)

st.sidebar.markdown("---")
st.sidebar.markdown("**Cohort:** TCGA-BRCA")
st.sidebar.markdown(f"**Patients:** {len(data['clinical'])}")
st.sidebar.markdown(f"**Events:** {int(data['clinical']['event_os'].sum())}")
st.sidebar.markdown(
    f"**Event rate:** {data['clinical']['event_os'].mean():.1%}"
)

# ============================================================
# PAGE: OVERVIEW
# ============================================================
if page == "Overview":
    st.title("TCGA-BRCA Survival Prediction Dashboard")
    st.markdown(
        """
        Comparison of **gene-level vs pathway-level** transcriptomic representations
        for predicting overall survival in breast cancer (TCGA-BRCA cohort).
        """
    )

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Patients", len(data["clinical"]))
    col2.metric("Events", int(data["clinical"]["event_os"].sum()))
    col3.metric("Models", 5)
    col4.metric("Best Test C-index", f"{data['comparison']['Test C-index'].max():.3f}")

    st.markdown("---")
    st.subheader("Model Comparison Summary")

    comp = data["comparison"].copy()
    comp_display = comp[["CV C-index", "Test C-index", "N Features", "Mean td-AUC", "IBS", "LogRank p"]].copy()
    comp_display = comp_display.round(4)
    comp_display["N Features"] = comp_display["N Features"].astype(int)
    comp_display = comp_display.sort_values("Test C-index", ascending=False)

    st.dataframe(
        comp_display.style.highlight_max(
            subset=["Test C-index", "Mean td-AUC"], color="#c8e6c9"
        ).highlight_min(subset=["IBS"], color="#c8e6c9"),
        use_container_width=True,
    )

    st.markdown("---")
    st.subheader("Key Findings")
    st.markdown(
        """
        1. **Pathway-level > Gene-level**: For both Cox and RSF, pathway features outperform raw gene expression
        2. **RNA-seq adds value via pathways**: Pathway features improve over clinical-only baseline (+10% c-index for RSF)
        3. **Gene-level limited by p>>n**: 20,429 genes vs 80 training events limits gene-level models
        4. **Best discrimination**: Clinical+Pathway RSF (c-index = 0.838)
        5. **Best calibration**: Clinical+Pathway Cox (IBS = 0.215)
        """
    )

    st.markdown("---")
    col_km, col_bar = st.columns(2)
    with col_km:
        st.subheader("Kaplan-Meier by Risk Groups")
        km_path = os.path.join(FIGURES, "model_comparison_km.png")
        if os.path.exists(km_path):
            st.image(km_path, use_container_width=True)

    with col_bar:
        st.subheader("Metrics Comparison")
        bar_path = os.path.join(FIGURES, "model_comparison_metrics.png")
        if os.path.exists(bar_path):
            st.image(bar_path, use_container_width=True)


# ============================================================
# PAGE: COHORT EXPLORER
# ============================================================
elif page == "Cohort Explorer":
    st.title("Cohort Explorer")

    clin = data["clinical"]

    col1, col2, col3 = st.columns(3)
    col1.metric("Total patients", len(clin))
    col2.metric("Deaths (events)", int(clin["event_os"].sum()))
    col3.metric("Median follow-up (days)", f"{clin['os_time'].median():.0f}")

    st.markdown("---")
    tab1, tab2, tab3, tab4 = st.tabs(["Age", "Stage", "Survival Time", "EDA Figures"])

    with tab1:
        fig = px.histogram(
            clin, x="age_at_diagnosis_years", nbins=30,
            color="vital_status",
            title="Age at Diagnosis Distribution",
            labels={"age_at_diagnosis_years": "Age (years)", "count": "Patients"},
            color_discrete_map={"Alive": "#2196F3", "Dead": "#F44336"},
        )
        fig.update_layout(barmode="overlay")
        fig.update_traces(opacity=0.7)
        st.plotly_chart(fig, use_container_width=True)

        st.markdown(f"**Mean age:** {clin['age_at_diagnosis_years'].mean():.1f} years")
        st.markdown(f"**Median age:** {clin['age_at_diagnosis_years'].median():.1f} years")

    with tab2:
        stage_map = {1: "Stage I", 2: "Stage II", 3: "Stage III", 4: "Stage IV"}
        clin_stage = clin.copy()
        clin_stage["stage_label"] = clin_stage["stage_numeric"].map(stage_map)

        stage_counts = clin_stage.groupby(["stage_label", "vital_status"]).size().reset_index(name="count")
        fig = px.bar(
            stage_counts, x="stage_label", y="count", color="vital_status",
            title="Pathologic Stage Distribution",
            labels={"stage_label": "Stage", "count": "Patients"},
            color_discrete_map={"Alive": "#2196F3", "Dead": "#F44336"},
        )
        st.plotly_chart(fig, use_container_width=True)

        stage_events = clin_stage.groupby("stage_label")["event_os"].agg(["sum", "count"])
        stage_events["event_rate"] = (stage_events["sum"] / stage_events["count"] * 100).round(1)
        stage_events.columns = ["Events", "Total", "Event Rate (%)"]
        st.dataframe(stage_events, use_container_width=True)

    with tab3:
        fig = px.histogram(
            clin, x="os_time", nbins=50, color="vital_status",
            title="Overall Survival Time Distribution",
            labels={"os_time": "OS Time (days)", "count": "Patients"},
            color_discrete_map={"Alive": "#2196F3", "Dead": "#F44336"},
        )
        fig.update_layout(barmode="overlay")
        fig.update_traces(opacity=0.7)
        st.plotly_chart(fig, use_container_width=True)

        col1, col2, col3 = st.columns(3)
        col1.metric("Median OS (all)", f"{clin['os_time'].median():.0f} days")
        dead = clin[clin["event_os"] == 1]
        col2.metric("Median OS (dead)", f"{dead['os_time'].median():.0f} days")
        col3.metric("Max follow-up", f"{clin['os_time'].max():.0f} days")

    with tab4:
        st.subheader("EDA Figures")
        eda_figs = [
            ("eda_distributions.png", "Clinical Distributions"),
            ("eda_km_curves.png", "Kaplan-Meier by Stage"),
            ("eda_km_age.png", "Kaplan-Meier by Age"),
            ("eda_pca_expression.png", "PCA of Gene Expression"),
        ]
        for fname, title in eda_figs:
            fpath = os.path.join(FIGURES, fname)
            if os.path.exists(fpath):
                st.markdown(f"**{title}**")
                st.image(fpath, use_container_width=True)
                st.markdown("---")


# ============================================================
# PAGE: MODEL COMPARISON
# ============================================================
elif page == "Model Comparison":
    st.title("Model Comparison")

    comp = data["comparison"].copy()
    models = comp.index.tolist()

    metric = st.selectbox(
        "Select metric",
        ["Test C-index", "CV C-index", "Mean td-AUC", "IBS", "LogRank p"],
    )

    comp_sorted = comp.sort_values(metric, ascending=(metric in ["IBS", "LogRank p"]))
    colors = ["#607D8B", "#2196F3", "#F44336", "#4CAF50", "#FF9800"]

    fig = go.Figure()
    for i, (name, row) in enumerate(comp_sorted.iterrows()):
        val = row[metric]
        if pd.isna(val):
            continue
        fig.add_trace(go.Bar(
            y=[name], x=[val], orientation="h",
            marker_color=colors[i % len(colors)],
            text=f"{val:.4f}", textposition="outside",
            name=name,
        ))

    ascending_better = metric in ["IBS", "LogRank p"]
    fig.update_layout(
        title=f"{metric} Comparison {'(lower is better)' if ascending_better else '(higher is better)'}",
        xaxis_title=metric,
        showlegend=False,
        height=400,
    )
    if metric in ["Test C-index", "CV C-index", "Mean td-AUC"]:
        fig.add_vline(x=0.5, line_dash="dash", line_color="gray", opacity=0.5)

    st.plotly_chart(fig, use_container_width=True)

    st.markdown("---")
    st.subheader("All Metrics Side by Side")

    metrics_to_plot = ["CV C-index", "Test C-index", "Mean td-AUC"]
    fig = make_subplots(rows=1, cols=3, subplot_titles=metrics_to_plot, shared_yaxes=True)

    for j, m in enumerate(metrics_to_plot):
        for i, (name, row) in enumerate(comp.iterrows()):
            val = row[m]
            if pd.isna(val):
                continue
            fig.add_trace(
                go.Bar(
                    y=[name], x=[val], orientation="h",
                    marker_color=colors[i % len(colors)],
                    text=f"{val:.3f}", textposition="outside",
                    showlegend=False,
                ),
                row=1, col=j + 1,
            )

    fig.update_layout(height=400, title_text="Discrimination Metrics")
    st.plotly_chart(fig, use_container_width=True)

    st.markdown("---")
    st.subheader("Kaplan-Meier Curves by Predicted Risk Groups")
    km_path = os.path.join(FIGURES, "model_comparison_km.png")
    if os.path.exists(km_path):
        st.image(km_path, use_container_width=True)

    st.markdown("---")
    st.subheader("Gene-level vs Pathway-level")
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Pathway-level advantages:**")
        st.markdown("- Lower dimensionality (27 features)")
        st.markdown("- Biologically interpretable")
        st.markdown("- Better performance with limited events")
        st.markdown("- More stable across CV folds")
    with col2:
        st.markdown("**Gene-level challenges:**")
        st.markdown("- p >> n (20,429 genes vs 80 events)")
        st.markdown("- Requires strong regularization")
        st.markdown("- Less stable, harder to interpret")
        st.markdown("- Needs more events for reliable estimation")


# ============================================================
# PAGE: COX INTERPRETATION
# ============================================================
elif page == "Cox Interpretation":
    st.title("Cox Model Interpretation")

    tab_path, tab_gene = st.tabs(["Pathway Cox", "Gene Cox"])

    with tab_path:
        st.subheader("Clinical+Pathway Elastic Net Cox Coefficients")

        coef = data["pathway_coef"].copy()
        coef.columns = ["coefficient", "hazard_ratio"]
        coef = coef.sort_values("coefficient", ascending=True)

        # Clean feature names for display
        display_names = [
            n.replace("HALLMARK_", "").replace("_", " ").title() for n in coef.index
        ]

        fig = go.Figure()
        fig.add_trace(go.Bar(
            y=display_names,
            x=coef["coefficient"].values,
            orientation="h",
            marker_color=[
                "#F44336" if v > 0 else "#2196F3" for v in coef["coefficient"].values
            ],
            text=[f"HR={hr:.2f}" for hr in coef["hazard_ratio"].values],
            textposition="outside",
        ))
        fig.update_layout(
            title="Pathway Cox: Non-zero Coefficients",
            xaxis_title="Coefficient (positive = higher risk)",
            height=max(400, len(coef) * 40),
        )
        fig.add_vline(x=0, line_color="gray", opacity=0.5)
        st.plotly_chart(fig, use_container_width=True)

        st.markdown("---")
        st.subheader("Hazard Ratios Table")
        hr_display = coef.copy()
        hr_display.index = display_names
        hr_display = hr_display.sort_values("hazard_ratio", ascending=False)
        hr_display = hr_display.round(4)
        st.dataframe(hr_display, use_container_width=True)

        st.info(
            "**Interpretation:** Hazard ratio > 1 means higher risk of death. "
            "For example, HR=1.84 for age means each standard deviation increase in age "
            "is associated with 84% higher hazard within this cohort and model."
        )

    with tab_gene:
        st.subheader("Clinical+Gene Elastic Net Cox: Top Features")

        coef_g = data["gene_coef"].copy()
        coef_g.columns = ["coefficient", "hazard_ratio"]

        n_top = st.slider("Number of top features to show", 5, 50, 20)
        top_pos = coef_g.nlargest(n_top // 2, "coefficient")
        top_neg = coef_g.nsmallest(n_top // 2, "coefficient")
        top = pd.concat([top_pos, top_neg]).sort_values("coefficient", ascending=True)

        fig = go.Figure()
        fig.add_trace(go.Bar(
            y=top.index,
            x=top["coefficient"].values,
            orientation="h",
            marker_color=[
                "#F44336" if v > 0 else "#2196F3" for v in top["coefficient"].values
            ],
        ))
        fig.update_layout(
            title=f"Gene Cox: Top {n_top} Features by Coefficient",
            xaxis_title="Coefficient",
            height=max(400, n_top * 25),
        )
        fig.add_vline(x=0, line_color="gray", opacity=0.5)
        st.plotly_chart(fig, use_container_width=True)

        st.markdown(f"**Total non-zero features:** {len(coef_g)}")
        st.markdown(f"**Positive (risk):** {(coef_g['coefficient'] > 0).sum()}")
        st.markdown(f"**Negative (protective):** {(coef_g['coefficient'] < 0).sum()}")

        st.warning(
            "Gene-level Cox results should be interpreted with caution due to p>>n. "
            "Many coefficients are shrunk toward zero by elastic net regularization."
        )


# ============================================================
# PAGE: RSF FEATURE IMPORTANCE
# ============================================================
elif page == "RSF Feature Importance":
    st.title("Random Survival Forest Feature Importance")
    st.markdown("Permutation importance: drop in c-index when a feature is shuffled.")

    tab_path, tab_gene = st.tabs(["Pathway RSF", "Gene RSF"])

    with tab_path:
        imp = data["rsf_path_imp"].copy()
        imp.columns = ["importance"]
        imp = imp.sort_values("importance", ascending=True)

        display_names = [
            n.replace("HALLMARK_", "").replace("_", " ").title() for n in imp.index
        ]

        n_show = st.slider("Features to show", 5, len(imp), min(15, len(imp)), key="rsf_path_n")
        imp_top = imp.tail(n_show)
        names_top = display_names[-n_show:]

        fig = go.Figure()
        fig.add_trace(go.Bar(
            y=names_top,
            x=imp_top["importance"].values,
            orientation="h",
            marker_color="#4CAF50",
        ))
        fig.update_layout(
            title="Clinical+Pathway RSF: Permutation Importance",
            xaxis_title="Importance (drop in c-index)",
            height=max(400, n_show * 30),
        )
        st.plotly_chart(fig, use_container_width=True)

    with tab_gene:
        imp_g = data["rsf_gene_imp"].copy()
        imp_g.columns = ["importance"]
        imp_g = imp_g.sort_values("importance", ascending=True)

        n_show_g = st.slider("Features to show", 5, min(50, len(imp_g)), 20, key="rsf_gene_n")
        imp_top_g = imp_g.tail(n_show_g)

        fig = go.Figure()
        fig.add_trace(go.Bar(
            y=imp_top_g.index,
            x=imp_top_g["importance"].values,
            orientation="h",
            marker_color="#FF9800",
        ))
        fig.update_layout(
            title=f"Clinical+Gene RSF: Top {n_show_g} Features",
            xaxis_title="Importance (drop in c-index)",
            height=max(400, n_show_g * 25),
        )
        st.plotly_chart(fig, use_container_width=True)

        st.markdown(f"**Total features evaluated:** {len(imp_g)}")


# ============================================================
# PAGE: PATHWAY EXPLORER
# ============================================================
elif page == "Pathway Explorer":
    st.title("Pathway Feature Explorer")

    pathway_df = data["pathway_features"]
    clin = data["clinical"]

    pathways = pathway_df.columns.tolist()
    display_map = {
        p: p.replace("HALLMARK_", "").replace("_", " ").title() for p in pathways
    }

    selected = st.selectbox(
        "Select pathway/signature",
        pathways,
        format_func=lambda x: display_map[x],
    )

    clin_idx = clin.set_index("submitter_id")
    aligned = clin_idx.reindex(pathway_df.index)
    missing_count = aligned["event_os"].isna().sum()
    if missing_count:
        st.warning(f"{missing_count} pathway rows have no matching clinical row and were dropped.")
    aligned = aligned.dropna(subset=["event_os", "os_time"])

    merged = pd.DataFrame({
        "pathway_score": pathway_df.loc[aligned.index, selected].values,
        "vital_status": aligned["vital_status"].values,
        "event_os": aligned["event_os"].values,
        "os_time": aligned["os_time"].values,
        "age": aligned["age_at_diagnosis_years"].values,
        "stage": aligned["stage_numeric"].values,
    })

    col1, col2 = st.columns(2)
    with col1:
        fig = px.histogram(
            merged, x="pathway_score", color="vital_status", nbins=40,
            title=f"{display_map[selected]} Score Distribution",
            labels={"pathway_score": "Pathway Score"},
            color_discrete_map={"Alive": "#2196F3", "Dead": "#F44336"},
        )
        fig.update_layout(barmode="overlay")
        fig.update_traces(opacity=0.7)
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        fig = px.scatter(
            merged, x="pathway_score", y="os_time",
            color="vital_status",
            title=f"{display_map[selected]} vs Survival Time",
            labels={"pathway_score": "Pathway Score", "os_time": "OS Time (days)"},
            color_discrete_map={"Alive": "#2196F3", "Dead": "#F44336"},
            opacity=0.6,
        )
        st.plotly_chart(fig, use_container_width=True)

    st.markdown("---")
    st.subheader("Pathway Correlation Heatmap")
    heatmap_path = os.path.join(FIGURES, "pathway_correlation_heatmap.png")
    if os.path.exists(heatmap_path):
        st.image(heatmap_path, use_container_width=True)

    st.markdown("---")
    st.subheader("Pathway Score Statistics")
    stats = pathway_df.describe().T
    stats.index = [display_map.get(i, i) for i in stats.index]
    stats = stats.round(4)
    st.dataframe(stats, use_container_width=True)


# ============================================================
# FOOTER
# ============================================================
st.sidebar.markdown("---")
st.sidebar.markdown(
    """
    **Methods:**
    - Cox PH (lifelines)
    - Elastic Net Cox (scikit-survival)
    - Random Survival Forest (scikit-survival)

    **Data:** TCGA-BRCA via GDC API
    """
)
