import numpy as np
import pandas as pd
import pytest

from indicia.scan import association_scan, benjamini_hochberg


def make(n=400, seed=1):
    rng = np.random.default_rng(seed)
    a = rng.normal(size=n)
    df = pd.DataFrame({"id": [str(i) for i in range(n)], "a": a, "b": a * 0.8 + rng.normal(0, 0.6, n)})
    for i in range(8):
        df[f"ruido{i}"] = rng.normal(size=n)
    # c só se associa a d por causa de um único ponto extremo
    c, d = rng.normal(size=n), rng.normal(size=n)
    c[0], d[0] = 60.0, 60.0
    df["c"], df["d"] = c, d
    return df


def test_planted_association_is_robust_and_tests_are_counted():
    out = association_scan(make(), id_column="id")
    assert out["n_tests"] == 12 * 11 // 2
    top = out["results"][0]
    assert {top["x"], top["y"]} == {"a", "b"} and top["robust"] is True
    noise = [r for r in out["results"] if r["x"].startswith("ruido") and r["y"].startswith("ruido")]
    assert not any(r["robust"] for r in noise)


def test_single_outlier_association_is_not_called_robust():
    out = association_scan(make(), id_column="id")
    cd = next(r for r in out["results"] if {r["x"], r["y"]} == {"c", "d"})
    assert cd["robust"] is False


def test_bh_matches_known_values_and_is_monotone():
    q = benjamini_hochberg([0.01, 0.04, 0.03, 0.005])
    assert q == pytest.approx([0.02, 0.04, 0.04, 0.02])
    assert benjamini_hochberg([]) == []


def test_scan_is_reproducible_and_validates_inputs():
    assert association_scan(make(), id_column="id") == association_scan(make(), id_column="id")
    with pytest.raises(ValueError):
        association_scan(make(), id_column="id", fdr=2)
    with pytest.raises(ValueError, match="At least two"):
        association_scan(make()[["a"]])
    with pytest.raises(ValueError, match="not found"):
        association_scan(make(), columns=["a", "zzz"])
