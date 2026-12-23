import hashlib
import zipfile

import numpy as np
import pandas as pd

from indicia.study import run_study


def frame(n=200):
    rng = np.random.default_rng(11)
    pop = np.exp(rng.normal(9, 1.1, n))
    return pd.DataFrame({"municipality_code": [f"35{i:05d}" for i in range(n)], "population": pop,
                         "gdp_per_capita_brl": np.exp(9 + rng.normal(0, 0.3, n))})


def run(tmp_path, out):
    data = tmp_path / "joined.csv"
    frame().to_csv(data, index=False)
    meta = [{"dataset_id": "t", "institution": "IBGE", "table": "4709", "variable": "93",
             "reference_year": 2022, "source_url": "https://exemplo", "file_sha256": "a" * 64}]
    return run_study(frame(), id_column="municipality_code", source_metadata=meta, transformations=[],
                     input_paths=[data], output_dir=out, data_doi="10.5281/zenodo.1")


def test_study_package_contents_and_hashes_match(tmp_path):
    result = run(tmp_path, tmp_path / "o1")
    with zipfile.ZipFile(result["package"]) as z:
        names = set(z.namelist())
        assert {"LEIAME.md", "SHA256SUMS.txt", "data/joined.csv", "report/indicia_report.json",
                "report/robust_outliers.json", "report/readiness_checks.json"} <= names
        for line in z.read("SHA256SUMS.txt").decode().splitlines():
            digest, member = line.split("  ", 1)
            assert hashlib.sha256(z.read(member)).hexdigest() == digest
        assert "10.5281/zenodo.1" in z.read("report/indicia_manuscript_support.md").decode()
    assert "robust_outliers_summary" in result["report"]


def test_package_zip_is_deterministic_for_same_report(tmp_path):
    from indicia.package import build_reproducibility_package
    report = run(tmp_path, tmp_path / "o2")["report"]
    a = build_reproducibility_package(report, tmp_path / "a")
    b = build_reproducibility_package(report, tmp_path / "b")
    assert a.read_bytes() == b.read_bytes()


def test_study_with_scan_adds_summary_and_file(tmp_path):
    data = tmp_path / "j.csv"
    f = frame()
    f["extra"] = f["population"] * 2 + np.random.default_rng(0).normal(0, 1, len(f))
    f.to_csv(data, index=False)
    out = run_study(f, id_column="municipality_code", source_metadata=[], transformations=[],
                    input_paths=[data], output_dir=tmp_path / "o3", scan=True)
    assert out["report"]["association_scan_summary"]["n_tests"] == 3
    with zipfile.ZipFile(out["package"]) as z:
        assert "report/association_scan.json" in z.namelist()
