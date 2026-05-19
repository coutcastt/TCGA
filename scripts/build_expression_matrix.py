#!/usr/bin/env python
"""Build gene expression matrix from downloaded STAR-Counts files."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
import pandas as pd
import numpy as np
from tqdm import tqdm

DATA_RAW = os.path.join(os.path.dirname(__file__), '..', 'data', 'raw')
DATA_INTERIM = os.path.join(os.path.dirname(__file__), '..', 'data', 'interim')

file_map_df = pd.read_csv(os.path.join(DATA_INTERIM, 'expression_file_map.csv'))
file_map = dict(zip(file_map_df['file_id'], file_map_df['file_name']))
if not file_map:
    raise ValueError("Mapping CSV is empty or malformed: no files to process.")
print(f'Files to process: {len(file_map)}')

EXPR_DIR = os.path.join(DATA_RAW, 'expression_files')

# Read reference file for gene list
first_fid = list(file_map.keys())[0]
first_fname = file_map[first_fid]
fpath = os.path.join(EXPR_DIR, first_fid, first_fname)
df_ref = pd.read_csv(fpath, sep='\t', comment='#')
df_ref = df_ref[~df_ref.iloc[:, 0].str.startswith('N_')]
gene_ids = df_ref.iloc[:, 0].values
gene_names = df_ref.iloc[:, 1].values
gene_id_to_name = dict(zip(gene_ids, gene_names))
print(f'Genes per file: {len(gene_ids)}')

# Pre-allocate matrix
n_genes = len(gene_ids)
n_samples = len(file_map)
tpm_matrix = np.zeros((n_genes, n_samples), dtype=np.float32)
valid_file_ids = []
col_idx = 0
errors = []

for file_id, file_name in tqdm(file_map.items(), desc='Reading'):
    fpath = os.path.join(EXPR_DIR, file_id, file_name)
    if not os.path.exists(fpath):
        errors.append(file_id)
        continue
    try:
        df = pd.read_csv(fpath, sep='\t', comment='#', usecols=[0, 6],
                         names=['gene_id', 'tpm'], header=0)
        df = df[~df['gene_id'].str.startswith('N_')]
        file_gene_ids = df['gene_id'].values
        if not np.array_equal(file_gene_ids, gene_ids):
            if set(file_gene_ids) == set(gene_ids):
                df = df.set_index('gene_id').reindex(gene_ids).reset_index()
            else:
                print(f'Gene mismatch in {file_id}, skipping')
                errors.append(file_id)
                continue
        tpm_matrix[:, col_idx] = df['tpm'].values.astype(np.float32)
        valid_file_ids.append(file_id)
        col_idx += 1
    except Exception as e:
        errors.append(file_id)
        print(f'Error {file_id}: {e}')

tpm_matrix = tpm_matrix[:, :col_idx]
print(f'\nRead: {col_idx}, Errors: {len(errors)}')

# Build DataFrames
expr_by_id = pd.DataFrame(tpm_matrix, index=gene_ids, columns=valid_file_ids)
print(f'Expression matrix (gene_id): {expr_by_id.shape}')

# Gene-name indexed version
expr_by_name = expr_by_id.copy()
expr_by_name.index = [gene_id_to_name.get(g, g) for g in expr_by_name.index]
expr_by_name = expr_by_name.groupby(expr_by_name.index).max()
print(f'Expression matrix (gene_name): {expr_by_name.shape}')

# Save
expr_by_id.to_parquet(os.path.join(DATA_INTERIM, 'expression_matrix_tpm.parquet'))
expr_by_name.to_parquet(os.path.join(DATA_INTERIM, 'expression_matrix_tpm_by_genename.parquet'))
pd.DataFrame(list(gene_id_to_name.items()), columns=['gene_id', 'gene_name']).to_csv(
    os.path.join(DATA_INTERIM, 'gene_id_to_name.csv'), index=False)

# Checks
print(f'\nNaN: {np.isnan(tpm_matrix).sum()}')
print(f'All-zero genes: {(expr_by_id.sum(axis=1) == 0).sum()}')
print('TPM median per sample stats:')
print(expr_by_id.median(axis=0).describe())
print('\n--- Expression matrix complete ---')
