from __future__ import annotations

import math
from typing import Any, Literal

import numpy as np
from scipy import stats
from scipy.optimize import brentq

TestType = Literal[
    "independent_t",
    "paired_t",
    "one_sample_t",
    "one_way_anova",
    "two_way_anova",
]
CalcMode = Literal["a_priori", "power", "sensitivity"]
TailType = Literal["two", "one"]
ExperimentalUnit = Literal["individual_animal", "cage", "other"]
TwoWayEffect = Literal["main_a", "main_b", "interaction"]


TEST_METADATA: dict[str, dict[str, Any]] = {
    "independent_t": {
        "label": "Independent Samples Student's t-test",
        "effect_metric": "Cohen's d",
        "formula": "t_crit = t_{1-α/k, df}, df = n₁ + n₂ - 2, ncp = d · √(n₁·n₂ / (n₁ + n₂))",
        "assumptions": [
            "Continuous primary outcome measured in two independent experimental groups.",
            "Residuals within each group are approximately normally distributed.",
            "Homogeneity of variance (equal variances) across groups; consider Welch's test or transformation if violated.",
            "Independent experimental units (no pseudoreplication from co-housed animals when cage is the unit).",
        ],
        "limitations": [
            "Does not account for unequal variances or nonparametric distributions directly.",
            "Assumes fixed effect size d estimated without sampling uncertainty.",
            "Two-group comparisons only; do not run repeated pairwise t-tests without multiplicity correction.",
        ],
    },
    "paired_t": {
        "label": "Paired Samples t-test",
        "effect_metric": "Cohen's dz",
        "formula": "t_crit = t_{1-α/k, df}, df = n - 1, ncp = dz · √n",
        "assumptions": [
            "Matched pairs or repeated measurements (e.g., pre- vs post-treatment) on the same experimental unit.",
            "Differences (post − pre) are approximately normally distributed.",
            "Differences are mutually independent across subjects/pairs.",
        ],
        "limitations": [
            "Requires an accurate estimate of the within-pair SD of differences (σ_d) or pre-post correlation r.",
            "Does not control for period or carryover effects in crossover designs.",
        ],
    },
    "one_sample_t": {
        "label": "One-Sample t-test",
        "effect_metric": "Cohen's d",
        "formula": "t_crit = t_{1-α/k, df}, df = n - 1, ncp = d · √n",
        "assumptions": [
            "Continuous outcome compared against a known theoretical or historical reference value μ₀.",
            "Observations are independent and approximately normally distributed.",
        ],
        "limitations": [
            "Sensitive to outliers and non-normality at small sample sizes.",
            "Does not incorporate uncertainty in an external reference value μ₀.",
        ],
    },
    "one_way_anova": {
        "label": "One-Way Fixed-Effects ANOVA",
        "effect_metric": "Cohen's f",
        "formula": "F_crit = F_{1-α, df₁, df₂}, df₁ = k - 1, df₂ = N - k, λ = N · f²",
        "assumptions": [
            "Balanced independent groups (k ≥ 2) with a continuous outcome variable.",
            "Independent experimental units across and within all groups.",
            "Normally distributed residuals and homoscedasticity (equal variance across all k groups).",
        ],
        "limitations": [
            "Powers the omnibus F-test only; post-hoc pairwise comparisons (e.g., Tukey, Dunnett) may require larger n.",
            "Equal group sizes are assumed for balanced allocation; unequal n reduces power.",
        ],
    },
    "two_way_anova": {
        "label": "Two-Way Factorial ANOVA (Fixed Effects)",
        "effect_metric": "Cohen's f",
        "formula": "df₁ = (A-1), (B-1), or (A-1)(B-1); df₂ = N - A·B; λ = N · f² (N = A·B·n)",
        "assumptions": [
            "Balanced A × B factorial design with independent experimental units in each cell.",
            "Normally distributed residuals and homogeneous variance across all A × B cells.",
            "Fixed effects for both Factor A and Factor B.",
        ],
        "limitations": [
            "Sample size is optimized for the single selected effect (Factor A, Factor B, or A×B Interaction).",
            "Interaction effects typically require substantially larger sample sizes than main effects.",
            "Does not model random effects or repeated-measures covariance structures.",
        ],
    },
}


def interpret_effect_size(metric: str, value: float) -> str:
    v = abs(value)
    if metric in ("Cohen's d", "Cohen's dz"):
        if v < 0.2:
            band = "Very small (< 0.2)"
        elif v < 0.5:
            band = "Small (0.2 – 0.49)"
        elif v < 0.8:
            band = "Medium (0.5 – 0.79)"
        elif v < 1.2:
            band = "Large (0.8 – 1.19)"
        else:
            band = "Very large (≥ 1.2)"
    else:  # Cohen's f
        if v < 0.1:
            band = "Very small (< 0.10)"
        elif v < 0.25:
            band = "Small (0.10 – 0.24)"
        elif v < 0.4:
            band = "Medium (0.25 – 0.39)"
        else:
            band = "Large (≥ 0.40)"
    return (
        f"{band} — Conventional benchmark (Cohen, 1988). In preclinical pharmacology, "
        "always justify effect sizes from biologically meaningful thresholds or pilot/published data rather than labels alone."
    )


def _t_power(df: float, ncp: float, alpha: float, tails: TailType) -> float:
    if df <= 0:
        return 0.0
    ncp_abs = abs(ncp)
    if tails == "two":
        t_crit = float(stats.t.ppf(1.0 - alpha / 2.0, df))
        upper = float(stats.nct.sf(t_crit, df, nc=ncp_abs))
        lower = float(stats.nct.cdf(-t_crit, df, nc=ncp_abs))
        return max(0.0, min(1.0, upper + lower))
    t_crit = float(stats.t.ppf(1.0 - alpha, df))
    return max(0.0, min(1.0, float(stats.nct.sf(t_crit, df, nc=ncp_abs))))


def _f_power(df1: float, df2: float, lam: float, alpha: float) -> float:
    if df1 <= 0 or df2 <= 0:
        return 0.0
    f_crit = float(stats.f.ppf(1.0 - alpha, df1, df2))
    return max(0.0, min(1.0, float(stats.ncf.sf(f_crit, df1, df2, nc=max(0.0, lam)))))


def compute_power_for_n(
    test_type: TestType,
    n_per_group: int,
    effect_size: float,
    alpha: float,
    tails: TailType = "two",
    num_groups: int = 2,
    allocation_ratio: float = 1.0,
    factor_a_levels: int = 2,
    factor_b_levels: int = 2,
    two_way_effect: TwoWayEffect = "interaction",
) -> dict[str, Any]:
    if n_per_group < 2:
        raise ValueError("Sample size per group/cell must be at least 2.")

    if test_type == "independent_t":
        n1 = n_per_group
        n2 = max(2, int(round(n1 * allocation_ratio)))
        df = n1 + n2 - 2
        ncp = effect_size * math.sqrt((n1 * n2) / (n1 + n2))
        power = _t_power(df, ncp, alpha, tails)
        return {
            "power": power,
            "df1": 1,
            "df2": df,
            "degrees_of_freedom": f"{df}",
            "ncp": ncp,
            "n_per_group": n1,
            "group_sizes": [n1, n2],
            "total_units": n1 + n2,
            "num_groups": 2,
        }

    if test_type in ("paired_t", "one_sample_t"):
        n = n_per_group
        df = n - 1
        ncp = effect_size * math.sqrt(n)
        power = _t_power(df, ncp, alpha, tails)
        return {
            "power": power,
            "df1": 1,
            "df2": df,
            "degrees_of_freedom": f"{df}",
            "ncp": ncp,
            "n_per_group": n,
            "group_sizes": [n],
            "total_units": n,
            "num_groups": 1,
        }

    if test_type == "one_way_anova":
        k = num_groups
        if k < 2:
            raise ValueError("One-way ANOVA requires at least 2 experimental groups.")
        total_n = k * n_per_group
        df1 = k - 1
        df2 = total_n - k
        lam = total_n * (effect_size ** 2)
        power = _f_power(df1, df2, lam, alpha)
        return {
            "power": power,
            "df1": df1,
            "df2": df2,
            "degrees_of_freedom": f"df₁ = {df1}, df₂ = {df2}",
            "ncp": lam,
            "n_per_group": n_per_group,
            "group_sizes": [n_per_group] * k,
            "total_units": total_n,
            "num_groups": k,
        }

    if test_type == "two_way_anova":
        a = factor_a_levels
        b = factor_b_levels
        if a < 2 or b < 2:
            raise ValueError("Two-way ANOVA requires at least 2 levels for both Factor A and Factor B.")
        cells = a * b
        total_n = cells * n_per_group
        if two_way_effect == "main_a":
            df1 = a - 1
        elif two_way_effect == "main_b":
            df1 = b - 1
        else:
            df1 = (a - 1) * (b - 1)
        df2 = total_n - cells
        lam = total_n * (effect_size ** 2)
        power = _f_power(df1, df2, lam, alpha)
        return {
            "power": power,
            "df1": df1,
            "df2": df2,
            "degrees_of_freedom": f"df₁ = {df1}, df₂ = {df2}",
            "ncp": lam,
            "n_per_group": n_per_group,
            "group_sizes": [n_per_group] * cells,
            "total_units": total_n,
            "num_groups": cells,
        }

    raise ValueError(f"Unsupported statistical test: {test_type}")


def solve_sample_size(
    test_type: TestType,
    effect_size: float,
    alpha: float,
    target_power: float,
    tails: TailType = "two",
    num_groups: int = 2,
    allocation_ratio: float = 1.0,
    factor_a_levels: int = 2,
    factor_b_levels: int = 2,
    two_way_effect: TwoWayEffect = "interaction",
    max_n: int = 10_000,
) -> dict[str, Any]:
    if effect_size <= 0:
        raise ValueError("Effect size must be strictly greater than 0 for a priori sample size calculation.")
    if not (0.0 < alpha < 1.0):
        raise ValueError("Significance level (alpha) must be strictly between 0 and 1.")
    if not (0.05 < target_power < 0.9999):
        raise ValueError("Desired statistical power must be between 0.05 and 0.9999.")

    # Quick exponential search then exact integer verification via binary search
    def pwr(n: int) -> float:
        return compute_power_for_n(
            test_type=test_type,
            n_per_group=n,
            effect_size=effect_size,
            alpha=alpha,
            tails=tails,
            num_groups=num_groups,
            allocation_ratio=allocation_ratio,
            factor_a_levels=factor_a_levels,
            factor_b_levels=factor_b_levels,
            two_way_effect=two_way_effect,
        )["power"]

    low = 2
    if pwr(low) >= target_power:
        best_n = low
    else:
        high = 4
        while high < max_n and pwr(high) < target_power:
            low = high
            high = min(max_n, high * 2)
        if pwr(high) < target_power:
            raise ValueError(
                f"Required sample size exceeds {max_n} per group/cell for effect size {effect_size}. "
                "Verify effect size, alpha, or desired power."
            )
        while low + 1 < high:
            mid = (low + high) // 2
            if pwr(mid) >= target_power:
                high = mid
            else:
                low = mid
        best_n = high

    return compute_power_for_n(
        test_type=test_type,
        n_per_group=best_n,
        effect_size=effect_size,
        alpha=alpha,
        tails=tails,
        num_groups=num_groups,
        allocation_ratio=allocation_ratio,
        factor_a_levels=factor_a_levels,
        factor_b_levels=factor_b_levels,
        two_way_effect=two_way_effect,
    )


def solve_sensitivity_effect_size(
    test_type: TestType,
    n_per_group: int,
    alpha: float,
    target_power: float,
    tails: TailType = "two",
    num_groups: int = 2,
    allocation_ratio: float = 1.0,
    factor_a_levels: int = 2,
    factor_b_levels: int = 2,
    two_way_effect: TwoWayEffect = "interaction",
) -> float:
    def objective(es: float) -> float:
        return (
            compute_power_for_n(
                test_type=test_type,
                n_per_group=n_per_group,
                effect_size=es,
                alpha=alpha,
                tails=tails,
                num_groups=num_groups,
                allocation_ratio=allocation_ratio,
                factor_a_levels=factor_a_levels,
                factor_b_levels=factor_b_levels,
                two_way_effect=two_way_effect,
            )["power"]
            - target_power
        )

    lo = 1e-4
    hi = 2.0
    while objective(hi) < 0 and hi < 100.0:
        hi *= 2.0
    if objective(hi) < 0:
        raise ValueError("Unable to solve minimum detectable effect size within valid bounds.")
    return float(brentq(objective, lo, hi, xtol=1e-6, maxiter=200))


def calculate_sample_size(params: dict[str, Any]) -> dict[str, Any]:
    test_type: TestType = params["test_type"]
    if test_type not in TEST_METADATA:
        raise ValueError(f"Unsupported test_type '{test_type}'.")

    mode: CalcMode = params.get("mode", "a_priori")
    alpha = float(params.get("alpha", 0.05))
    target_power = float(params.get("power", 0.80))
    tails: TailType = params.get("tails", "two")
    if test_type in ("one_way_anova", "two_way_anova"):
        tails = "one"  # F-test is upper-tailed omnibus

    effect_size = params.get("effect_size")
    attrition_rate = float(params.get("attrition_rate", 0.0))
    if not (0.0 <= attrition_rate < 0.8):
        raise ValueError("Expected attrition rate must be between 0 and 0.79 (0% – 79%).")

    num_groups = int(params.get("num_groups", 2))
    allocation_ratio = float(params.get("allocation_ratio", 1.0))
    if allocation_ratio <= 0:
        raise ValueError("Allocation ratio must be greater than 0.")

    factor_a_levels = int(params.get("factor_a_levels", 2))
    factor_b_levels = int(params.get("factor_b_levels", 2))
    two_way_effect: TwoWayEffect = params.get("two_way_effect", "interaction")
    experimental_unit: ExperimentalUnit = params.get("experimental_unit", "individual_animal")
    animals_per_cage = int(params.get("animals_per_cage", 1))
    if experimental_unit == "cage" and animals_per_cage < 1:
        raise ValueError("Animals per cage must be at least 1.")

    if not (0.0 < alpha < 1.0):
        raise ValueError("Significance level (alpha) must be between 0 and 1.")

    if mode == "a_priori":
        if effect_size is None or float(effect_size) <= 0:
            raise ValueError("Effect size (> 0) is required for a priori sample size calculation.")
        es_used = float(effect_size)
        core = solve_sample_size(
            test_type=test_type,
            effect_size=es_used,
            alpha=alpha,
            target_power=target_power,
            tails=tails,
            num_groups=num_groups,
            allocation_ratio=allocation_ratio,
            factor_a_levels=factor_a_levels,
            factor_b_levels=factor_b_levels,
            two_way_effect=two_way_effect,
        )
    elif mode == "power":
        n_in = int(params.get("n_per_group", 0))
        if n_in < 2:
            raise ValueError("Sample size per group/cell (≥ 2) is required to compute achieved power.")
        if effect_size is None or float(effect_size) <= 0:
            raise ValueError("Effect size (> 0) is required to compute achieved power.")
        es_used = float(effect_size)
        core = compute_power_for_n(
            test_type=test_type,
            n_per_group=n_in,
            effect_size=es_used,
            alpha=alpha,
            tails=tails,
            num_groups=num_groups,
            allocation_ratio=allocation_ratio,
            factor_a_levels=factor_a_levels,
            factor_b_levels=factor_b_levels,
            two_way_effect=two_way_effect,
        )
    elif mode == "sensitivity":
        n_in = int(params.get("n_per_group", 0))
        if n_in < 2:
            raise ValueError("Sample size per group/cell (≥ 2) is required for sensitivity analysis.")
        es_used = solve_sensitivity_effect_size(
            test_type=test_type,
            n_per_group=n_in,
            alpha=alpha,
            target_power=target_power,
            tails=tails,
            num_groups=num_groups,
            allocation_ratio=allocation_ratio,
            factor_a_levels=factor_a_levels,
            factor_b_levels=factor_b_levels,
            two_way_effect=two_way_effect,
        )
        core = compute_power_for_n(
            test_type=test_type,
            n_per_group=n_in,
            effect_size=es_used,
            alpha=alpha,
            tails=tails,
            num_groups=num_groups,
            allocation_ratio=allocation_ratio,
            factor_a_levels=factor_a_levels,
            factor_b_levels=factor_b_levels,
            two_way_effect=two_way_effect,
        )
    else:
        raise ValueError(f"Unsupported calculation mode: {mode}")

    # Attrition adjustment (ceil per group/cell)
    adj_group_sizes = [
        int(math.ceil(sz / (1.0 - attrition_rate))) if attrition_rate > 0 else sz
        for sz in core["group_sizes"]
    ]
    adj_per_group = adj_group_sizes[0]
    total_units = sum(core["group_sizes"])
    adj_total_units = sum(adj_group_sizes)

    if experimental_unit == "individual_animal":
        total_animals: int | None = total_units
        adj_total_animals: int | None = adj_total_units
    elif experimental_unit == "cage":
        total_animals = total_units * animals_per_cage
        adj_total_animals = adj_total_units * animals_per_cage
    else:
        total_animals = None
        adj_total_animals = None

    # Build interactive power vs sample size curve around calculated n
    center_n = core["n_per_group"]
    min_curve_n = max(2, center_n - 10)
    max_curve_n = max(center_n + 14, min_curve_n + 20)
    if max_curve_n - min_curve_n > 60:
        curve_ns = sorted(set(np.linspace(2, max_curve_n, 40, dtype=int).tolist() + [center_n]))
    else:
        curve_ns = list(range(min_curve_n, max_curve_n + 1))

    power_curve = []
    for cn in curve_ns:
        pt = compute_power_for_n(
            test_type=test_type,
            n_per_group=cn,
            effect_size=es_used,
            alpha=alpha,
            tails=tails,
            num_groups=num_groups,
            allocation_ratio=allocation_ratio,
            factor_a_levels=factor_a_levels,
            factor_b_levels=factor_b_levels,
            two_way_effect=two_way_effect,
        )
        power_curve.append({
            "n_per_group": cn,
            "total_units": pt["total_units"],
            "power": round(pt["power"], 5),
        })

    # Design comparison table (varying power: 0.70, 0.80, 0.90, 0.95)
    comparisons = []
    for pwr_target in (0.70, 0.80, 0.90, 0.95):
        try:
            comp = solve_sample_size(
                test_type=test_type,
                effect_size=es_used,
                alpha=alpha,
                target_power=pwr_target,
                tails=tails,
                num_groups=num_groups,
                allocation_ratio=allocation_ratio,
                factor_a_levels=factor_a_levels,
                factor_b_levels=factor_b_levels,
                two_way_effect=two_way_effect,
            )
            c_adj_sizes = [
                int(math.ceil(sz / (1.0 - attrition_rate))) if attrition_rate > 0 else sz
                for sz in comp["group_sizes"]
            ]
            comparisons.append({
                "target_power": pwr_target,
                "n_per_group": comp["n_per_group"],
                "total_units": comp["total_units"],
                "attrition_adjusted_per_group": c_adj_sizes[0],
                "attrition_adjusted_total": sum(c_adj_sizes),
                "achieved_power": round(comp["power"], 4),
            })
        except ValueError:
            continue

    meta = TEST_METADATA[test_type]
    effect_metric = meta["effect_metric"]

    result = {
        "mode": mode,
        "test_type": test_type,
        "test_label": meta["label"],
        "effect_metric": effect_metric,
        "effect_size_used": round(es_used, 4),
        "effect_size_interpretation": interpret_effect_size(effect_metric, es_used),
        "alpha": alpha,
        "target_power": target_power,
        "tails": tails,
        "attrition_rate": attrition_rate,
        "experimental_unit": experimental_unit,
        "animals_per_cage": animals_per_cage if experimental_unit == "cage" else None,
        "min_sample_size_per_group": core["n_per_group"],
        "group_sizes": core["group_sizes"],
        "total_experimental_units": total_units,
        "total_animals_required": total_animals,
        "attrition_adjusted_per_group": adj_per_group,
        "attrition_adjusted_group_sizes": adj_group_sizes,
        "attrition_adjusted_total_units": adj_total_units,
        "attrition_adjusted_total_animals": adj_total_animals,
        "achieved_power": round(core["power"], 5),
        "degrees_of_freedom": core["degrees_of_freedom"],
        "df1": core["df1"],
        "df2": core["df2"],
        "noncentrality_parameter": round(core["ncp"], 5),
        "num_groups_or_cells": core["num_groups"],
        "formula": meta["formula"],
        "assumptions": meta["assumptions"],
        "limitations": meta["limitations"],
        "power_curve": power_curve,
        "design_comparisons": comparisons,
    }
    return result


def compute_effect_size_helper(payload: dict[str, Any]) -> dict[str, Any]:
    kind = payload.get("kind", "two_groups")
    if kind == "two_groups":
        m1 = float(payload["mean1"])
        m2 = float(payload["mean2"])
        sd1 = float(payload["sd1"])
        sd2 = float(payload["sd2"])
        if sd1 <= 0 or sd2 <= 0:
            raise ValueError("Standard deviations must be strictly positive.")
        n1 = float(payload.get("n1", 10))
        n2 = float(payload.get("n2", 10))
        if n1 < 2 or n2 < 2:
            raise ValueError("Sample sizes for pooled SD must be ≥ 2.")
        pooled_sd = math.sqrt((((n1 - 1) * sd1**2) + ((n2 - 1) * sd2**2)) / (n1 + n2 - 2))
        d = abs(m1 - m2) / pooled_sd
        return {
            "metric": "Cohen's d",
            "value": round(d, 4),
            "pooled_sd": round(pooled_sd, 4),
            "formula": "d = |μ₁ - μ₂| / SD_pooled",
            "interpretation": interpret_effect_size("Cohen's d", d),
        }

    if kind == "paired":
        mean_diff = float(payload["mean_diff"])
        sd_diff = payload.get("sd_diff")
        if sd_diff is not None and float(sd_diff) > 0:
            sd_d = float(sd_diff)
        else:
            sd1 = float(payload["sd1"])
            sd2 = float(payload["sd2"])
            corr = float(payload.get("correlation", 0.5))
            if sd1 <= 0 or sd2 <= 0:
                raise ValueError("Standard deviations must be strictly positive.")
            if not (-1.0 < corr < 1.0):
                raise ValueError("Correlation r must be strictly between -1 and 1.")
            sd_d = math.sqrt(max(1e-12, sd1**2 + sd2**2 - 2 * corr * sd1 * sd2))
        dz = abs(mean_diff) / sd_d
        return {
            "metric": "Cohen's dz",
            "value": round(dz, 4),
            "sd_diff": round(sd_d, 4),
            "formula": "dz = |Δμ| / σ_d, where σ_d = √(σ₁² + σ₂² - 2rσ₁σ₂)",
            "interpretation": interpret_effect_size("Cohen's dz", dz),
        }

    if kind == "anova":
        means = [float(x) for x in payload.get("group_means", [])]
        sd_within = float(payload["sd_within"])
        if len(means) < 2:
            raise ValueError("Provide at least 2 group means for ANOVA Cohen's f.")
        if sd_within <= 0:
            raise ValueError("Within-group SD must be strictly positive.")
        grand_mean = float(np.mean(means))
        sigma_m = float(np.sqrt(np.mean([(m - grand_mean) ** 2 for m in means])))
        f_val = sigma_m / sd_within
        return {
            "metric": "Cohen's f",
            "value": round(f_val, 4),
            "sigma_between": round(sigma_m, 4),
            "grand_mean": round(grand_mean, 4),
            "formula": "f = √( (1/k) Σ(μᵢ - μ̄)² ) / σ_within",
            "interpretation": interpret_effect_size("Cohen's f", f_val),
        }

    raise ValueError(f"Unsupported effect size calculation kind: {kind}")


def generate_iaec_justification(
    result: dict[str, Any],
    primary_outcome: str,
    effect_size_source: str,
    study_title: str | None = None,
) -> str:
    if not primary_outcome or not primary_outcome.strip():
        raise ValueError("Primary outcome must be provided to generate an IAEC/IACUC justification.")
    if not effect_size_source or not effect_size_source.strip():
        raise ValueError(
            "An effect size source (pilot data, biologically meaningful threshold, or verified literature reference) "
            "must be explicitly provided by the researcher."
        )

    title_clause = f" for the study '{study_title.strip()}'" if study_title and study_title.strip() else ""
    tail_label = (
        "two-tailed" if result["tails"] == "two" else ("upper-tailed omnibus" if "ANOVA" in result["test_label"] else "one-tailed")
    )
    unit_label = {
        "individual_animal": "individual animal",
        "cage": f"cage ({result.get('animals_per_cage', 1)} animals per cage)",
        "other": "experimental unit",
    }.get(result["experimental_unit"], "experimental unit")

    attr_pct = round(result["attrition_rate"] * 100, 1)
    if result["attrition_rate"] > 0:
        attr_sentence = (
            f"To account for an anticipated attrition rate of {attr_pct}% (e.g., unforeseen morbidity, mortality, or technical exclusion), "
            f"the sample size was adjusted to {result['attrition_adjusted_per_group']} per group/cell "
            f"({result['attrition_adjusted_total_units']} total experimental units"
            + (
                f", corresponding to {result['attrition_adjusted_total_animals']} total animals"
                if result.get("attrition_adjusted_total_animals") is not None
                else ""
            )
            + ")."
        )
    else:
        attr_sentence = (
            "No additional attrition adjustment was applied (0% expected loss); if any protocol-defined exclusions or "
            "unforeseen mortality are anticipated, the investigator should explicitly document an attrition margin."
        )

    return (
        f"Sample Size Justification (Draft — Requires Investigator & Ethics Committee Verification)\n\n"
        f"An a priori sample size calculation was performed{title_clause} using PreLab Toolkit's validated numerical engine "
        f"(exact noncentral t/F distributions) for a {result['test_label']} ({tail_label}) assessing the primary outcome: "
        f"{primary_outcome.strip()}. Based on the expected effect size of {result['effect_metric']} = {result['effect_size_used']} "
        f"(source provided by researcher: {effect_size_source.strip()}), with a significance level of α = {result['alpha']} "
        f"and desired statistical power of {round(result['target_power'] * 100, 1)}%, a minimum of "
        f"{result['min_sample_size_per_group']} experimental units per group/cell (experimental unit: {unit_label}; "
        f"total {result['total_experimental_units']} experimental units across {result['num_groups_or_cells']} group(s)/cell(s)"
        + (
            f", or {result['total_animals_required']} animals"
            if result.get("total_animals_required") is not None
            else ""
        )
        + f") is required, yielding an achieved statistical power of {round(result['achieved_power'] * 100, 2)}% "
        f"({result['degrees_of_freedom']}). {attr_sentence}\n\n"
        f"Alignment with the 3Rs (Reduction Principle): Using formal power analysis ensures that the study enrolls "
        f"the minimum number of animals scientifically necessary to reliably detect the prespecified effect of interest, "
        f"avoiding both excessive animal use (overpowered studies) and inconclusive, non-reproducible experiments "
        f"(underpowered studies). Key statistical assumptions include: {' '.join(result['assumptions'][:2])} "
        f"Note: This draft justification does not constitute ethical approval and must be reviewed and verified by the "
        f"Principal Investigator and Institutional Animal Ethics Committee (IAEC/IACUC) prior to study initiation."
    )
