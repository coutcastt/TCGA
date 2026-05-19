"""Utilities for querying the GDC API."""
import io
import json
import os
import tarfile
import time
from pathlib import Path

import pandas as pd
import requests
from tqdm import tqdm

GDC_FILES_ENDPOINT = "https://api.gdc.cancer.gov/files"
GDC_CASES_ENDPOINT = "https://api.gdc.cancer.gov/cases"
GDC_DATA_ENDPOINT = "https://api.gdc.cancer.gov/data"

PROJECT_ID = "TCGA-BRCA"


def query_gdc(endpoint: str, filters: dict, fields: list[str],
              size: int = 5000) -> list[dict]:
    """Page through GDC API and return all hits."""
    all_hits: list[dict] = []
    from_ = 0
    while True:
        params = {
            "filters": json.dumps(filters),
            "fields": ",".join(fields),
            "format": "JSON",
            "size": size,
            "from": from_,
        }
        resp = requests.get(endpoint, params=params, timeout=60)
        resp.raise_for_status()
        data = resp.json()["data"]
        hits = data["hits"]
        if not hits:
            break
        all_hits.extend(hits)
        from_ += size
        if from_ >= data["pagination"]["total"]:
            break
    return all_hits


def get_rnaseq_file_metadata() -> pd.DataFrame:
    """Get metadata for TCGA-BRCA STAR - Counts RNA-seq files."""
    filters = {
        "op": "and",
        "content": [
            {"op": "=", "content": {"field": "cases.project.project_id", "value": PROJECT_ID}},
            {"op": "=", "content": {"field": "data_category", "value": "Transcriptome Profiling"}},
            {"op": "=", "content": {"field": "data_type", "value": "Gene Expression Quantification"}},
            {"op": "=", "content": {"field": "experimental_strategy", "value": "RNA-Seq"}},
            {"op": "=", "content": {"field": "analysis.workflow_type", "value": "STAR - Counts"}},
        ],
    }
    fields = [
        "file_id",
        "file_name",
        "file_size",
        "cases.case_id",
        "cases.submitter_id",
        "cases.samples.sample_id",
        "cases.samples.submitter_id",
        "cases.samples.sample_type",
        "cases.samples.portions.analytes.aliquots.aliquot_id",
        "analysis.workflow_type",
    ]
    hits = query_gdc(GDC_FILES_ENDPOINT, filters, fields)
    return pd.json_normalize(hits)


def get_clinical_data() -> list[dict]:
    """Get clinical data for TCGA-BRCA cases."""
    filters = {
        "op": "=",
        "content": {"field": "project.project_id", "value": PROJECT_ID},
    }
    fields = [
        "case_id",
        "submitter_id",
        "demographic.vital_status",
        "demographic.days_to_death",
        "demographic.gender",
        "demographic.race",
        "demographic.ethnicity",
        "diagnoses.age_at_diagnosis",
        "diagnoses.days_to_last_follow_up",
        "diagnoses.tumor_stage",
        "diagnoses.ajcc_pathologic_stage",
        "diagnoses.ajcc_pathologic_t",
        "diagnoses.ajcc_pathologic_n",
        "diagnoses.ajcc_pathologic_m",
        "diagnoses.morphology",
        "diagnoses.primary_diagnosis",
        "diagnoses.site_of_resection_or_biopsy",
    ]
    hits = query_gdc(GDC_CASES_ENDPOINT, filters, fields)
    return hits


def download_expression_files(file_ids: list[str], out_dir: str,
                              batch_size: int = 50) -> None:
    """Download expression files from GDC in batches."""
    os.makedirs(out_dir, exist_ok=True)
    for i in tqdm(range(0, len(file_ids), batch_size),
                  desc="Downloading batches"):
        batch = file_ids[i:i + batch_size]
        payload = {"ids": batch}
        resp = requests.post(GDC_DATA_ENDPOINT, json=payload,
                             headers={"Content-Type": "application/json"},
                             timeout=300)
        resp.raise_for_status()

        _safe_extract_tar(resp.content, out_dir)
        time.sleep(0.5)


def _safe_extract_tar(content: bytes, out_dir: str) -> None:
    """Extract tar archive with path traversal validation."""
    out_root = Path(out_dir).resolve()
    with tarfile.open(fileobj=io.BytesIO(content)) as tar:
        for member in tar.getmembers():
            target = (out_root / member.name).resolve()
            if not str(target).startswith(str(out_root) + os.sep):
                raise ValueError(f"Unsafe archive path: {member.name}")
        tar.extractall(path=out_root)
