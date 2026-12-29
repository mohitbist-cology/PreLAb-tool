# Scientific Methodology — PreLab Toolkit v1.0.0

## 1. Sample Size & Power Engine (`backend/app/services/sample_size.py`)

All power and sample size computations use **exact noncentral Student's *t* and Snedecor's *F* distributions** from `scipy.stats` (`nct`, `ncf`) and root finding via Brent's method (`scipy.optimize.brentq`) or exact integer binary search. Results are automatically cross-validated in `tests/test_sample_size.py` against `statsmodels.stats.power`.

### Independent Samples Student's *t*-test
- Allocation ratio $r = n_2 / n_1$
- Degrees of freedom: $\text{df} = n_1 + n_2 - 2$
- Noncentrality parameter: $\text{ncp} = d \sqrt{\frac{n_1 n_2}{n_1 + n_2}}$
- Power (two-tailed): $P(T_{\text{df},\text{ncp}} > t_{1-\alpha/2,\text{df}}) + P(T_{\text{df},\text{ncp}} < -t_{1-\alpha/2,\text{df}})$

### Paired Samples & One-Sample *t*-test
- $\text{df} = n - 1$, $\text{ncp} = d_z \sqrt{n}$ (paired) or $d \sqrt{n}$ (one-sample)

### One-Way Fixed-Effects ANOVA ($k$ groups, balanced $n$/group)
- $\text{df}_1 = k - 1$, $\text{df}_2 = N - k$, $\lambda = N f^2$ where $N = k \cdot n$
- Power: $P(F_{\text{df}_1, \text{df}_2, \lambda} > F_{1-\alpha, \text{df}_1, \text{df}_2})$

### Two-Way Factorial ANOVA ($A \times B$ balanced design, $n$/cell)
- Total units: $N = A \cdot B \cdot n$, denominator $\text{df}_2 = N - A \cdot B$
- Numerator $\text{df}_1$: $A - 1$ (Factor A), $B - 1$ (Factor B), or $(A - 1)(B - 1)$ (Interaction)
- Noncentrality parameter: $\lambda = N f^2$

### Attrition Adjustment & Experimental Units
- Adjusted sample size per group/cell: $n_{\text{adj}} = \lceil n / (1 - a) \rceil$ for attrition rate $0 \le a < 0.80$.
- Explicitly distinguishes `individual_animal`, `cage` (multiplies by `animals_per_cage`), and `other` to prevent pseudoreplication.

---

## 2. Randomization & Blinding (`backend/app/services/randomization.py`)

- Deterministic pseudo-random generator: **NumPy PCG64** initialized with a researcher-supplied integer seed.
- **Weight-stratified randomization**: subjects are ordered by baseline weight and assigned via permuted randomized blocks of similar weights.
- **Sex-stratified randomization**: subjects are stratified by sex first, then ordered by baseline weight within each sex stratum into randomized blocks.
- **Baseline balance diagnostics**: reports group count $n$, mean, SD, min, max, and pairwise **Standardized Mean Difference (SMD)** descriptively. No repeated re-randomization or p-value selection is performed.
- **Encryption**: Master decode key JSON is encrypted using **PBKDF2-HMAC-SHA256** (390,000 iterations, random 16-byte salt) + **Fernet** (AES-128-CBC + HMAC-SHA256).

---

## 3. Dose & Formulation Engine (`backend/app/services/dosing.py`)

- Canonical internal units: mass → `mg`, volume → `mL`, concentration → `mg/mL`, dose → `mg/kg`, weight → `kg`.
- Individual dose: $\text{Dose (mg)} = \text{Weight (kg)} \times \text{Prescribed dose (mg/kg)}$
- Administration volume: $\text{Volume (mL)} = \text{Dose (mg)} \div \text{Concentration (mg/mL)}$
- Minimum required concentration: $C_{\min} = \text{Dose (mg/kg)} \div V_{\max}\text{ (mL/kg)}$
- Dilution solver: $C_1 V_1 = C_2 V_2$ solving for whichever single variable is omitted.
- **Safety Gate**: Default application ceiling is `10.0 mL/kg` per administration (configurable stricter per protocol). It is explicitly disclosed as an application limit rather than a universally safe volume. Any animal exceeding it triggers a red warning and sets worksheet status to `NOT APPROVED FOR ADMINISTRATION`.

---

## 4. Behavioral Timing & Integrity (`backend/app/services/behavior.py`)

- High-precision monotonic clock using browser `performance.now()` to avoid `setInterval` drift.
- Mutually exclusive state groups (`mutex_group`) automatically close the active state timestamp and start the newly triggered state at the exact same millisecond.
- Event amendments never overwrite historical raw logs silently: previous and updated payloads plus the mandatory correction reason are stored in `behavioral_event_revisions` and logged in `audit_logs`.
