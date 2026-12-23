import numpy as np
import pandas as pd
import pytest

from indicia.discovery import robust_outliers
from indicia.manuscript import readiness_checks, render_manuscript_support
from indicia.research import build_research_report, run_ols_scenarios


def frame(n=300):
    rng = np.random.default_rng(3)
    pop = np.exp(rng.normal(9, 1.2, n))
    gdppc = np.exp(9 + 0.05 * np.log(pop) + rng.normal(0, 0.3, n))
    gdppc[:3] *= 6                                    # três unidades claramente fora da curva
    return pd.DataFrame({"municipality_code": [f"35{i:05d}" for i in range(n)],
                         "population": pop, "gdp_per_capita_brl": gdppc})


def test_planted_outliers_are_selected_in_every_scenario():
    out = robust_outliers(frame(), id_column="municipality_code", k=3)
    assert set(out["selected_in_all_scenarios"]) == {"3500000", "3500001", "3500002"}
    assert out["audit"]["status"] in {"ok", "warning"}
    assert "não é efeito" in out["interpretation"].lower()


def test_outliers_validate_inputs():
    with pytest.raises(ValueError, match="Column not found"):
        robust_outliers(frame(), id_column="nao_existe")
    dup = pd.concat([frame(), frame().head(1)])
    with pytest.raises(ValueError, match="Duplicate"):
        robust_outliers(dup, id_column="municipality_code")
    with pytest.raises(ValueError, match="30"):
        robust_outliers(frame().head(10), id_column="municipality_code")


def make_report(tmp_path):
    path = tmp_path / "in.csv"
    frame().to_csv(path, index=False)
    return build_research_report(
        analysis=run_ols_scenarios(frame()),
        source_metadata=[{"dataset_id": "t", "institution": "IBGE", "table": "4709", "variable": "93",
                          "reference_year": 2022, "source_url": "https://exemplo", "file_sha256": "a" * 64}],
        transformations=[], input_paths=[path])


def test_manuscript_support_uses_only_report_content(tmp_path):
    report = make_report(tmp_path)
    text = render_manuscript_support(report, data_doi="10.5281/zenodo.1")
    assert "Estudo ecológico transversal" in text and "10.5281/zenodo.1" in text
    assert "elasticidade do PIB total" in text
    assert "[PREENCHER" in render_manuscript_support(report)
    assert all(c["status"] == "ok" for c in readiness_checks(report))


def test_readiness_flags_missing_evidence(tmp_path):
    report = make_report(tmp_path)
    report["exclusions"] = {}
    report["provenance"]["input_fingerprints"] = {}
    status = {c["item"]: c["status"] for c in readiness_checks(report)}
    assert status["SHA-256 dos arquivos de entrada"] == "pendente"
    assert status["Exclusões contadas (entrada, ausentes, não positivos)"] == "pendente"
