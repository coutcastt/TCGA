"""Utilities for building the clinical table."""
import numpy as np
import pandas as pd


STAGE_MAP = {
    "stage i": 1, "stage ia": 1, "stage ib": 1,
    "stage ii": 2, "stage iia": 2, "stage iib": 2,
    "stage iii": 3, "stage iiia": 3, "stage iiib": 3, "stage iiic": 3,
    "stage iv": 4,
    "stage x": np.nan, "not reported": np.nan,
}


def flatten_clinical(raw_cases: list[dict]) -> pd.DataFrame:
    """Flatten GDC clinical JSON into a patient-level DataFrame."""
    rows = []
    for case in raw_cases:
        row = {
            "case_id": case.get("case_id"),
            "submitter_id": case.get("submitter_id"),
            "vital_status": case.get("demographic", {}).get("vital_status"),
            "days_to_death": case.get("demographic", {}).get("days_to_death"),
            "gender": case.get("demographic", {}).get("gender"),
            "race": case.get("demographic", {}).get("race"),
            "ethnicity": case.get("demographic", {}).get("ethnicity"),
        }
        diagnoses = case.get("diagnoses", [])
        if diagnoses:
            dx = diagnoses[0]
            row["age_at_diagnosis"] = dx.get("age_at_diagnosis")
            row["days_to_last_follow_up"] = dx.get("days_to_last_follow_up")
            row["ajcc_pathologic_stage"] = dx.get("ajcc_pathologic_stage")
            row["ajcc_pathologic_t"] = dx.get("ajcc_pathologic_t")
            row["ajcc_pathologic_n"] = dx.get("ajcc_pathologic_n")
            row["ajcc_pathologic_m"] = dx.get("ajcc_pathologic_m")
            row["primary_diagnosis"] = dx.get("primary_diagnosis")
        rows.append(row)
    return pd.DataFrame(rows)


def build_os_target(df: pd.DataFrame) -> pd.DataFrame:
    """Add event_os, os_time, age_at_diagnosis_years, stage_numeric."""
    df = df.copy()

    # Event indicator: 1 = dead, 0 = alive; unknown -> NaN
    status_map = {"Dead": 1, "dead": 1, "Alive": 0, "alive": 0}
    df["event_os"] = df["vital_status"].map(status_map)

    # OS time: days_to_death for dead, days_to_last_follow_up for alive
    df["os_time"] = np.where(
        df["event_os"] == 1,
        df["days_to_death"],
        df["days_to_last_follow_up"],
    )
    df["os_time"] = pd.to_numeric(df["os_time"], errors="coerce")

    # Age in years (GDC stores age_at_diagnosis in days)
    df["age_at_diagnosis_years"] = pd.to_numeric(
        df["age_at_diagnosis"], errors="coerce"
    ) / 365.25

    # Stage numeric
    stage_lower = df["ajcc_pathologic_stage"].str.lower().str.strip()
    df["stage_numeric"] = stage_lower.map(STAGE_MAP)

    return df


def sanity_check_clinical(df: pd.DataFrame) -> dict:
    """Run sanity checks on the clinical table."""
    checks = {}
    checks["n_patients"] = len(df)
    checks["n_duplicated_submitter_id"] = df["submitter_id"].duplicated().sum()
    checks["n_missing_os_time"] = df["os_time"].isna().sum()
    checks["n_negative_os_time"] = (df["os_time"] < 0).sum()
    checks["n_zero_os_time"] = (df["os_time"] == 0).sum()
    checks["n_events"] = df["event_os"].sum()
    checks["n_censored"] = (df["event_os"] == 0).sum()
    checks["event_rate"] = df["event_os"].mean()
    checks["n_missing_age"] = df["age_at_diagnosis_years"].isna().sum()
    checks["n_missing_stage"] = df["stage_numeric"].isna().sum()
    return checks
