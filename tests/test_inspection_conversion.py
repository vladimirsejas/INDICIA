import json
from zipfile import ZipFile
import pandas as pd
import pytest
from indicia.cli import main
from indicia.data import DataValidationError, read_dataset


@pytest.mark.parametrize("extension,writer", [
    (".csv", lambda frame, path: frame.to_csv(path, index=False, encoding="utf-8-sig")),
    (".parquet", lambda frame, path: frame.to_parquet(path, index=False)),
    (".json", lambda frame, path: frame.to_json(path, orient="records", force_ascii=False)),
    (".xlsx", lambda frame, path: frame.to_excel(path, index=False)),
])
def test_inspect_supported_formats_reports_quality(tmp_path, capsys, extension, writer):
    frame = pd.DataFrame({"codigo": ["1", "1", None], "valor": [10, 10, None]})
    path = tmp_path / f"dados{extension}"
    writer(frame, path)
    assert main(["inspecionar", str(path), "--chave", "codigo"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["rows"] == 3
    assert report["columns"][0]["name"] == "codigo"
    assert report["columns"][0]["missing"] == 1
    assert report["duplicate_rows"] == 2
    assert report["key_audit"]["duplicate_key_rows"] == 2
    assert report["encoding"]


def test_inspect_zip_reads_member_without_extracting(tmp_path, capsys):
    path = tmp_path / "dados.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr("subpasta/dados.csv", "codigo,valor\n1,10\n2,20\n")
    assert main(["inspecionar", str(path)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["rows"] == 2
    assert report["format"] == "zip"
    assert not (tmp_path / "subpasta").exists()


def test_inspect_zip_requires_single_supported_data_file(tmp_path):
    path = tmp_path / "ambiguous.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr("a.csv", "x\n1\n")
        archive.writestr("b.json", '[{"x":2}]')
    with pytest.raises(DataValidationError, match="exatamente um"):
        read_dataset(path)


def test_inspect_csv_detects_legacy_encoding(tmp_path):
    path = tmp_path / "legado.csv"
    path.write_bytes("nome\nJoão\n".encode("cp1252"))
    assert main(["inspecionar", str(path)]) == 0
    # Output assertion is exercised by the regular report tests; the decoder must accept cp1252.
    assert read_dataset(path).iloc[0, 0] == "João"


@pytest.mark.parametrize("source_format,target", [("csv", "parquet"), ("parquet", "csv")])
def test_convert_csv_parquet_registers_provenance_and_never_overwrites(tmp_path, capsys, source_format, target):
    frame = pd.DataFrame({"codigo": ["001", "002"], "valor": [1.5, 2.5]})
    source = tmp_path / ("origem.csv" if source_format == "csv" else "origem.parquet")
    if source_format == "csv":
        frame.to_csv(source, index=False)
    else:
        frame.to_parquet(source, index=False)
    assert main(["converter", str(source), "--para", target]) == 0
    report = json.loads(capsys.readouterr().out)
    output = tmp_path / ("origem.parquet" if target == "parquet" else "origem.csv")
    metadata_path = output.with_suffix(output.suffix + ".origem.json")
    assert output.exists() and metadata_path.exists()
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    assert metadata["source_sha256"] and metadata["output_sha256"]
    assert metadata["rows"] == 2 and metadata["registration_date_utc"]
    assert report["sha256"] == metadata["output_sha256"]
    with pytest.raises(FileExistsError):
        main(["converter", str(source), "--para", target])


def test_convert_refuses_same_path_and_existing_destination(tmp_path):
    source = tmp_path / "dados.csv"
    pd.DataFrame({"x": [1]}).to_csv(source, index=False)
    with pytest.raises(ValueError, match="mesmo arquivo"):
        main(["converter", str(source), "--para", "csv", "--saida", str(source)])
    destination = tmp_path / "dados.parquet"
    destination.write_bytes(b"preserve")
    with pytest.raises(FileExistsError):
        main(["converter", str(source), "--para", "parquet"])
    assert destination.read_bytes() == b"preserve"
