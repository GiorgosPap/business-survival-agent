# What interval methods fit a LightGBM survival probability?

Research for issue #8 (map: #2). Feeds the grilling ticket #9 ("How is the **Survival Probability** interval computed, and when is confidence low?").
Researched 2026-12-03 against primary sources: papers (arXiv), library source code at pinned commits, and official docs. Terms in **bold** are from `GLOSSARY.md`.

## TL;DR

- **Venn-Abers (IVAP / CVAP) is the only method here that gives a probability interval with a stated guarantee for a single Prospective Opening.** It outputs a pair `(p0, p1)`, with `p0 < p1`. Under i.i.d. data, one of the two is perfectly calibrated. It also calibrates the model, and in the same step gives a point **Survival Probability** `p = p1 / (1 - p0 + p1)`. Inference is `O(log k)` per cell after a one-off `O(k log k)` fit. An area scan of hundreds of cells costs about the same as the LightGBM predict itself. [VPF15 §2, Prop. 1–2; venn-abers src]
- **The width `p1 - p0` measures how much calibration data supports that score region (epistemic).** It does not measure how uncertain the outcome itself is. The paper says the two values "are close to each other for large training sets". So with about 2k 2022 **Openings** as the calibration set, expect narrow intervals in dense score regions and wide ones at the extremes. [VPF15 §2]
- **Bootstrap or seed ensembles of LightGBM give a spread of model estimates, not a coverage guarantee.** They show model instability, not bias. Each member still needs calibrating. They cost B times the predict calls, which is still cheap at hundreds of cells. [MPU20; LightGBM docs]
- **Conformal classification (MAPIE `SplitConformalClassifier`, crepes `WrapClassifier`) gives label sets or p-values, not an interval on the probability.** For a binary outcome the set is `{Survival}`, `{Closure}`, both or neither. That suits "is this call confident?", not "58% (51–64%)". [MAPIE src; crepes src]
- **Quantile approaches do not apply.** LightGBM's `quantile` objective is regression-only, and quantiles of a 0/1 label are just 0 or 1. **Platt/isotonic calibration gives calibrated points with no interval** (scikit-learn docs).
- **Theory caps what is possible.** No distribution-free interval for `P(Y=1 | X=x)` gets short as data grows [Barber20]. Distribution-free calibration needs binning-type calibrators; Platt scaling does not qualify [GPR20]. Any useful interval therefore rests on assumptions: i.i.d. calibration data for Venn-Abers, or a model for the bootstrap.
- **Library pick:** `mapie.calibration.VennAbersCalibrator` (MAPIE ≥ 1.3.0, `p0_p1_output` since 1.4.0; based on the ip200 code) or the standalone `venn-abers` package. Both accept a prefit LightGBM model. crepes has no Venn-Abers for classification.

## Comparison

| Method | What the interval means | Inference cost for an area scan (N cells) | Interaction with calibration | Python support |
|---|---|---|---|---|
| **Inductive Venn-Abers (IVAP)** | `[p0, p1]` = lower/upper probability. One of them is perfectly calibrated under i.i.d. Width = scarcity of calibration data near this score | 1 LightGBM predict + `O(log k)` lookup per cell | *Is* the calibrator (regularised isotonic). Replaces Platt/isotonic | MAPIE `VennAbersCalibrator(cv="prefit")`, `venn-abers` `VennAbers` / `VennAbersCalibrator(inductive=True)` |
| **Cross Venn-Abers (CVAP)** | K pairs `(p0, p1)`, merged by geometric means. Validity was found empirically, not proven | K LightGBM predicts + K lookups | Same. The paper reports it "consistently outperform[s]" Platt and isotonic | MAPIE `inductive=False, n_splits=K`; `venn-abers` `inductive=False, n_splits=K` |
| **Bootstrap / seed ensemble** | Percentile spread of B model estimates = sampling variability of the estimator. No coverage guarantee for the true probability; ignores bias | B predicts per cell | Members must be calibrated (or calibrate the mean). The interval of uncalibrated members is in the wrong units | DIY: B × `LGBMClassifier` with resampled data / different `seed`, `bagging_*` |
| **Conformal classification (split / Mondrian)** | Label set with marginal (or per-category) coverage ≥ 1−α; or per-class conformal p-values. Not a probability interval | 1 predict + quantile lookup | Works on any score. Better calibrated scores give more efficient (smaller) sets | MAPIE `SplitConformalClassifier` (`lac`, `aps`, …); crepes `WrapClassifier.calibrate(..., mc=...)` + `predict_set` / `predict_p` |
| **Quantile regression** | Not meaningful for a 0/1 label | n/a | n/a | LightGBM `objective="quantile"` is regression-only |
| **Platt (sigmoid) / isotonic** | No interval: calibrated point probability only | 1 predict + O(1)/O(log k) | Is calibration | scikit-learn `CalibratedClassifierCV`, `FrozenEstimator` |
| **Binning + binomial CI** (Gupta et al.) | Distribution-free CI on the calibrated probability *of the bin* the score falls in | 1 predict + bin lookup | Is calibration (histogram binning) | Not packaged in the libraries reviewed (crepes `extras.binning` only bins values); simple to hand-roll |

## Findings per method

### 1. Venn-Abers predictors (IVAP, CVAP)

**What it is.** Split the training data into a proper training set (fit LightGBM) and a calibration set of size `k`, and score the calibration objects. For a new object with score `s`, fit isotonic regression to the calibration pairs plus `(s, 0)` to get `f0`, and plus `(s, 1)` to get `f1`. The prediction is `(p0, p1) := (f0(s), f1(s))`. [VPF15 §2]

- "the multiprobability prediction (p0, p1) output by an IVAP always satisfies p0 < p1, and so p0 and p1 can be interpreted as the lower and upper probabilities, respectively; in practice, they are close to each other for large training sets." [VPF15 §2]
- **Validity (Prop. 1):** "There is a selector S such that P_S is perfectly calibrated for Y provided the random observations … are i.i.d." Perfect calibration means `E(Y | P) = P`. This is a calibration guarantee: among cases given probability p, a share p survive. It is **not** "the true probability for this opening lies in `[p0, p1]` with 95% confidence". There is no confidence level to choose. [VPF15 §2]
- **Cost (Prop. 2):** the prediction rule is computed "in time O(k log k) and space O(k). Its application to each test object takes time O(log k)." [VPF15 §2] With hundreds of cells, the cost is negligible next to feature building.
- **Point estimate:** under log loss, the minimax merge is `p = p1 / (1 - p0 + p1)` (CVAP: `GM(p1) / (GM(1 - p0) + GM(p1))`). [VPF15 §3–4] This is exactly what `calc_probs` in the `venn-abers` source computes. [venn-abers src]
- **Bounded output:** the log-minimax IVAP's `p` lies in `[1/(k₋+2), 1 − 1/(k₊+2)]`, where k₋ and k₊ are the numbers of negative and positive calibration labels. It never outputs 0 or 1. [VPF15 §5.1]
- **Relation to calibration:** VPF15 calls it "a regularized version" of isotonic calibration "which helps them resist overfitting". It notes that isotonic regression "is more prone to overfitting than Platt's scaling … when data is scarce", and that Platt's weakness is that "the optimal calibration curve g is quite often far from being a sigmoid". [VPF15 §1, §5.1] So Venn-Abers *replaces* the Platt/isotonic step; do not stack it on top of another calibrator.
- **Empirical:** "CVAPs consistently outperform" Platt and isotonic in the paper's experiments. IVAPs beat isotonic "consistently … for smaller data sets even when using Brier loss". [VPF15 §1, §6]
- **CVAP validity is empirical only:** "Validity … is satisfied by IVAPs automatically, and the experimental results reported in this paper suggest that it is inherited by CVAPs." [VPF15 §1] CVAP also needs K refits of LightGBM and K predicts per cell.
- **The interval MAPIE/venn-abers return.** `predict_proba(X, p0_p1_output=True)` returns `(p_prime, p0_p1)`. In the CVAP case `p0_p1` stacks the K `p0` columns and then the K `p1` columns. [MAPIE `calibration.py`; venn-abers `VennAbersCalibrator.predict_proba`] Note: `venn-abers`' `predict_interval` is the *regression* (Venn-Abers regression) interval, not the classification one. [venn-abers src]

**Fit for this project (reasoning, not from a source).** Treat the 2022 validation **Openings** as the calibration set (`cv="prefit"` on the 2020–21 model). This fits the backtest split in PLAN §2, which already reserves 2022. The width `p1 - p0` widens where few calibration points have similar scores. That is a natural input to "Confidence: low". The i.i.d. assumption is broken by the time shift (2022 → 2023 → 2027 **Openings**), so the guarantee is nominal. Check coverage and calibration empirically on the 2023 test set (reliability plot / ECE, already in PLAN's metrics). A per-**Walk-in Category** (Mondrian-style) calibrator would split about 2k points 11 ways (~200 each), so intervals would be wide. Calibrating globally on the score is the likely default.

### 2. Bootstrap / bagged / seed ensembles

- LightGBM has no native uncertainty or interval output. `predict_proba` returns class probabilities, leaf indices or SHAP contributions only. The docs warn that class-weighting parameters "will result in poor estimates of the individual class probabilities. You may want to consider performing probability calibration". [LGBM API] The Parameters page has no interval or uncertainty parameter. Its `bagging_fraction` samples "without resampling", so it is not a bootstrap. A true bootstrap needs resampled training sets outside LightGBM. [LGBM params]
- Malinin, Prokhorenkova & Ustimenko find that ensembles of gradient boosting models "detect anomalous inputs well" but improve predicted total uncertainty "only to a limited extent". They propose a "virtual ensemble" from one model to cut the cost. [MPU20]
- **What the interval means (reasoning):** the percentile spread of B member probabilities estimates how much the *fitted model* would vary under resampling. It ignores model bias and makes no frequentist coverage claim about the true **Survival Probability**. It is the right tool for the **Neighbour Lift** CI already in PLAN §5 (a bootstrap of a *metric* over test cases). It is a weaker tool for a per-opening probability interval.
- **Calibration interaction:** calibrate each member (or the averaged output) before reading the spread. Otherwise the interval is in uncalibrated units. scikit-learn's `CalibratedClassifierCV(ensemble=True)` already averages k (classifier, calibrator) pairs, but it exposes only the mean, not the spread. [sklearn calibration]
- **Cost:** B × predict per cell. With B = 50 and a few hundred cells this is still sub-second. It is B× training time and B× model artefacts in `models-mcp`, though.

### 3. Conformal prediction for classification

- **MAPIE** (`mapie.classification.SplitConformalClassifier`, `CrossConformalClassifier`; v1 API) "Computes prediction sets", with conformity scores `lac`, `top_k`, `aps`, `raps`. It supports a prefit estimator (`prefit=True`) and a `confidence_level`. The output is `(predicted_labels, predicted_sets)`. [MAPIE `classification.py`]
- **crepes** (`WrapClassifier`): `calibrate(X, y, oob=False, class_cond=False, nc=hinge, mc=None)` fits a (Mondrian) conformal classifier. `class_cond=True` makes it class-conditional, and `mc` takes Mondrian categories such as **Walk-in Category**. `predict_set(..., confidence=0.95)` returns label sets, and `predict_p` returns conformal p-values per class. [crepes `base.py`] crepes has no Venn-Abers classifier. Its Venn-Abers-like tool, conformal predictive systems, is for regression.
- **Meaning:** for binary **Survival**, a 90% set is `{Survival}`, `{Closure}`, `{Survival, Closure}` (cannot tell) or empty. Coverage is marginal (or per Mondrian category). This is not an interval on the probability, so it does not match the UI's "probability + interval" card. It could still back a binary "Confidence: low" flag (set = both labels).
- **Calibration interaction:** coverage holds for any score, calibrated or not. Calibration affects only efficiency (set sizes). Conformal p-values ≠ probabilities. VPF15 lists as an advantage of Venn prediction over conformal prediction that "Venn predictors output probabilities rather than p-values". [VPF15 §1]
- **Cost:** 1 predict + a quantile comparison per cell.

### 4. Quantile approaches

- LightGBM's `quantile` objective is listed under regression, and its `alpha` applies to "`huber` and `quantile` `regression` applications". `binary` is the log-loss classification objective. [LGBM params]
- **Reasoning:** a conditional quantile of a {0,1} label is itself 0 or 1, so quantile regression on the label gives no probability interval. Quantile/CQR methods (MAPIE regression, crepes `WrapRegressor`) only make sense if the target is continuous, such as months survived. The project's target is binary **Survival**.

### 5. Platt / isotonic calibration (scikit-learn)

- Sigmoid "is most effective for small sample sizes or when the un-calibrated model is under-confident". Isotonic "is more prone to overfitting, especially on small datasets". "'isotonic' will perform as well as or better than 'sigmoid' when there is enough data (greater than ~ 1000 samples)". Isotonic can introduce ties and change AUC, while sigmoid keeps the ranking. [sklearn calibration]
- Prefit models are calibrated via `CalibratedClassifierCV(FrozenEstimator(clf))` on disjoint data. [sklearn calibration]
- **No interval.** The docs describe calibrated point probabilities only.

### 6. Theoretical limits (why every interval here rests on an assumption)

- **Barber (2020):** gives a lower bound on the length of any distribution-free confidence interval for `P(Y=1 | X=x)`. The bound "does not shrink as the sample size grows", and no distribution-free method can adapt to structure. [Barber20]
- **Gupta, Podkopaev & Ramdas (NeurIPS 2020):** distribution-free calibration is possible only if the score's level sets partition the feature space into at most countably many sets. Platt-type parametric methods fail this; binning schemes pass. They give distribution-free confidence intervals for *binned* probabilities (fixed-width and uniform-mass bins), with extensions to covariate shift. [GPR20]
- **Implication (reasoning):** an honest per-opening interval is either (a) an interval on the calibrated probability of a *group* of similar openings (binning CI, Venn-Abers' calibration-set scarcity), or (b) a model-based spread (bootstrap). The UI wording should say "openings like this one" rather than "this opening's true chance".

## Implications for #9 (options, not decisions)

1. **Interval:** Venn-Abers `[p0, p1]` on a prefit LightGBM, calibrated on 2022, with `p = p1/(1-p0+p1)` as the reported **Survival Probability**. Alternative: binned calibration + a Clopper-Pearson-style CI per bin (GPR20), which is simple and distribution-free for the bin but coarse.
2. **"Confidence: low"** could combine: wide `p1 - p0`; the interval contains the **Walk-in Category** base rate ("barely beats the category average"); or a conformal set equal to both labels.
3. **Area scan "clearly above":** e.g. `p0 > category base rate` (lower probability above average). Note the multiple-comparison problem across hundreds of cells, which none of these methods handles.
4. **Validate on 2023:** reliability plot + ECE + empirical "selector" check (share of 2023 outcomes consistent with `p0`/`p1` per bin), since the i.i.d. assumption is broken by the time shift.

## Sources

- **[VPF15]** Vovk, Petej, Fedorova. "Large-scale probabilistic predictors with and without guarantees of validity." NeurIPS 2015. arXiv:1511.00213 — https://arxiv.org/abs/1511.00213 (read from the PDF: §1, §2 Prop. 1–2, §3 Alg. 7, §4, §5.1, §6)
- **[VP14]** Vovk, Petej. "Venn-Abers predictors." UAI 2014. arXiv:1211.0025 — https://arxiv.org/abs/1211.0025
- **[GPR20]** Gupta, Podkopaev, Ramdas. "Distribution-free binary classification: prediction sets, confidence intervals and calibration." NeurIPS 2020. arXiv:2006.10564 — https://arxiv.org/abs/2006.10564
- **[Barber20]** Barber. "Is distribution-free inference possible for binary regression?" arXiv:2004.09477 — https://arxiv.org/abs/2004.09477
- **[MPU20]** Malinin, Prokhorenkova, Ustimenko. "Uncertainty in Gradient Boosting via Ensembles." arXiv:2006.10562 — https://arxiv.org/abs/2006.10562
- **venn-abers src**: https://github.com/ip200/venn-abers, `src/venn_abers.py` at commit `60767e4` (`calc_p0p1`, `calc_probs`, `VennAbersCalibrator.predict_proba`, `predict_interval`)
- **MAPIE src**: https://github.com/scikit-learn-contrib/MAPIE at commit `ce86a0c` (after v1.6.0): `mapie/calibration.py` (`VennAbersCalibrator`: `cv="prefit"`, `inductive`, `n_splits`, `precision`, `predict_proba(..., p0_p1_output)`), `mapie/classification.py` (`SplitConformalClassifier`, `CrossConformalClassifier`); `HISTORY.md` (Venn-Abers added in 1.3.0; `p0_p1_output` exposed in 1.4.0)
- **crepes src**: https://github.com/henrikbostrom/crepes at commit `88a0dfa` (v0.9.1): `src/crepes/base.py` (`WrapClassifier.calibrate`, `predict_set`, `predict_p`), `src/crepes/extras.py`
- **LightGBM Parameters**: https://lightgbm.readthedocs.io/en/latest/Parameters.html
- **LightGBM LGBMClassifier**: https://lightgbm.readthedocs.io/en/latest/pythonapi/lightgbm.LGBMClassifier.html
- **scikit-learn calibration guide**: https://scikit-learn.org/stable/modules/calibration.html
