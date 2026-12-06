# Venn-Abers gives the Survival Probability and its interval

B2+N is calibrated on all 2022 **Openings** with one inductive Venn-Abers calibrator (IVAP), which gives both the **Survival Probability** `p = p1/(1−p0+p1)` and its interval `[p0, p1]`. It is the only option that gives a probability interval with a stated guarantee: under i.i.d. data, one of `p0`, `p1` is perfectly calibrated. It also replaces Platt and isotonic calibration. The interval says how well 2022 backs the calibration at this score, not how uncertain this opening's outcome is, so the card words it as "openings like this one", and **Low Confidence** is decided by separate rules, not by width alone.

## Considered Options

- **Bootstrap ensemble of LightGBM:** rejected. It gives the wider, more intuitive range, but with no coverage guarantee, it ignores consistent model bias, and it needs B× the models.
- **Cross Venn-Abers (K folds):** rejected. Its validity is shown only in experiments, and it needs K refits.
- **Score buckets + binomial interval:** rejected. Too coarse, and hand-built.
- **One calibrator per Walk-in Category:** rejected. About 200 Openings each would make every interval wide.

## Consequences

- At common scores the interval collapses to about 1 point (sample data: 63–63% where a bootstrap gives 56–68%). Whether that is the right range to show on the card is deferred to v2; v1 shows `[p0, p1]` as decided here.
- The 2022 → 2023 → 2027 time shift breaks i.i.d., so the guarantee is nominal; calibration is checked on 2023 (reliability plot + ECE) and reported.
- Comparing two addresses can't rely on interval overlap, so it uses a fixed 5-point gap.
