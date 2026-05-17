"""Pathway/signature feature engineering."""
import numpy as np
import pandas as pd


def ssgsea_score(expr_sample: pd.Series, gene_set: set) -> float:
    """Simple single-sample GSEA-like score.
    
    Rank-based enrichment score:
    1. Rank genes by expression
    2. Walk through ranked list
    3. Score = sum of weighted hits - sum of weighted misses
    
    This is a simplified ssGSEA implementation sufficient for pathway scoring.
    """
    ranked = expr_sample.rank(ascending=True, method="min")
    n = len(ranked)
    genes_in_set = set(ranked.index) & gene_set
    if len(genes_in_set) == 0:
        return 0.0

    sorted_idx = ranked.sort_values().index
    in_set = sorted_idx.isin(genes_in_set)

    ranks = ranked[sorted_idx].values
    hits = np.where(in_set, np.abs(ranks), 0)
    hit_sum = hits.sum()
    if hit_sum == 0:
        return 0.0
    hits_norm = np.cumsum(hits / hit_sum)

    misses = np.where(~in_set, 1.0, 0)
    miss_sum = misses.sum()
    if miss_sum == 0:
        return 1.0
    misses_norm = np.cumsum(misses / miss_sum)

    es = (hits_norm - misses_norm).sum()
    return es


def compute_mean_z_score(expr: pd.DataFrame, gene_set: set) -> pd.Series:
    """Compute mean z-score of a gene set across samples.
    
    For each gene: z-score across samples, then average z-scores for genes in the set.
    This is a common, simple, and interpretable pathway scoring method.
    """
    genes_present = list(gene_set & set(expr.index))
    if not genes_present:
        return pd.Series(0, index=expr.columns)
    sub = expr.loc[genes_present]
    z = sub.subtract(sub.mean(axis=1), axis=0).div(sub.std(axis=1) + 1e-8, axis=0)
    return z.mean(axis=0)


def load_hallmark_gmt(gmt_path: str) -> dict[str, set[str]]:
    """Load gene sets from a GMT file."""
    gene_sets = {}
    with open(gmt_path) as f:
        for line in f:
            parts = line.strip().split("\t")
            name = parts[0]
            genes = set(parts[2:])
            gene_sets[name] = genes
    return gene_sets


def build_pathway_features(expr: pd.DataFrame,
                           gene_sets: dict[str, set[str]],
                           method: str = "mean_z") -> pd.DataFrame:
    """Build pathway feature matrix.
    
    Args:
        expr: gene expression matrix (genes x samples)
        gene_sets: dict of pathway_name -> set of gene symbols
        method: 'mean_z' for mean z-score, 'ssgsea' for ssGSEA-like
    
    Returns:
        DataFrame with samples as rows, pathways as columns
    """
    scores = {}
    for name, gs in gene_sets.items():
        if method == "mean_z":
            scores[name] = compute_mean_z_score(expr, gs)
        elif method == "ssgsea":
            scores[name] = expr.apply(lambda col: ssgsea_score(col, gs))
        else:
            raise ValueError(f"Unknown method: {method}")
    return pd.DataFrame(scores)
