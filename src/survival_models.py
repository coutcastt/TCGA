"""Survival model training and evaluation utilities."""
import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import StandardScaler
from sksurv.linear_model import CoxnetSurvivalAnalysis
from sksurv.ensemble import RandomSurvivalForest
from sksurv.metrics import concordance_index_censored
from lifelines.statistics import logrank_test


def make_survival_target(event: np.ndarray, time: np.ndarray) -> np.ndarray:
    """Create structured array for scikit-survival."""
    return np.array(
        list(zip(event.astype(bool), time.astype(float))),
        dtype=[("event", bool), ("time", float)],
    )


def evaluate_cindex(y_true: np.ndarray, risk_scores: np.ndarray) -> float:
    """Compute Harrell's c-index."""
    events = y_true["event"]
    times = y_true["time"]
    c, _, _, _, _ = concordance_index_censored(events, times, risk_scores)
    return c


def cross_validate_coxnet(X: pd.DataFrame, y: np.ndarray,
                          alphas: np.ndarray | None = None,
                          l1_ratio: float = 0.5,
                          n_folds: int = 5,
                          random_state: int = 42) -> dict:
    """Cross-validate CoxnetSurvivalAnalysis and return best alpha."""
    skf = StratifiedKFold(n_splits=n_folds, shuffle=True, random_state=random_state)
    if alphas is None:
        alphas = np.logspace(-4, 2, 50)

    cv_scores = {a: [] for a in alphas}

    for train_idx, val_idx in skf.split(X, y["event"]):
        X_train, X_val = X.iloc[train_idx], X.iloc[val_idx]
        y_train, y_val = y[train_idx], y[val_idx]

        scaler = StandardScaler()
        X_train_sc = pd.DataFrame(
            scaler.fit_transform(X_train),
            columns=X_train.columns, index=X_train.index,
        )
        X_val_sc = pd.DataFrame(
            scaler.transform(X_val),
            columns=X_val.columns, index=X_val.index,
        )

        model = CoxnetSurvivalAnalysis(
            l1_ratio=l1_ratio, alphas=alphas,
            fit_baseline_model=True, max_iter=100000,
        )
        try:
            model.fit(X_train_sc, y_train)
        except Exception as e:
            print(f"  CoxNet CV fold failed: {e}")
            continue

        for i, a in enumerate(model.alphas_):
            try:
                pred = X_val_sc.values @ model.coef_[:, i]
                c = evaluate_cindex(y_val, pred)
                if a in cv_scores:
                    cv_scores[a].append(c)
            except Exception:
                pass

    # Only accept alphas with scores from all folds
    mean_scores = {a: np.mean(s) for a, s in cv_scores.items()
                   if len(s) == n_folds}
    if not mean_scores:
        # Fallback: accept alphas with any scores
        mean_scores = {a: np.mean(s) for a, s in cv_scores.items()
                       if len(s) > 0}
    if not mean_scores:
        return {"best_alpha": alphas[len(alphas) // 2], "cv_scores": {}}

    best_alpha = max(mean_scores, key=mean_scores.get)
    return {
        "best_alpha": best_alpha,
        "best_cv_cindex": mean_scores[best_alpha],
        "cv_scores": mean_scores,
    }


def train_final_coxnet(X_train: pd.DataFrame, y_train: np.ndarray,
                       alpha: float, l1_ratio: float = 0.5) -> tuple:
    """Train final CoxNet model with given alpha."""
    scaler = StandardScaler()
    X_sc = pd.DataFrame(
        scaler.fit_transform(X_train),
        columns=X_train.columns, index=X_train.index,
    )
    model = CoxnetSurvivalAnalysis(
        l1_ratio=l1_ratio, alphas=[alpha],
        fit_baseline_model=True, max_iter=100000,
    )
    model.fit(X_sc, y_train)
    return model, scaler


def train_rsf(X_train: pd.DataFrame, y_train: np.ndarray,
              n_estimators: int = 200, max_depth: int | None = None,
              min_samples_split: int = 10, min_samples_leaf: int = 5,
              max_features: str = "sqrt",
              random_state: int = 42) -> RandomSurvivalForest:
    """Train a Random Survival Forest."""
    rsf = RandomSurvivalForest(
        n_estimators=n_estimators,
        max_depth=max_depth,
        min_samples_split=min_samples_split,
        min_samples_leaf=min_samples_leaf,
        max_features=max_features,
        random_state=random_state,
        n_jobs=-1,
    )
    rsf.fit(X_train, y_train)
    return rsf


def km_by_risk_group(times: np.ndarray, events: np.ndarray,
                     risk_scores: np.ndarray,
                     n_groups: int = 2) -> dict:
    """Split patients into risk groups and run KM + log-rank."""
    if n_groups == 2:
        median_risk = np.median(risk_scores)
        groups = np.where(risk_scores > median_risk, "High", "Low")
    else:
        quantiles = np.percentile(risk_scores,
                                  np.linspace(0, 100, n_groups + 1)[1:-1])
        groups = np.digitize(risk_scores, quantiles)

    result = {"groups": groups}

    if n_groups == 2:
        high_mask = groups == "High"
        lr = logrank_test(
            times[high_mask], times[~high_mask],
            events[high_mask], events[~high_mask],
        )
        result["logrank_p"] = lr.p_value
        result["logrank_stat"] = lr.test_statistic

    return result
