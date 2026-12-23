import json

import numpy as np
import pytest

from indicia.demo import run_demo
from indicia.sources import OfflineCacheMiss


def fake_http(url, timeout):
    rng = np.random.default_rng(5)
    is_pop = "/t/4709/" in url
    header = {"NC": "Nível Territorial (Código)", "V": "Valor", "D1C": "Município (Código)",
              "D1N": "Município", "D2C": "Variável (Código)", "D3C": "Ano (Código)"}
    rows = []
    for i in range(80):
        pop = float(np.exp(rng.normal(9, 1)))
        gdp = float(np.exp(rng.normal(12, 1)))
        rows.append({"NC": "6", "V": f"{pop:.0f}" if is_pop else f"{gdp:.0f}", "D1C": f"35{i:05d}",
                     "D1N": f"M{i}", "D2C": "93" if is_pop else "37", "D3C": "2022"})
    return json.dumps([header] + rows).encode("utf-8")


def test_demo_runs_then_reruns_offline_from_cache(tmp_path):
    first = run_demo(tmp_path, http_get=fake_http)
    assert first["municipalities_integrated"] == 80
    support = (tmp_path / "reports" / "indicia_manuscript_support.md").read_text(encoding="utf-8")
    assert "Disponibilidade de dados" in support
    again = run_demo(tmp_path, offline=True, http_get=lambda *a: pytest.fail("não deveria baixar"))
    assert again["municipalities_integrated"] == 80
    report = json.loads((tmp_path / "reports" / "indicia_report.json").read_text(encoding="utf-8"))
    assert all(s["served_from_cache"] for s in report["sources"])


def test_demo_offline_without_cache_fails_clearly(tmp_path):
    with pytest.raises(OfflineCacheMiss):
        run_demo(tmp_path, offline=True)
