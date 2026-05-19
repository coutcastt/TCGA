#!/usr/bin/env python
"""
Steps 7-11: Full modeling pipeline
===================================
- Train/test split (no leakage)
- 5 survival models
- Model comparison
- Interpretation
"""
import matplotlib
matplotlib.use('Agg')
import sys, os, warnings, time
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import StandardScaler
from sksurv.linear_model import CoxnetSurvivalAnalysis
from sksurv.ensemble import RandomSurvivalForest
from sksurv.metrics import integrated_brier_score, cumulative_dynamic_auc
from sklearn.inspection import permutation_importance
from lifelines import CoxPHFitter, KaplanMeierFitter
from lifelines.statistics import logrank_test
import joblib

from survival_models import make_survival_target, evaluate_cindex

BASE = os.path.join(os.path.dirname(__file__), '..')
DATA_PROCESSED = os.path.join(BASE, 'data', 'processed')
FIGURES = os.path.join(BASE, 'results', 'figures')
TABLES = os.path.join(BASE, 'results', 'tables')
MODELS = os.path.join(BASE, 'results', 'models')
os.makedirs(FIGURES, exist_ok=True)
os.makedirs(TABLES, exist_ok=True)
os.makedirs(MODELS, exist_ok=True)

# ============================================================
# STEP 7: LOAD DATA & TRAIN/TEST SPLIT
# ============================================================
print("=" * 60)
print("STEP 7: PREPROCESSING & TRAIN/TEST SPLIT")
print("=" * 60)

clin = pd.read_csv(os.path.join(DATA_PROCESSED, 'cohort_clinical_modeling.csv'))
expr = pd.read_parquet(os.path.join(DATA_PROCESSED, 'cohort_expression_modeling.parquet'))
pathway = pd.read_parquet(os.path.join(DATA_PROCESSED, 'cohort_pathway_features.parquet'))

# Align all data by submitter_id
clin = clin.set_index('submitter_id')
common = clin.index.intersection(expr.index).intersection(pathway.index)
clin = clin.loc[common]
expr = expr.loc[common]
pathway = pathway.loc[common]
print(f"Cohort size: {len(clin)}")
print(f"Events: {clin['event_os'].sum()}, Censored: {(clin['event_os']==0).sum()}")

# Survival target
y = make_survival_target(clin['event_os'].values, clin['os_time'].values)

# Stratified train/test split (stratify by event to preserve event rate)
from sklearn.model_selection import train_test_split
train_idx, test_idx = train_test_split(
    np.arange(len(clin)), test_size=0.2, random_state=42,
    stratify=clin['event_os'].values
)
print(f"Train: {len(train_idx)}, Test: {len(test_idx)}")
print(f"Train events: {clin.iloc[train_idx]['event_os'].sum()}, "
      f"Test events: {clin.iloc[test_idx]['event_os'].sum()}")

# Clinical features
X_clin = clin[['age_at_diagnosis_years', 'stage_numeric']].copy()

# Feature blocks
X_clin_train, X_clin_test = X_clin.iloc[train_idx], X_clin.iloc[test_idx]
X_path_train, X_path_test = pathway.iloc[train_idx], pathway.iloc[test_idx]
y_train, y_test = y[train_idx], y[test_idx]

# Gene-level: low-expression filter on TRAIN only
expr_log = np.log2(expr + 1)
expr_train_only = expr_log.iloc[train_idx]
# Keep genes where >= 20% of TRAIN samples have log2(TPM+1) >= 1 (i.e., TPM >= 1)
gene_keep = (expr_train_only >= 1).mean(axis=0) >= 0.2
n_genes_before = expr_log.shape[1]
expr_filtered = expr_log.loc[:, gene_keep]
n_genes_after = expr_filtered.shape[1]
print(f"\nGene filtering (on train): {n_genes_before} -> {n_genes_after} genes")

X_gene_train = expr_filtered.iloc[train_idx]
X_gene_test = expr_filtered.iloc[test_idx]

# Combined feature matrices
X_clin_path_train = pd.concat([X_clin_train, X_path_train], axis=1)
X_clin_path_test = pd.concat([X_clin_test, X_path_test], axis=1)
X_clin_gene_train = pd.concat([X_clin_train, X_gene_train], axis=1)
X_clin_gene_test = pd.concat([X_clin_test, X_gene_test], axis=1)

print("\nFeature dimensions:")
print(f"  Clinical-only: {X_clin_train.shape[1]}")
print(f"  Clinical+Pathway: {X_clin_path_train.shape[1]}")
print(f"  Clinical+Gene: {X_clin_gene_train.shape[1]}")

# ============================================================
# STEP 8: COX MODELS
# ============================================================
print("\n" + "=" * 60)
print("STEP 8: COX / ELASTIC NET COX MODELS")
print("=" * 60)

results = {}

# --- Model 1: Clinical-only Cox (lifelines CoxPH) ---
print("\n--- Model 1: Clinical-only Cox ---")
clin_train_df = X_clin_train.copy()
clin_train_df['os_time'] = clin.iloc[train_idx]['os_time'].values
clin_train_df['event_os'] = clin.iloc[train_idx]['event_os'].values

cph = CoxPHFitter(penalizer=0.01)
cph.fit(clin_train_df, duration_col='os_time', event_col='event_os')
cph.print_summary()

# Predict on test
clin_test_risk = cph.predict_partial_hazard(X_clin_test).values.flatten()
c_clin = evaluate_cindex(y_test, clin_test_risk)
print(f"Clinical-only Cox test c-index: {c_clin:.4f}")

# CV c-index for clinical-only
cv_scores_clin = []
skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
for tr, va in skf.split(X_clin_train, clin.iloc[train_idx]['event_os'].values):
    df_tr = X_clin_train.iloc[tr].copy()
    df_tr['os_time'] = clin.iloc[train_idx].iloc[tr]['os_time'].values
    df_tr['event_os'] = clin.iloc[train_idx].iloc[tr]['event_os'].values
    try:
        cph_cv = CoxPHFitter(penalizer=0.01)
        cph_cv.fit(df_tr, duration_col='os_time', event_col='event_os')
        risk_va = cph_cv.predict_partial_hazard(X_clin_train.iloc[va]).values.flatten()
        c = evaluate_cindex(y_train[va], risk_va)
        cv_scores_clin.append(c)
    except Exception as e:
        print(f"  CV fold failed: {e}")

cv_mean_clin = np.mean(cv_scores_clin) if cv_scores_clin else 0
print(f"Clinical-only Cox CV c-index: {cv_mean_clin:.4f} ± {np.std(cv_scores_clin):.4f}")

results['Clinical Cox'] = {
    'cv_cindex_mean': cv_mean_clin,
    'cv_cindex_std': np.std(cv_scores_clin),
    'test_cindex': c_clin,
    'n_features': X_clin_train.shape[1],
}

# --- Model 2: Clinical + Pathway Elastic Net Cox ---
print("\n--- Model 2: Clinical + Pathway Elastic Net Cox ---")

# Scale features
scaler_path = StandardScaler()
X_cp_train_sc = pd.DataFrame(
    scaler_path.fit_transform(X_clin_path_train),
    columns=X_clin_path_train.columns, index=X_clin_path_train.index
)
X_cp_test_sc = pd.DataFrame(
    scaler_path.transform(X_clin_path_test),
    columns=X_clin_path_test.columns, index=X_clin_path_test.index
)

alphas_path = np.logspace(-3, 1, 30)
best_cv_path = -1
best_alpha_path = alphas_path[0]

for alpha in alphas_path:
    fold_scores = []
    n_expected_folds = skf.get_n_splits()
    for tr, va in skf.split(X_cp_train_sc, clin.iloc[train_idx]['event_os'].values):
        try:
            sc_inner = StandardScaler()
            X_tr = pd.DataFrame(sc_inner.fit_transform(X_clin_path_train.iloc[tr]),
                                columns=X_clin_path_train.columns)
            X_va = pd.DataFrame(sc_inner.transform(X_clin_path_train.iloc[va]),
                                columns=X_clin_path_train.columns)
            model = CoxnetSurvivalAnalysis(l1_ratio=0.5, alphas=[alpha],
                                           fit_baseline_model=True, max_iter=100000)
            model.fit(X_tr, y_train[tr])
            pred = model.predict(X_va)
            c = evaluate_cindex(y_train[va], pred)
            fold_scores.append(c)
        except Exception as e:
            print(f"  Pathway Cox CV fold failed (alpha={alpha:.4f}): {e}")
    if len(fold_scores) == n_expected_folds and np.mean(fold_scores) > best_cv_path:
        best_cv_path = np.mean(fold_scores)
        best_alpha_path = alpha

print(f"Best alpha (pathway): {best_alpha_path:.6f}, CV c-index: {best_cv_path:.4f}")

# Train final model
coxnet_path = CoxnetSurvivalAnalysis(l1_ratio=0.5, alphas=[best_alpha_path],
                                      fit_baseline_model=True, max_iter=100000)
coxnet_path.fit(X_cp_train_sc, y_train)
risk_path_test = coxnet_path.predict(X_cp_test_sc)
c_path = evaluate_cindex(y_test, risk_path_test)
print(f"Clinical+Pathway Cox test c-index: {c_path:.4f}")

# Get coefficients
coef_path = pd.Series(coxnet_path.coef_.flatten(), index=X_clin_path_train.columns)
coef_path_nz = coef_path[coef_path != 0].sort_values(ascending=False)
print(f"Non-zero coefficients: {len(coef_path_nz)}/{len(coef_path)}")
print(coef_path_nz.to_string())

results['Clinical+Pathway Cox'] = {
    'cv_cindex_mean': best_cv_path,
    'cv_cindex_std': 0,
    'test_cindex': c_path,
    'n_features': len(coef_path_nz),
    'best_alpha': best_alpha_path,
}

# --- Model 3: Clinical + Gene-level Elastic Net Cox ---
print("\n--- Model 3: Clinical + Gene-level Elastic Net Cox ---")
t0 = time.time()

scaler_gene = StandardScaler()
X_cg_train_sc = pd.DataFrame(
    scaler_gene.fit_transform(X_clin_gene_train),
    columns=X_clin_gene_train.columns, index=X_clin_gene_train.index
)
X_cg_test_sc = pd.DataFrame(
    scaler_gene.transform(X_clin_gene_test),
    columns=X_clin_gene_test.columns, index=X_clin_gene_test.index
)

# Use CoxNet's built-in alpha path (fits all alphas in one pass per fold)
alphas_gene = np.logspace(-1, 2, 15)
alpha_fold_scores = {float(a): [] for a in alphas_gene}

for fold_i, (tr, va) in enumerate(skf.split(X_clin_gene_train, clin.iloc[train_idx]['event_os'].values)):
    print(f"  Gene Cox CV fold {fold_i+1}/5...", end=" ", flush=True)
    try:
        sc_inner = StandardScaler()
        X_tr = sc_inner.fit_transform(X_clin_gene_train.iloc[tr])
        X_va = sc_inner.transform(X_clin_gene_train.iloc[va])
        m = CoxnetSurvivalAnalysis(l1_ratio=0.5, alphas=alphas_gene,
                                   fit_baseline_model=False, max_iter=50000)
        m.fit(X_tr, y_train[tr])
        for i, a in enumerate(m.alphas_):
            pred = X_va @ m.coef_[:, i]
            try:
                c = evaluate_cindex(y_train[va], pred)
                alpha_fold_scores[float(a)].append(c)
            except Exception as e:
                print(f"    Alpha {a:.4f} eval failed: {e}")
        print("done")
    except Exception as e:
        print(f"failed: {e}")

n_gene_folds = skf.get_n_splits()
best_cv_gene = -1
best_alpha_gene = alphas_gene[len(alphas_gene)//2]
# Prefer alphas with all folds scored
for a, scores in alpha_fold_scores.items():
    if len(scores) == n_gene_folds and np.mean(scores) > best_cv_gene:
        best_cv_gene = np.mean(scores)
        best_alpha_gene = a

print(f"Best alpha (gene): {best_alpha_gene:.6f}, CV c-index: {best_cv_gene:.4f}")

coxnet_gene = CoxnetSurvivalAnalysis(l1_ratio=0.5, alphas=[best_alpha_gene],
                                      fit_baseline_model=True, max_iter=50000)
coxnet_gene.fit(X_cg_train_sc, y_train)
risk_gene_test = coxnet_gene.predict(X_cg_test_sc)
c_gene = evaluate_cindex(y_test, risk_gene_test)
print(f"Clinical+Gene Cox test c-index: {c_gene:.4f}")

coef_gene = pd.Series(coxnet_gene.coef_.flatten(), index=X_clin_gene_train.columns)
coef_gene_nz = coef_gene[coef_gene != 0].sort_values(ascending=False)
print(f"Non-zero coefficients: {len(coef_gene_nz)}/{len(coef_gene)}")
if len(coef_gene_nz) > 0:
    print(f"Top 10 positive:\n{coef_gene_nz.head(10).to_string()}")
    print(f"Top 10 negative:\n{coef_gene_nz.tail(10).to_string()}")
print(f"[{time.time()-t0:.0f}s]")

results['Clinical+Gene Cox'] = {
    'cv_cindex_mean': best_cv_gene,
    'cv_cindex_std': 0,
    'test_cindex': c_gene,
    'n_features': len(coef_gene_nz),
    'best_alpha': float(best_alpha_gene),
}

# ============================================================
# STEP 9: RANDOM SURVIVAL FOREST
# ============================================================
print("\n" + "=" * 60)
print("STEP 9: RANDOM SURVIVAL FOREST")
print("=" * 60)

# --- Model 4: Clinical + Pathway RSF ---
print("\n--- Model 4: Clinical + Pathway RSF ---")

# CV for hyperparameter selection
best_cv_rsf_path = -1
best_params_rsf_path = {}
for n_est in [200, 500]:
    for min_leaf in [5, 10, 20]:
        fold_scores = []
        for tr, va in skf.split(X_clin_path_train, clin.iloc[train_idx]['event_os'].values):
            try:
                rsf = RandomSurvivalForest(
                    n_estimators=n_est, min_samples_leaf=min_leaf,
                    max_features='sqrt', random_state=42, n_jobs=1
                )
                rsf.fit(X_clin_path_train.iloc[tr], y_train[tr])
                pred = rsf.predict(X_clin_path_train.iloc[va])
                c = evaluate_cindex(y_train[va], pred)
                fold_scores.append(c)
                del rsf
            except Exception as e:
                print(f"  RSF pathway fold failed: {e}")
        if fold_scores:
            mean_c = np.mean(fold_scores)
            if mean_c > best_cv_rsf_path:
                best_cv_rsf_path = mean_c
                best_params_rsf_path = {'n_estimators': n_est, 'min_samples_leaf': min_leaf}

print(f"Best RSF params (pathway): {best_params_rsf_path}, CV c-index: {best_cv_rsf_path:.4f}")

import gc
gc.collect()
rsf_path = RandomSurvivalForest(
    n_estimators=best_params_rsf_path.get('n_estimators', 200),
    min_samples_leaf=best_params_rsf_path.get('min_samples_leaf', 10),
    max_features='sqrt', random_state=42, n_jobs=1
)
rsf_path.fit(X_clin_path_train, y_train)
risk_rsf_path_test = rsf_path.predict(X_clin_path_test)
c_rsf_path = evaluate_cindex(y_test, risk_rsf_path_test)
print(f"Clinical+Pathway RSF test c-index: {c_rsf_path:.4f}")

# Feature importance via permutation
perm_imp_path = permutation_importance(rsf_path, X_clin_path_test, y_test, n_repeats=5,
                                       random_state=42, n_jobs=1)
fi_path = pd.Series(perm_imp_path.importances_mean, index=X_clin_path_train.columns)
fi_path = fi_path.sort_values(ascending=False)
print(f"Top 10 important features (permutation):\n{fi_path.head(10).to_string()}")

results['Clinical+Pathway RSF'] = {
    'cv_cindex_mean': best_cv_rsf_path,
    'cv_cindex_std': 0,
    'test_cindex': c_rsf_path,
    'n_features': X_clin_path_train.shape[1],
    'best_params': best_params_rsf_path,
}

# --- Model 5: Clinical + Gene-level RSF ---
print("\n--- Model 5: Clinical + Gene-level RSF ---")

# For gene-level RSF, use top 500 variance genes to keep memory manageable
gene_var = X_gene_train.var(axis=0)
top_genes = gene_var.nlargest(500).index
X_gene_top_train = X_gene_train[top_genes]
X_gene_top_test = X_gene_test[top_genes]
X_cg_rsf_train = pd.concat([X_clin_train, X_gene_top_train], axis=1)
X_cg_rsf_test = pd.concat([X_clin_test, X_gene_top_test], axis=1)

best_cv_rsf_gene = -1
best_params_rsf_gene = {'n_estimators': 200, 'min_samples_leaf': 20}
for n_est in [200]:
    for min_leaf in [15, 30]:
        fold_scores = []
        for tr, va in skf.split(X_cg_rsf_train, clin.iloc[train_idx]['event_os'].values):
            try:
                rsf = RandomSurvivalForest(
                    n_estimators=n_est, min_samples_leaf=min_leaf,
                    max_features='sqrt', random_state=42, n_jobs=1
                )
                rsf.fit(X_cg_rsf_train.iloc[tr].values, y_train[tr])
                pred = rsf.predict(X_cg_rsf_train.iloc[va].values)
                c = evaluate_cindex(y_train[va], pred)
                fold_scores.append(c)
                del rsf
                gc.collect()
            except Exception as e:
                print(f"  RSF gene fold failed: {e}")
        if fold_scores:
            mean_c = np.mean(fold_scores)
            print(f"  n_est={n_est}, min_leaf={min_leaf}: CV={mean_c:.4f}")
            if mean_c > best_cv_rsf_gene:
                best_cv_rsf_gene = mean_c
                best_params_rsf_gene = {'n_estimators': n_est, 'min_samples_leaf': min_leaf}

print(f"Best RSF params (gene): {best_params_rsf_gene}, CV c-index: {best_cv_rsf_gene:.4f}")
gc.collect()

rsf_gene = RandomSurvivalForest(
    n_estimators=best_params_rsf_gene['n_estimators'],
    min_samples_leaf=best_params_rsf_gene['min_samples_leaf'],
    max_features='sqrt', random_state=42, n_jobs=1
)
rsf_gene.fit(X_cg_rsf_train.values, y_train)
risk_rsf_gene_test = rsf_gene.predict(X_cg_rsf_test.values)
c_rsf_gene = evaluate_cindex(y_test, risk_rsf_gene_test)
print(f"Clinical+Gene RSF test c-index: {c_rsf_gene:.4f}")

perm_imp_gene = permutation_importance(rsf_gene, X_cg_rsf_test.values, y_test, n_repeats=3,
                                       random_state=42, n_jobs=1)
fi_gene = pd.Series(perm_imp_gene.importances_mean, index=X_cg_rsf_train.columns)
fi_gene = fi_gene.sort_values(ascending=False)
print(f"Top 20 important features (permutation):\n{fi_gene.head(20).to_string()}")

results['Clinical+Gene RSF'] = {
    'cv_cindex_mean': best_cv_rsf_gene,
    'cv_cindex_std': 0,
    'test_cindex': c_rsf_gene,
    'n_features': X_cg_rsf_train.shape[1],
    'best_params': best_params_rsf_gene,
}

# ============================================================
# STEP 10: MODEL COMPARISON
# ============================================================
print("\n" + "=" * 60)
print("STEP 10: MODEL COMPARISON")
print("=" * 60)

# Summary table
comparison = pd.DataFrame(results).T
comparison = comparison[['cv_cindex_mean', 'test_cindex', 'n_features']]
comparison.columns = ['CV C-index', 'Test C-index', 'N Features']
comparison = comparison.sort_values('Test C-index', ascending=False)
print("\nModel Comparison:")
print(comparison.to_string())
comparison.to_csv(os.path.join(TABLES, 'model_comparison.csv'))

# --- KM curves by predicted risk groups for each model ---
all_risks = {
    'Clinical Cox': clin_test_risk,
    'Clinical+Pathway Cox': risk_path_test,
    'Clinical+Gene Cox': risk_gene_test,
    'Clinical+Pathway RSF': risk_rsf_path_test,
    'Clinical+Gene RSF': risk_rsf_gene_test,
}

fig, axes = plt.subplots(2, 3, figsize=(18, 10))
axes = axes.flatten()
test_times = y_test['time']
test_events = y_test['event']
logrank_results = {}

for i, (name, risk) in enumerate(all_risks.items()):
    ax = axes[i]
    median_risk = np.median(risk)
    high = risk > median_risk
    low = ~high

    kmf_h = KaplanMeierFitter()
    kmf_h.fit(test_times[high] / 365.25, test_events[high], label=f'High risk (n={high.sum()})')
    kmf_h.plot_survival_function(ax=ax, color='#F44336')

    kmf_l = KaplanMeierFitter()
    kmf_l.fit(test_times[low] / 365.25, test_events[low], label=f'Low risk (n={low.sum()})')
    kmf_l.plot_survival_function(ax=ax, color='#2196F3')

    # Log-rank
    if high.sum() > 0 and low.sum() > 0:
        lr = logrank_test(test_times[high], test_times[low], test_events[high], test_events[low])
        logrank_results[name] = lr.p_value
        ax.set_title(f'{name}\nC={results[name]["test_cindex"]:.3f}, LR p={lr.p_value:.3e}')
    else:
        ax.set_title(f'{name}\nC={results[name]["test_cindex"]:.3f}')

    ax.set_xlabel('Time (years)')
    ax.set_ylabel('Survival Probability')
    ax.legend(loc='lower left', fontsize=8)

axes[5].axis('off')
# Add comparison table to empty subplot
cell_text = []
for name in comparison.index:
    lr_p = logrank_results.get(name, np.nan)
    cell_text.append([
        f'{comparison.loc[name, "CV C-index"]:.3f}',
        f'{comparison.loc[name, "Test C-index"]:.3f}',
        f'{lr_p:.3e}' if not np.isnan(lr_p) else 'N/A',
        str(int(comparison.loc[name, "N Features"])),
    ])
table = axes[5].table(cellText=cell_text,
                       colLabels=['CV C-idx', 'Test C-idx', 'LogRank p', 'N Feat'],
                       rowLabels=[n[:20] for n in comparison.index],
                       loc='center', cellLoc='center')
table.auto_set_font_size(False)
table.set_fontsize(8)
table.scale(1.2, 1.5)
axes[5].set_title('Model Comparison Summary', fontsize=10, fontweight='bold')

plt.tight_layout()
plt.savefig(os.path.join(FIGURES, 'model_comparison_km.png'), dpi=150, bbox_inches='tight')
plt.close()
print("Saved model_comparison_km.png")

# --- Time-dependent AUC ---
print("\n--- Time-dependent AUC ---")
times_eval = np.percentile(test_times[test_times > 0], [25, 50, 75])
# Filter to valid range
times_eval = times_eval[(times_eval > y_train['time'].min()) & (times_eval < y_train['time'].max())]

td_auc_results = {}
for name, risk in all_risks.items():
    try:
        auc, mean_auc = cumulative_dynamic_auc(y_train, y_test, risk, times_eval)
        td_auc_results[name] = {'aucs': auc, 'mean_auc': mean_auc, 'times': times_eval}
        print(f"  {name}: mean td-AUC = {mean_auc:.4f}")
    except Exception as e:
        print(f"  {name}: td-AUC failed: {e}")

# --- Integrated Brier Score ---
print("\n--- Integrated Brier Score ---")
# Need survival functions for Brier score
times_ibs = np.linspace(
    max(y_test['time'].min() + 1, y_train['time'].min() + 1),
    min(y_test['time'].max() - 1, y_train['time'].max() - 1),
    100
)
times_ibs = times_ibs[times_ibs > 0]

ibs_results = {}
# For CoxNet models, compute survival function
for name, model, X_test_sc in [
    ('Clinical+Pathway Cox', coxnet_path, X_cp_test_sc),
    ('Clinical+Gene Cox', coxnet_gene, X_cg_test_sc),
]:
    try:
        surv_funcs = model.predict_survival_function(X_test_sc)
        preds = np.row_stack([fn(times_ibs) for fn in surv_funcs])
        ibs = integrated_brier_score(y_train, y_test, preds, times_ibs)
        ibs_results[name] = ibs
        print(f"  {name}: IBS = {ibs:.4f}")
    except Exception as e:
        print(f"  {name}: IBS failed: {e}")

# For RSF models
for name, model, X_test_data in [
    ('Clinical+Pathway RSF', rsf_path, X_clin_path_test),
    ('Clinical+Gene RSF', rsf_gene, X_cg_rsf_test),
]:
    try:
        surv_funcs = model.predict_survival_function(X_test_data)
        preds = np.row_stack([fn(times_ibs) for fn in surv_funcs])
        ibs = integrated_brier_score(y_train, y_test, preds, times_ibs)
        ibs_results[name] = ibs
        print(f"  {name}: IBS = {ibs:.4f}")
    except Exception as e:
        print(f"  {name}: IBS failed: {e}")

# --- Bar chart comparison ---
fig, axes = plt.subplots(1, 3, figsize=(16, 5))

# C-index
model_names = list(comparison.index)
test_cindices = [comparison.loc[n, 'Test C-index'] for n in model_names]
colors = ['#607D8B', '#2196F3', '#F44336', '#4CAF50', '#FF9800']
axes[0].barh(range(len(model_names)), test_cindices, color=colors[:len(model_names)])
axes[0].set_yticks(range(len(model_names)))
axes[0].set_yticklabels([n[:25] for n in model_names], fontsize=8)
axes[0].set_xlabel('Test C-index')
axes[0].set_title('C-index Comparison')
axes[0].axvline(0.5, color='gray', linestyle='--', alpha=0.5)
for j, v in enumerate(test_cindices):
    axes[0].text(v + 0.005, j, f'{v:.3f}', va='center', fontsize=8)

# td-AUC
if td_auc_results:
    td_names = list(td_auc_results.keys())
    td_values = [td_auc_results[n]['mean_auc'] for n in td_names]
    axes[1].barh(range(len(td_names)), td_values, color=colors[:len(td_names)])
    axes[1].set_yticks(range(len(td_names)))
    axes[1].set_yticklabels([n[:25] for n in td_names], fontsize=8)
    axes[1].set_xlabel('Mean Time-dependent AUC')
    axes[1].set_title('Time-dependent AUC')
    for j, v in enumerate(td_values):
        axes[1].text(v + 0.005, j, f'{v:.3f}', va='center', fontsize=8)

# IBS
if ibs_results:
    ibs_names = list(ibs_results.keys())
    ibs_values = [ibs_results[n] for n in ibs_names]
    axes[2].barh(range(len(ibs_names)), ibs_values, color=colors[:len(ibs_names)])
    axes[2].set_yticks(range(len(ibs_names)))
    axes[2].set_yticklabels([n[:25] for n in ibs_names], fontsize=8)
    axes[2].set_xlabel('Integrated Brier Score (lower=better)')
    axes[2].set_title('Integrated Brier Score')
    for j, v in enumerate(ibs_values):
        axes[2].text(v + 0.005, j, f'{v:.3f}', va='center', fontsize=8)

plt.tight_layout()
plt.savefig(os.path.join(FIGURES, 'model_comparison_metrics.png'), dpi=150, bbox_inches='tight')
plt.close()
print("Saved model_comparison_metrics.png")

# ============================================================
# STEP 11: INTERPRETATION
# ============================================================
print("\n" + "=" * 60)
print("STEP 11: INTERPRETATION")
print("=" * 60)

# --- Clinical-only Cox coefficients ---
print("\n--- Clinical-only Cox coefficients ---")
print(cph.summary[['coef', 'exp(coef)', 'p']].to_string())

# --- Pathway Cox coefficients ---
print("\n--- Pathway Cox: Non-zero coefficients (hazard ratios) ---")
coef_path_sorted = coef_path_nz.copy()
hr_path = pd.DataFrame({
    'coefficient': coef_path_sorted,
    'hazard_ratio': np.exp(coef_path_sorted),
})
print(hr_path.to_string())
hr_path.to_csv(os.path.join(TABLES, 'pathway_cox_coefficients.csv'))

# Pathway coefficient plot
fig, ax = plt.subplots(figsize=(10, max(6, len(coef_path_nz) * 0.3)))
short = [n.replace('HALLMARK_', '').replace('_', ' ')[:35] for n in coef_path_nz.index]
colors_coef = ['#F44336' if v > 0 else '#2196F3' for v in coef_path_nz.values]
ax.barh(range(len(coef_path_nz)), coef_path_nz.values, color=colors_coef)
ax.set_yticks(range(len(coef_path_nz)))
ax.set_yticklabels(short, fontsize=8)
ax.set_xlabel('Coefficient (Elastic Net Cox)')
ax.set_title('Clinical+Pathway Cox: Feature Coefficients')
ax.axvline(0, color='gray', linestyle='-', alpha=0.5)
plt.tight_layout()
plt.savefig(os.path.join(FIGURES, 'pathway_cox_coefficients.png'), dpi=150, bbox_inches='tight')
plt.close()
print("Saved pathway_cox_coefficients.png")

# --- Gene-level Cox top features ---
print("\n--- Gene-level Cox: Top features ---")
# Map gene IDs back to names
gene_map = pd.read_csv(os.path.join(BASE, 'data', 'interim', 'gene_id_to_name.csv'))
id_to_name = dict(zip(gene_map['gene_id'], gene_map['gene_name']))

coef_gene_top = coef_gene_nz.copy()
coef_gene_top.index = [id_to_name.get(g, g) for g in coef_gene_top.index]
hr_gene = pd.DataFrame({
    'coefficient': coef_gene_top,
    'hazard_ratio': np.exp(coef_gene_top),
})
print(f"Top 15 risk-associated:\n{hr_gene.head(15).to_string()}")
print(f"\nTop 15 protective:\n{hr_gene.tail(15).to_string()}")
hr_gene.to_csv(os.path.join(TABLES, 'gene_cox_coefficients.csv'))

# Gene coefficient plot (top 30)
top_n = min(30, len(coef_gene_top))
top_coefs = pd.concat([coef_gene_top.head(top_n // 2), coef_gene_top.tail(top_n // 2)])
fig, ax = plt.subplots(figsize=(10, max(6, top_n * 0.3)))
colors_g = ['#F44336' if v > 0 else '#2196F3' for v in top_coefs.values]
ax.barh(range(len(top_coefs)), top_coefs.values, color=colors_g)
ax.set_yticks(range(len(top_coefs)))
ax.set_yticklabels(top_coefs.index, fontsize=7)
ax.set_xlabel('Coefficient (Elastic Net Cox)')
ax.set_title('Clinical+Gene Cox: Top Feature Coefficients')
ax.axvline(0, color='gray', linestyle='-', alpha=0.5)
plt.tight_layout()
plt.savefig(os.path.join(FIGURES, 'gene_cox_coefficients.png'), dpi=150, bbox_inches='tight')
plt.close()
print("Saved gene_cox_coefficients.png")

# --- RSF feature importance ---
print("\n--- RSF Pathway Feature Importance ---")
print(fi_path.head(15).to_string())
fi_path.to_csv(os.path.join(TABLES, 'rsf_pathway_importance.csv'))

print("\n--- RSF Gene Feature Importance (top 20) ---")
fi_gene_named = fi_gene.copy()
fi_gene_named.index = [id_to_name.get(g, g) for g in fi_gene_named.index]
print(fi_gene_named.head(20).to_string())
fi_gene_named.to_csv(os.path.join(TABLES, 'rsf_gene_importance.csv'))

# Save models
joblib.dump(cph, os.path.join(MODELS, 'clinical_cox.joblib'))
joblib.dump(coxnet_path, os.path.join(MODELS, 'pathway_coxnet.joblib'))
joblib.dump(scaler_path, os.path.join(MODELS, 'pathway_scaler.joblib'))
joblib.dump(coxnet_gene, os.path.join(MODELS, 'gene_coxnet.joblib'))
joblib.dump(scaler_gene, os.path.join(MODELS, 'gene_scaler.joblib'))
joblib.dump(rsf_path, os.path.join(MODELS, 'pathway_rsf.joblib'))
joblib.dump(rsf_gene, os.path.join(MODELS, 'gene_rsf.joblib'))
joblib.dump({
    'top_genes': list(top_genes),
    'clinical_columns': list(X_clin_train.columns),
    'gene_rsf_columns': list(X_cg_rsf_train.columns),
    'pathway_rsf_columns': list(X_clin_path_train.columns),
}, os.path.join(MODELS, 'rsf_feature_metadata.joblib'))
print("\nAll models saved.")

# Final extended comparison table
final_comparison = comparison.copy()
if td_auc_results:
    final_comparison['Mean td-AUC'] = final_comparison.index.map(
        lambda n: td_auc_results.get(n, {}).get('mean_auc', np.nan))
if ibs_results:
    final_comparison['IBS'] = final_comparison.index.map(
        lambda n: ibs_results.get(n, np.nan))
if logrank_results:
    final_comparison['LogRank p'] = final_comparison.index.map(
        lambda n: logrank_results.get(n, np.nan))
final_comparison.to_csv(os.path.join(TABLES, 'final_model_comparison.csv'))
print("\n" + "=" * 60)
print("FINAL MODEL COMPARISON")
print("=" * 60)
print(final_comparison.to_string())

print("\n\n--- Pipeline complete ---")
