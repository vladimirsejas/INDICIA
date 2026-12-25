"""Varredura de associações com freio contra achismo.

Testa todos os pares de colunas numéricas, conta quantos testes foram feitos, corrige por
múltiplos testes (Benjamini-Hochberg) e só chama de robusto o que sobrevive a quatro checagens:
correção FDR, aparar os extremos, metades aleatórias e intervalo de bootstrap. É um mapa de
hipóteses, não de resultados: associação não é causa.
"""
from __future__ import annotations

from itertools import combinations
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats


def benjamini_hochberg(p_values: list[float]) -> list[float]:
    m = len(p_values)
    if m == 0:
        return []
    order = np.argsort(p_values)
    ranked = np.asarray(p_values, dtype=float)[order] * m / (np.arange(m) + 1)
    adjusted = np.minimum.accumulate(ranked[::-1])[::-1]
    result = np.empty(m)
    result[order] = np.minimum(adjusted, 1.0)
    return result.tolist()


def _rho(x: np.ndarray, y: np.ndarray) -> float:
    value = stats.spearmanr(x, y).statistic
    return float(value) if np.isfinite(value) else 0.0


def association_scan(frame: pd.DataFrame, *, columns: list[str] | None = None, id_column: str | None = None,
                     min_n: int = 30, fdr: float = 0.05, n_boot: int = 200, trim: float = 0.01,
                     seed: int = 0) -> dict[str, Any]:
    if not 0 < fdr < 1 or not 0 <= trim < 0.2 or min_n < 10 or n_boot < 50:
        raise ValueError("Invalid scan parameters.")
    cols = columns or [c for c in frame.columns if c != id_column and pd.api.types.is_numeric_dtype(frame[c])
                       and not pd.api.types.is_bool_dtype(frame[c])]
    missing = [c for c in cols if c not in frame]
    if missing:
        raise ValueError(f"Columns not found: {missing}")
    if len(cols) < 2:
        raise ValueError("At least two numeric columns are required.")
    data = frame[cols].replace([np.inf, -np.inf], np.nan)
    rng = np.random.default_rng(seed)
    rows, skipped = [], []
    for a, b in combinations(cols, 2):
        pair = data[[a, b]].dropna()
        if len(pair) < min_n or pair[a].nunique() < 3 or pair[b].nunique() < 3:
            skipped.append({"pair": [a, b], "n": int(len(pair))})
            continue
        x, y = pair[a].to_numpy(), pair[b].to_numpy()
        test = stats.spearmanr(x, y)
        rows.append({"x": a, "y": b, "n": int(len(pair)), "rho": float(test.statistic),
                     "p_value": float(test.pvalue), "_x": x, "_y": y})
    q_values = benjamini_hochberg([r["p_value"] for r in rows])
    results = []
    for row, q in zip(rows, q_values):
        x, y, rho = row.pop("_x"), row.pop("_y"), row["rho"]
        row["q_value_fdr"] = q
        if q < fdr:
            lo_x, hi_x = np.quantile(x, [trim, 1 - trim])
            lo_y, hi_y = np.quantile(y, [trim, 1 - trim])
            keep = (x >= lo_x) & (x <= hi_x) & (y >= lo_y) & (y <= hi_y)
            rho_trim = _rho(x[keep], y[keep]) if keep.sum() >= 10 else 0.0
            idx = rng.permutation(len(x))
            halves = [idx[: len(x) // 2], idx[len(x) // 2:]]
            rho_halves = [_rho(x[h], y[h]) for h in halves]
            boots = np.array([_rho(x[i], y[i]) for i in (rng.integers(0, len(x), len(x)) for _ in range(n_boot))])
            ci = [float(np.quantile(boots, 0.025)), float(np.quantile(boots, 0.975))]
            same_sign = lambda v: np.sign(v) == np.sign(rho)  # noqa: E731
            checks = {"survives_trimming": bool(same_sign(rho_trim) and abs(rho_trim) >= 0.5 * abs(rho)),
                      "same_sign_in_both_halves": bool(all(same_sign(v) for v in rho_halves)),
                      "bootstrap_ci_excludes_zero": bool(ci[0] > 0 or ci[1] < 0)}
            row.update(rho_trimmed=rho_trim, rho_halves=rho_halves, rho_bootstrap_ci_95=ci, checks=checks,
                       robust=all(checks.values()))
        else:
            row.update(checks=None, robust=False)
        results.append(row)
    results.sort(key=lambda r: (not r["robust"], -abs(r["rho"])))
    return {
        "n_columns": len(cols), "n_tests": len(results), "n_skipped_pairs": len(skipped),
        "fdr_level": fdr, "n_fdr_significant": sum(r["q_value_fdr"] < fdr for r in results),
        "n_robust": sum(r["robust"] for r in results), "results": results, "skipped": skipped,
        "warnings": [
            "Mapa de hipóteses: associação não é causa e correlação ecológica não vale para indivíduos.",
            "Variáveis que compartilham denominador (por exemplo, per capita) podem se associar por efeito mecânico.",
            f"Foram feitos {len(results)} testes; o FDR controla a proporção esperada de falsos achados, não a elimina.",
        ],
    }
