import hashlib
import json

from indicia.sim_explain import explain_sim_csv, load_sim_dictionary


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_sim_explanation_shows_all_defined_columns_and_one_unknown_summary(tmp_path):
    csv_path = tmp_path / "sim.csv"
    csv_path.write_text(
        "ORIGEM,TIPOBITO,DTOBITO,DTNASC,SEXO,RACACOR,CODMUNRES,CAUSABAS\n"
        "1,2,01012022,02021980,1,4,355030, I219\n",
        encoding="utf-8",
    )
    result = explain_sim_csv(csv_path)
    screen = "\n".join(result["screen"])
    assert "Sexo (SEXO)" in screen
    assert "Município de residência (CODMUNRES)" in screen
    assert "Causa básica (CAUSABAS)" in screen
    assert screen.endswith("Outras 2 colunas ainda não têm explicação.")
    assert result["explained_columns"] == ["DTOBITO", "DTNASC", "SEXO", "RACACOR", "CODMUNRES", "CAUSABAS"]
    assert result["unknown_columns"] == ["ORIGEM", "TIPOBITO"]


def test_report_is_plain_txt_for_a_nontechnical_reader_and_origin_is_in_sentences(tmp_path):
    csv_path = tmp_path / "datasus_sim_AC_2022.csv"
    csv_path.write_text(
        "DTOBITO,SEXO,RACACOR,ESC,OUTRA\n"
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

    assert result["report"].endswith(".entenda.txt")
    assert result["rows"] == 3 and result["columns"] == 5
    assert result["csv_sha256"] == original_hash
    assert _hash(csv_path) == original_hash
    assert "Sexo (SEXO)." in report
    assert "Códigos não reconhecidos: X (1 ocorrência(s))." in report
    assert "Códigos não reconhecidos: 8 (1 ocorrência(s))." in report
    assert "Valores vazios: 1." in report
    assert "Colunas sem explicação: 2. Nomes: ESC, OUTRA." in report, report
    assert "Valores vazios: ESC: 1 vazio(s); OUTRA: 0 vazio(s)." in report
    assert "Instituição: Ministério da Saúde — DATASUS (SIM)." in report
    assert "Endereço usado pelo INDICIA: https://example.invalid/pysus." in report
    assert "Parâmetros da consulta: uf: AC; ano: 2022." in report
    assert "#" not in report and "*" not in report and "`" not in report
    assert "{" not in report and "}" not in report
    assert "pysus_version" not in report


def test_missing_sidecar_and_unknown_column_are_explained_without_inventing(tmp_path):
    csv_path = tmp_path / "sim.csv"
    csv_path.write_text("DTOBITO,CAUSABAS,DESCONHECIDA\n01012022,I219,x\n", encoding="utf-8")
    result = explain_sim_csv(csv_path)
    report = open(result["report"], encoding="utf-8").read()
    assert "Resumo da planilha: 1 linha e 3 colunas." in report
    assert "DESCONHECIDA: 0 vazio(s)" in report
    assert "Não encontrei o arquivo de origem .origem.json" in report
    assert "CODMUNRES" not in report


def test_age_and_place_fields_are_defined():
    fields = load_sim_dictionary()["fields"]
    assert fields["IDADE"]["status"] == "verified"
    assert fields["CODMUNOCOR"]["status"] == "verified"
    assert fields["LOCOCOR"]["status"] == "verified"


def test_report_does_not_overwrite_an_existing_report(tmp_path):
    csv_path = tmp_path / "sim.csv"
    csv_path.write_text("SEXO\n1\n", encoding="utf-8")
    first = explain_sim_csv(csv_path)
    second = explain_sim_csv(csv_path)
    assert first["report"] != second["report"]


def test_dictionary_contains_verified_and_unavailable_sim_fields():
    fields = load_sim_dictionary()["fields"]
    assert fields["DTOBITO"]["format"] == "ddmmaaaa"
    assert fields["SEXO"]["accepted_codes"]["9"] == "Ignorado"
    assert fields["RACACOR"]["accepted_codes"]["5"] == "Indígena"
    assert fields["IDADE"]["status"] == "verified"
    assert fields["CODMUNOCOR"]["status"] == "verified"
    assert fields["LOCOCOR"]["status"] == "verified"


def test_explanation_reports_known_unknown_columns_codes_and_empty_values(tmp_path):
    csv_path = tmp_path / "datasus_sim_AC_2022.csv"
    csv_path.write_text(
        "DTOBITO,SEXO,RACACOR,ESC,OUTRA\n"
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
    assert result["csv_sha256"] == original_hash
    assert _hash(csv_path) == original_hash
    assert result["report"].endswith(".entenda.txt")
    assert "Não encontrei uma definição oficial cadastrada" not in report
    assert "Colunas sem explicação: 2. Nomes: ESC, OUTRA." in report
    assert "Códigos não reconhecidos: X (1 ocorrência(s))." in report
    assert "Códigos não reconhecidos: 8 (1 ocorrência(s))." in report
    assert "Valores vazios: 1." in report
    assert "example.invalid" in report


def test_missing_sidecar_is_reported_without_inventing_origin(tmp_path):
    csv_path = tmp_path / "sim.csv"
    csv_path.write_text("DTOBITO,CAUSABAS\n01012022,I219\n", encoding="utf-8")
    result = explain_sim_csv(csv_path)
    report = open(result["report"], encoding="utf-8").read()
    assert "Resumo da planilha: 1 linha e 2 colunas." in report, report
    assert "Não encontrei o arquivo de origem .origem.json" in report
    assert "CODMUNRES" not in report


def test_place_of_death_keeps_hospital_apart_from_other_health_units():
    import json
    from pathlib import Path

    import indicia

    path = Path(indicia.__file__).parent / "data" / "sim_dictionary.json"
    codes = json.loads(path.read_text(encoding="utf-8"))["fields"]["LOCOCOR"]["accepted_codes"]
    assert codes["1"] == "Hospital"
    assert codes["2"] == "Outro estabelecimento de saúde"
    assert set(codes) == {"1", "2", "3", "4", "5", "6", "9"}


def test_age_definition_warns_that_the_code_is_not_years():
    import json
    from pathlib import Path

    import indicia

    path = Path(indicia.__file__).parent / "data" / "sim_dictionary.json"
    age = json.loads(path.read_text(encoding="utf-8"))["fields"]["IDADE"]
    assert "457 = 57 anos" in age["format"]
    assert "Nunca faça média" in age["care"]
    assert "divergem" in age["care"]
    assert age["accepted_codes"] is None
