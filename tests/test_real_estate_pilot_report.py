import json

from indicia.real_estate import build_pilot_report, run_pilot, write_pilot_report
from tests.test_real_estate_pilot import synth

SRC = [{"dataset_id": "x", "institution": "T", "name": "n", "unit": "u", "file_sha256": "ab" * 32, "acquisition_date_utc": "2026-12-23"}]


def test_report_is_reproducible_and_separates_sections(tmp_path):
    res = run_pilot(*synth())
    a, b = build_pilot_report(res, sources=SRC, today="2026-12-23"), build_pilot_report(res, sources=SRC, today="2026-12-23")
    assert a["provenance"]["content_fingerprint"] == b["provenance"]["content_fingerprint"]
    assert {"observed_results", "interpretation", "limitations", "provenance", "sources", "coverage"} <= set(a)
    assert any("anunciados" in x for x in a["limitations"])
    changed = build_pilot_report(res, sources=SRC, today="2026-11-30")
    assert changed["provenance"]["content_fingerprint"] != a["provenance"]["content_fingerprint"]
    files = write_pilot_report(a, tmp_path)
    assert json.loads(files["json"].read_text(encoding="utf-8"))["question"] == res["question"]
    assert "Limitações" in files["markdown"].read_text(encoding="utf-8")
