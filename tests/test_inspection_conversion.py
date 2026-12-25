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
    frame = pd.DataFrame({"codigo": ["1", "1", None], "valor": [10, 10, 30]})
    path = tmp_path / f"dados{extension}"
    writer(frame, path)
    assert main(["inspecionar", str(path), "--chave", "codigo"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["linhas"] == 3
    assert report["colunas"][0]["nome"] == "codigo"
    assert report["colunas"][0]["ausentes"] == 1
    assert report["linhas_duplicadas"] == 2
    assert report["auditoria_chaves"]["linhas_chaves_duplicadas"] == 2
    assert report["codificacao"]


def test_inspect_zip_reads_member_without_extracting(tmp_path, capsys):
    path = tmp_path / "dados.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr("subpasta/dados.csv", "codigo,valor\n1,10\n2,20\n")
    assert main(["inspecionar", str(path)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["linhas"] == 2
    assert report["formato"] == "zip"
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
    assert read_dataset(path).iloc[0, 0] == "João"


@pytest.mark.parametrize("encoding", ["utf-8", "latin-1"])
def test_semicolon_decimal_comma_keeps_identifiers_and_detects_metadata(tmp_path, encoding):
    path = tmp_path / "municipios.csv"
    path.write_bytes("codigo;municipio;taxa\n0012;São Paulo;3,5\n0345;Rio Claro;4,25\n".encode(encoding))
    frame = read_dataset(path)
    assert list(frame.columns) == ["codigo", "municipio", "taxa"]
    assert frame["codigo"].tolist() == ["0012", "0345"]
    assert frame["taxa"].tolist() == [3.5, 4.25]
    assert str(frame["taxa"].dtype) == "Float64"


def test_csv_comma_quotes_and_decimal_override(tmp_path):
    path = tmp_path / "quoted.csv"
    path.write_text('codigo,nome,nota\n0012,"São Paulo, SP",3.5\n', encoding="utf-8")
    frame = read_dataset(path)
    assert frame.loc[0, "codigo"] == "0012"
    assert frame.loc[0, "nome"] == "São Paulo, SP"
    assert frame.loc[0, "nota"] == 3.5


def test_tab_delimiter_detection(tmp_path):
    path = tmp_path / "tab.tsv"
    path.write_text("codigo\tmunicipio\ttaxa\n0012\tRio Claro\t3.5\n", encoding="utf-8")
    frame = read_dataset(path)
    assert frame.shape == (1, 3)
    assert frame.loc[0, "codigo"] == "0012"


def test_malformed_csv_row_fails_without_dropping_fields(tmp_path):
    path = tmp_path / "malformed.csv"
    path.write_text("a;b;c\n1;2;3\n4;5\n", encoding="utf-8")
    with pytest.raises(DataValidationError, match="Linha malformada"):
        read_dataset(path)


def test_ambiguous_separator_requires_explicit_choice(tmp_path):
    path = tmp_path / "ambiguous.csv"
    path.write_text("a,b;c\n1,2;3\n", encoding="utf-8")
    with pytest.raises(DataValidationError, match="ambíguo"):
        read_dataset(path)
    assert read_dataset(path, separator=";").shape == (1, 2)


def test_inspect_and_convert_accept_separator_and_decimal_options(tmp_path, capsys):
    path = tmp_path / "dados.csv"
    path.write_text("codigo;taxa\n0012;3,5\n", encoding="utf-8")
    assert main(["inspecionar", str(path), "--separador", ";", "--decimal", ","]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["separador"] == ";" and report["decimal"] == ","
    assert set(report).isdisjoint({"rows", "columns", "encoding", "duplicate_rows"})
    assert main(["converter", str(path), "--para", "parquet", "--separador", ";", "--decimal", ","]) == 0
    converted = json.loads(capsys.readouterr().out)
    metadata = json.loads((tmp_path / "dados.parquet.origem.json").read_text(encoding="utf-8"))
    assert metadata["separador"] == ";" and metadata["decimal"] == ","
    parquet = pd.read_parquet(tmp_path / "dados.parquet")
    assert parquet.loc[0, "codigo"] == "0012" and parquet.loc[0, "taxa"] == 3.5
    assert converted["separador"] == ";"


def test_csv_parquet_csv_round_trip_preserves_values(tmp_path, capsys):
    source = tmp_path / "entrada.csv"
    source.write_text("codigo;municipio;taxa\n0012;São Paulo;3,5\n0345;Rio Claro;4,25\n", encoding="utf-8")
    assert main(["converter", str(source), "--para", "parquet"]) == 0
    capsys.readouterr()
    parquet = tmp_path / "entrada.parquet"
    output_csv = tmp_path / "saida.csv"
    assert main(["converter", str(parquet), "--para", "csv", "--saida", str(output_csv)]) == 0
    capsys.readouterr()
    result = read_dataset(output_csv)
    metadata = json.loads(output_csv.with_suffix(".csv.origem.json").read_text(encoding="utf-8"))
    assert metadata["separador"] == ";" and metadata["decimal"] == ","
    assert result["codigo"].tolist() == ["0012", "0345"]
    assert result["taxa"].tolist() == [3.5, 4.25]


@pytest.mark.parametrize("source_format,target", [("csv", "parquet"), ("parquet", "csv")])
def test_convert_registers_provenance_and_never_overwrites(tmp_path, capsys, source_format, target):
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
    assert metadata["sha256_origem"] and metadata["sha256_destino"]
    assert metadata["linhas"] == 2 and metadata["data_registro_utc"]
    assert report["sha256"] == metadata["sha256_destino"]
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


def test_integer_columns_keep_nullable_int64_and_parse_thousands(tmp_path):
    path = tmp_path / "inteiros.csv"
    path.write_text(
        "codigo;populacao;obitos;taxa\n0012;201.418;1.000;3,5\n0345;;2.000;4,25\n",
        encoding="utf-8",
    )
    frame = read_dataset(path, separator=";")
    assert frame["codigo"].tolist() == ["0012", "0345"]
    assert str(frame["populacao"].dtype) == "Int64"
    assert frame["populacao"].iloc[0] == 201418
    assert pd.isna(frame["populacao"].iloc[1])
    assert str(frame["obitos"].dtype) == "Int64"
    assert frame["obitos"].tolist() == [1000, 2000]
    assert str(frame["taxa"].dtype) == "Float64"
    assert frame["taxa"].tolist() == [3.5, 4.25]
