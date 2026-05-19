"""Utilities for building the gene expression matrix."""
import os
import pandas as pd
from tqdm import tqdm


def read_star_counts_file(filepath: str) -> pd.Series:
    """Read a single STAR - Counts file and return TPM values."""
    df = pd.read_csv(filepath, sep="\t", comment="#", header=0)
    # Columns: gene_id, gene_name, gene_type, unstranded, stranded_first,
    #          stranded_second, tpm_unstranded, fpkm_unstranded, fpkm_uq_unstranded
    df = df.rename(columns={
        df.columns[0]: "gene_id",
        df.columns[1]: "gene_name",
    })
    # Use tpm_unstranded
    tpm_col = [c for c in df.columns if c.lower() == "tpm_unstranded"]
    if tpm_col:
        series = df.set_index("gene_id")[tpm_col[0]]
    else:
        # Fallback: use the 7th column (0-indexed 6) which is tpm_unstranded
        if df.shape[1] <= 6:
            raise ValueError(f"Unexpected STAR format in {filepath}")
        series = df.set_index("gene_id").iloc[:, 6]
    series.name = "tpm"
    return series


def build_expression_matrix(file_map: dict[str, str],
                            data_dir: str) -> pd.DataFrame:
    """Build expression matrix from downloaded STAR - Counts files.
    
    Args:
        file_map: dict mapping file_id -> file_name
        data_dir: directory containing downloaded files
        
    Returns:
        DataFrame with genes as rows, samples (file_ids) as columns, TPM values
    """
    series_list = []
    valid_ids = []
    for file_id, file_name in tqdm(file_map.items(), desc="Reading expression files"):
        fpath = os.path.join(data_dir, file_id, file_name)
        if not os.path.exists(fpath):
            continue
        try:
            s = read_star_counts_file(fpath)
            s.name = file_id
            series_list.append(s)
            valid_ids.append(file_id)
        except Exception as e:
            print(f"Error reading {file_id}: {e}")
    if not series_list:
        raise ValueError("No expression files were successfully parsed.")
    expr_matrix = pd.concat(series_list, axis=1)
    return expr_matrix


def filter_low_expression(expr: pd.DataFrame,
                          min_tpm: float = 1.0,
                          min_fraction: float = 0.2) -> pd.DataFrame:
    """Filter low-expression genes.
    
    Keeps genes where at least `min_fraction` of samples have TPM >= `min_tpm`.
    This filter uses only expression values, not the target.
    """
    n_samples = expr.shape[1]
    keep = (expr >= min_tpm).sum(axis=1) >= (min_fraction * n_samples)
    return expr.loc[keep]
