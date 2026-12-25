import hashlib
import json

from indicia.sim_explain import explain_sim_csv, load_sim_dictionary


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_dictionary_contains_verified_and_unavailable_sim_fields():
    fields = load_sim_dictionary()["fields"]
    assert fields["DTOBITO"]["format"] == "ddmmaaaa"
    assert fields["SEXO"]["accepted_codes"]["9"] == "Ignorado"
    assert fields["RACACOR"]["accepted_codes"]["5"] == "Indígena"
    assert fields["IDADE"]["status"] == "unavailable"
    assert fields["CODMUNOCOR"]["status"] == "unavailable"
    assert fields["LOCOCOR"]["status"] == "unavailable"


def test_explanation_reports_known_unknown_columns_codes_and_empty_values(tmp_path):
    csv_path = tmp_path / "datasus_sim_AC_2022.csv"
    csv_path.write_text(
        "DTOBITO,SEXO,RACACOR,IDADE,OUTRA\n"
        "01012022,M,1,34,x\n"
        "02012022,X,8,,y\n"
        ",9,5,40,z\n",
        encoding="utf-8",
    )
    metadata = {
        "institution": "Ministério da Saúde — DATASUS (SIM)",
        "source_url": "https://example.invalid/pysus",
        "origin_url": "https://ftp.datasus.gov.br/dissemin/publicos/SIM/",
        "parameters": {"uf": "AC", "ano": 2022},
        "pysus_version": "2.12.4",
        "csv_sha256": _hash(csv_path),
    }
    csv_path.with_name(f"{csv_path.stem}.origem.json").write_text(
        json.dumps(metadata, ensure_ascii=False), encoding="utf-8"
    )
    original_hash = _hash(csv_path)
    result = explain_sim_csv(csv_path)
    report = open(result["report"], encoding="utf-8").read()

    assert result["rows"] == 3
    assert result["columns"] == 5
    assert result["csv_sha256"] == original_hash
    assert _hash(csv_path) == original_hash
    assert "Não encontrei uma definição oficial cadastrada" in report
    assert "OUTRA" in report
    assert "Códigos não reconhecidos" in report
    assert "`X` (1)" in report
    assert "`8` (1)" in report
    assert "**Valores vazios:** 1." in report
    assert "pysus_version" in report
    assert "example.invalid" in report


def test_missing_sidecar_is_reported_without_inventing_origin(tmp_path):
    csv_path = tmp_path / "sim.csv"
    csv_path.write_text("DTOBITO,CAUSABAS\n01012022,I219\n", encoding="utf-8")
    result = explain_sim_csv(csv_path)
    report = open(result["report"], encoding="utf-8").read()
    assert "Linhas:** 1" in report
    assert "Colunas:** 2" in report
    assert "Arquivo .origem.json não encontrado" in report
    assert "CODMUNRES" not in report


def test_report_does_not_overwrite_an_existing_report(tmp_path):
    csv_path = tmp_path / "sim.csv"
    csv_path.write_text("SEXO\nM\n", encoding="utf-8")
    first = explain_sim_csv(csv_path)
    second = explain_sim_csv(csv_path)
    assert first["report"] != second["report"]
