# TCGA-BRCA Overall Survival Prediction

Predicting overall survival in the TCGA-BRCA cohort using clinical features and RNA-seq data, comparing gene-level vs pathway-level transcriptomic representations.

## Results Summary

| Model | CV C-index | Test C-index | td-AUC | IBS | LogRank p | Features |
|---|---|---|---|---|---|---|
| **Clinical+Pathway RSF** | 0.750 | **0.838** | **0.835** | 0.299 | 8.8e-04 | 29 |
| Clinical+Pathway Cox | **0.774** | 0.757 | 0.743 | **0.215** | 3.6e-04 | 9 |
| Clinical Cox (baseline) | 0.770 | 0.735 | 0.715 | -- | 0.041 | 2 |
| Clinical+Gene Cox | 0.635 | 0.704 | 0.686 | 0.253 | 4.0e-04 | 4 |
| Clinical+Gene RSF | 0.637 | 0.663 | 0.636 | 0.316 | 0.373 | 502 |

### Key Findings

1. **Pathway-level representation outperforms gene-level** for both Cox and RSF models in this cohort.
2. **Clinical+Pathway RSF** achieves the best test c-index (0.838) and time-dependent AUC (0.835).
3. **Clinical+Pathway Cox** provides the best calibration (lowest IBS = 0.215) and is more interpretable (9 non-zero features).
4. **Gene-level models underperform** due to the p >> n problem (20,431 genes, 752 training samples, only 80 events). Heavy regularization collapses most gene coefficients to zero.
5. **Clinical features alone** (age + stage) provide a strong baseline (c-index = 0.735), consistent with known prognostic value.

### Top Pathway Features (Cox)

| Feature | Coefficient | Hazard Ratio | Direction |
|---|---|---|---|
| Age at diagnosis | 0.609 | 1.84 | Risk |
| Pathologic stage | 0.454 | 1.57 | Risk |
| Stroma score | 0.235 | 1.26 | Risk |
| G2M checkpoint | 0.131 | 1.14 | Risk |
| mTORC1 signaling | 0.128 | 1.14 | Risk |
| E2F targets | 0.120 | 1.13 | Risk |
| Estrogen response (late) | -0.164 | 0.85 | Protective |
| Immune cytotoxic | -0.186 | 0.83 | Protective |

## Cohort

- **Source**: TCGA-BRCA via GDC API
- **Patients**: 940 (after QC and filtering)
- **Events**: 100 deaths (10.6% event rate)
- **Censored**: 840
- **Train/Test split**: 752 / 188 (80/20, stratified by event)

## Project Structure

```text
tcga-brca-survival/
├── data/
│   ├── raw/                  # Downloaded GDC files
│   ├── interim/              # Intermediate processed data
│   ├── processed/            # Final modeling-ready data
│   └── external/             # Hallmark gene sets (MSigDB)
├── notebooks/
│   └── 01_data_download.py   # Data acquisition script
├── scripts/
│   ├── build_expression_matrix.py  # Expression matrix assembly
│   └── run_modeling_pipeline.py    # Steps 7-11: models + comparison
├── src/
│   ├── gdc_api.py            # GDC API utilities
│   ├── clinical.py           # Clinical data processing
│   ├── expression.py         # Expression data processing
│   ├── pathways.py           # Pathway/signature scoring
│   └── survival_models.py    # Model evaluation utilities
├── results/
│   ├── figures/              # All generated plots
│   ├── tables/               # CSV result tables
│   └── models/               # Saved model objects (.joblib)
├── requirements.txt
└── README.md
```

## Methods

### Data Acquisition (Steps 1-4)
- RNA-seq: STAR-Counts workflow, `unstranded` TPM values from GDC
- Clinical: `diagnoses` and `demographic` endpoints via GDC API
- One primary tumor sample per patient (barcode-sorted, first selected)
- OS target: `vital_status` + `days_to_death` / `days_to_last_follow_up`

### Feature Engineering (Steps 5-6)
- **Clinical**: age at diagnosis (years), pathologic stage (numeric 1-4)
- **Gene-level**: log2(TPM+1), low-expression filter on train set only (genes with TPM >= 1 in >= 20% of train samples). 60,660 -> 20,429 genes.
- **Pathway-level**: 22 Hallmark pathways + 5 custom signatures (proliferation, immune cytotoxic, immune exhaustion, stroma, hormone receptor). Mean z-score method. 27 features total.

### Models (Steps 7-9)
1. **Clinical-only Cox** (lifelines, penalizer=0.01)
2. **Clinical+Pathway Elastic Net Cox** (scikit-survival, l1_ratio=0.5, alpha tuned via 5-fold CV)
3. **Clinical+Gene Elastic Net Cox** (scikit-survival, CoxNet alpha path, 15 alphas)
4. **Clinical+Pathway RSF** (scikit-survival, tuned n_estimators, min_samples_leaf)
5. **Clinical+Gene RSF** (scikit-survival, top 500 variance genes)

### Evaluation (Step 10)
- Concordance index (c-index)
- Kaplan-Meier curves by predicted risk groups (median split)
- Log-rank test
- Time-dependent AUC (cumulative/dynamic)
- Integrated Brier Score (IBS)

### No Data Leakage
- Train/test split before any preprocessing
- Gene filtering thresholds computed on train set only
- Scaling fitted on train, applied to test
- CV for hyperparameter tuning within train set only

## Limitations

1. **Low event rate** (10.6%) limits statistical power, especially for high-dimensional gene-level models.
2. **Single cohort** — results may not generalize to other breast cancer populations.
3. **Gene-level models** are heavily regularized; most genes are zeroed out. The selected genes should not be interpreted as definitive biomarkers.
4. **Pathway scores** use a simple mean z-score approach; ssGSEA or other methods may yield different results.
5. **RSF test c-index of 0.838** for pathway model is notably higher than CV c-index (0.750), suggesting possible favorable test set composition. Should be validated with external data.
6. **No molecular subtype stratification** — different subtypes (Luminal A/B, HER2+, Basal) may have distinct survival dynamics.
7. **Observational associations only** — no causal claims can be made from these results.

## Requirements

```text
numpy
pandas
matplotlib
seaborn
scikit-learn
scikit-survival
lifelines
requests
joblib
tqdm
pyarrow
```

## Reproducibility

```bash
# Exact reproducibility (pinned versions used for reported metrics)
pip install -r requirements-lock.txt

# Or flexible install (compatible version ranges)
pip install -r requirements.txt

# Step 1-4: Download data and build cohort
python notebooks/01_data_download.py

# Step 3: Build expression matrix
python scripts/build_expression_matrix.py

# Steps 7-11: Run full modeling pipeline
python scripts/run_modeling_pipeline.py
```

Note: Data download from GDC requires internet access and may take 15-30 minutes depending on connection speed.
