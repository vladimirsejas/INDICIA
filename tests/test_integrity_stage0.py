"""Regression tests for cache and reproducibility-package integrity."""
from __future__ import annotations

import hashlib
import json
import multiprocessing
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
import zipfile

import pytest

from indicia.data import DataValidationError
from indicia.package import build_reproducibility_package
from indicia.sources import DataStore


def _process_cache_write(arguments):
    root, index = arguments
    source_id = f"process-{index}"
    DataStore(root).get(
        source_id,
        url=f"https://example.org/{index}",
        params={"index": index},
        fetcher=lambda: f"payload-{index}".encode(),
    )
    return source_id


def test_package_keeps_same_basename_inputs_with_distinct_names_and_hashes(tmp_path, monkeypatch):
    import indicia.package as package_module

    monkeypatch.setattr(package_module, "readiness_checks", lambda _report: {})
    monkeypatch.setattr(package_module, "render_manuscript_support", lambda *_args, **_kwargs: "support")
    first_dir, second_dir = tmp_path / "first", tmp_path / "second"
    first_dir.mkdir()
    second_dir.mkdir()
    first = first_dir / "dados.csv"
    second = second_dir / "dados.csv"
    first.write_bytes(b"first input")
    second.write_bytes(b"second input")

    target = build_reproducibility_package(
        {"question": "Q", "interpretation_warning": "Warning"},
        tmp_path / "out",
        include_files=[first, second],
    )
    with zipfile.ZipFile(target) as archive:
        names = set(archive.namelist())
        assert "data/dados.csv" in names
        assert "data/dados__2.csv" in names
        assert archive.read("data/dados.csv") == first.read_bytes()
        assert archive.read("data/dados__2.csv") == second.read_bytes()
        sums = archive.read("SHA256SUMS.txt").decode()
        assert hashlib.sha256(first.read_bytes()).hexdigest() in sums
        assert hashlib.sha256(second.read_bytes()).hexdigest() in sums


def test_run_study_lists_large_input_and_sha256_in_readme(tmp_path, monkeypatch):
    import indicia.study as study_module
    import indicia.package as package_module

    monkeypatch.setattr(study_module, "run_ols_scenarios", lambda _frame: {})
    monkeypatch.setattr(study_module, "robust_outliers", lambda *_args, **_kwargs: {
        "selected_in_all_scenarios": [], "scenario_ids": [], "interpretation": "test",
    })
    monkeypatch.setattr(study_module, "build_research_report", lambda **_kwargs: {
        "question": "Q", "interpretation_warning": "Warning",
    })
    monkeypatch.setattr(study_module, "save_report", lambda _report, folder: (
        Path(folder) / "report.json", Path(folder) / "report.md"
    ))
    monkeypatch.setattr(package_module, "readiness_checks", lambda _report: {})
    monkeypatch.setattr(package_module, "render_manuscript_support", lambda *_args, **_kwargs: "support")

    large = tmp_path / "large-input.bin"
    with large.open("wb") as stream:
        stream.truncate(50_000_000)
    expected_hash = hashlib.sha256(large.read_bytes()).hexdigest()

    result = study_module.run_study(
        __import__("pandas").DataFrame({"population": [1], "gdp_per_capita_brl": [1]}),
        id_column="id",
        source_metadata=[],
        transformations=[],
        input_paths=[large],
        output_dir=tmp_path / "study",
    )
    with zipfile.ZipFile(result["package"]) as archive:
        readme = archive.read("LEIAME.md").decode()
        assert "Arquivos de entrada não incluídos" in readme
        assert str(large) in readme
        assert expected_hash in readme


@pytest.mark.parametrize("source_id", ["../outside", "folder/name", r"folder\\name", "name..suffix"])
def test_datastore_rejects_path_components_in_source_id(tmp_path, source_id):
    store = DataStore(tmp_path / "cache")
    with pytest.raises(DataValidationError, match="path-safe"):
        store.get(source_id, url="https://example.org", params={}, fetcher=lambda: b"x")


def test_datastore_keeps_valid_ibge_source_identifiers_and_parameters(tmp_path):
    result = DataStore(tmp_path / "cache").get(
        "sidra_4709_93",
        url="https://apisidra.ibge.gov.br/values/t/4709/n6/all/v/93/p/2022",
        params={"table": "4709", "territory": "all", "period": "2022"},
        fetcher=lambda: b"[]",
    )
    assert result.path.is_file()


def test_manifest_updates_are_serialized_between_threads_and_processes(tmp_path):
    root = tmp_path / "cache"
    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(
            lambda i: DataStore(root).get(
                f"thread-{i}", url=f"https://example.org/{i}", params={"i": i},
                fetcher=lambda i=i: f"thread-{i}".encode(),
            ),
            range(8),
        ))

    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=4, mp_context=context) as executor:
        list(executor.map(_process_cache_write, [(root, i) for i in range(8)]))

    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest) == 16
    assert {item["source_id"] for item in manifest.values()} == {
        *(f"thread-{i}" for i in range(8)),
        *(f"process-{i}" for i in range(8)),
    }


def test_datastore_rejects_source_id_with_one_backslash(tmp_path):
    store = DataStore(tmp_path / "cache")
    with pytest.raises(DataValidationError, match="path-safe"):
        store.get(r"a\b", url="https://example.org", params={}, fetcher=lambda: b"x")
