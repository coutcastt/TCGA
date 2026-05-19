#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Notebook 01: Download TCGA-BRCA data from GDC
==============================================
Deliverables:
- RNA-seq file metadata (CSV)
- Clinical metadata (JSON + CSV)
- Downloaded expression files
"""

# %% [markdown]
# ## 1.1 Setup

# %%
import sys
import os
import json

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath("")), "src"))
sys.path.insert(0, os.path.abspath(os.path.join("..", "src")))

from gdc_api import (
    get_rnaseq_file_metadata, get_clinical_data,
    download_expression_files,
)

DATA_RAW = os.path.join("..", "data", "raw")
DATA_INTERIM = os.path.join("..", "data", "interim")
os.makedirs(DATA_RAW, exist_ok=True)
os.makedirs(DATA_INTERIM, exist_ok=True)

# %% [markdown]
# ## 1.2 Get RNA-seq file metadata

# %%
print("Querying GDC for TCGA-BRCA RNA-seq file metadata...")
file_meta_raw = get_rnaseq_file_metadata()
print(f"Total RNA-seq files found: {len(file_meta_raw)}")
print(f"Columns: {file_meta_raw.columns.tolist()}")
file_meta_raw.head()

# %%
# Flatten file metadata to get one row per file with case/sample info
rows = []
for _, hit in file_meta_raw.iterrows():
    file_id = hit.get("id") or hit.get("file_id")
    file_name = hit.get("file_name")
    file_size = hit.get("file_size")

    cases = hit.get("cases", [])
    if isinstance(cases, float):
        cases = []
    if isinstance(cases, dict):
        cases = [cases]

    for case in cases:
        case_id = case.get("case_id")
        submitter_id = case.get("submitter_id")
        samples = case.get("samples", [])
        if isinstance(samples, float):
            samples = []
        if isinstance(samples, dict):
            samples = [samples]
        for sample in samples:
            rows.append({
                "file_id": file_id,
                "file_name": file_name,
                "file_size": file_size,
                "case_id": case_id,
                "submitter_id": submitter_id,
                "sample_id": sample.get("sample_id"),
                "sample_submitter_id": sample.get("submitter_id"),
                "sample_type": sample.get("sample_type"),
            })

file_meta = pd.DataFrame(rows)
print(f"\nFlattened file metadata: {file_meta.shape}")
print(f"\nSample types:\n{file_meta['sample_type'].value_counts()}")
print(f"\nUnique cases: {file_meta['submitter_id'].nunique()}")
print(f"Unique files: {file_meta['file_id'].nunique()}")

# %%
# Save file metadata
file_meta.to_csv(os.path.join(DATA_INTERIM, "rnaseq_file_metadata.csv"), index=False)
print("Saved rnaseq_file_metadata.csv")

# %% [markdown]
# ## 1.3 Get clinical data

# %%
print("Querying GDC for TCGA-BRCA clinical data...")
clinical_raw = get_clinical_data()
print(f"Total cases: {len(clinical_raw)}")

# Save raw clinical JSON
with open(os.path.join(DATA_RAW, "clinical_raw.json"), "w") as f:
    json.dump(clinical_raw, f, indent=2)
print("Saved clinical_raw.json")

# %% [markdown]
# ## 1.4 Download expression files

# %%
# Select primary tumor samples only for download
primary_files = file_meta[file_meta["sample_type"] == "Primary Tumor"]
print(f"Primary Tumor files: {len(primary_files)}")

# If multiple files per case, keep first after deterministic sort
primary_files = primary_files.sort_values(by=["submitter_id", "file_name"]).reset_index(drop=True)
primary_files_dedup = primary_files.drop_duplicates(subset=["submitter_id"], keep="first")
print(f"Unique primary tumor files (one per patient): {len(primary_files_dedup)}")

file_ids_to_download = primary_files_dedup["file_id"].tolist()
print(f"\nWill download {len(file_ids_to_download)} expression files")

# %%
# Download expression files
EXPR_DIR = os.path.join(DATA_RAW, "expression_files")
os.makedirs(EXPR_DIR, exist_ok=True)

# Check how many are already downloaded
already_downloaded = set()
if os.path.exists(EXPR_DIR):
    already_downloaded = set(os.listdir(EXPR_DIR))

to_download = [fid for fid in file_ids_to_download if fid not in already_downloaded]
print(f"Already downloaded: {len(already_downloaded)}")
print(f"Remaining to download: {len(to_download)}")

if to_download:
    download_expression_files(to_download, EXPR_DIR, batch_size=30)
    print("Download complete.")
else:
    print("All files already downloaded.")

# %%
# Verify downloads
downloaded_dirs = os.listdir(EXPR_DIR)
print(f"\nDownloaded directories: {len(downloaded_dirs)}")
print(f"Expected: {len(file_ids_to_download)}")
print(f"Coverage: {len(set(downloaded_dirs) & set(file_ids_to_download))}/{len(file_ids_to_download)}")

# %%
# Save the file map for expression matrix building
file_map = dict(zip(primary_files_dedup["file_id"], primary_files_dedup["file_name"]))
pd.DataFrame(list(file_map.items()), columns=["file_id", "file_name"]).to_csv(
    os.path.join(DATA_INTERIM, "expression_file_map.csv"), index=False,
)
print("Saved expression_file_map.csv")
print("\n--- Step 1 complete ---")
