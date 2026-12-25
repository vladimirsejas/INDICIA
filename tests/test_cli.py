import json
import pandas as pd
from indicia.cli import main

def test_catalog_command_lists_curated_sources(capsys):
    assert main(["catalog", "list", "--json"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert any(item["institution"] == "IBGE" for item in output)

def test_inspect_command_reports_shape_and_missing_values(tmp_path, capsys):
    path = tmp_path / "sample.csv"
    pd.DataFrame({"id": ["a", "b"], "value": [1, None]}).to_csv(path, index=False)
    assert main(["inspect", str(path), "--key", "id"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["linhas"] == 2 and output["colunas"][1]["ausentes"] == 1
    assert output["auditoria_chaves"]["linhas_chaves_duplicadas"] == 0
    assert set(output).isdisjoint({"rows", "columns", "encoding", "duplicate_rows", "key_audit"})

def test_inspect_command_reports_data_validation_without_traceback(tmp_path, capsys):
    path = tmp_path / "sample.csv"; pd.DataFrame({"id": ["a"]}).to_csv(path, index=False)
    assert main(["inspect", str(path), "--key", "unknown"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.strip() == "Colunas-chave não encontradas: ['unknown']"
    assert "Traceback" not in captured.err

def _assert_saved_result(tmp_path, output, dataset_id):
    csv_path = tmp_path / f"{dataset_id}.csv"
    metadata_path = tmp_path / f"{dataset_id}.origem.json"
    assert csv_path.exists() and metadata_path.exists()
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    assert metadata["saved_csv"] == str(csv_path.resolve())
    assert metadata["csv_sha256"] == output["csv_sha256"]
    assert len(metadata["csv_sha256"]) == 64
    assert len(metadata["file_sha256"]) == 64
    assert metadata["registration_date_utc"]
    assert metadata["source_url"] and metadata["parameters"]
    assert output["rows"] == 1

def test_download_ibge_end_to_end_without_network(tmp_path, capsys):
    payload = [{"NC":"Nível Territorial (Código)","D1C":"Município (Código)","D1N":"Município","D2C":"Variável (Código)","V":"Valor"},
               {"NC":"6","D1C":"3550308","D1N":"São Paulo","D2C":"93","V":"100"}]
    calls = []
    def fake_get(url, timeout): calls.append(url); return json.dumps(payload, ensure_ascii=False).encode()
    assert main(["baixar","ibge","--tabela","4709","--variavel","93","--periodo","2022","--coluna","populacao","--pasta",str(tmp_path)],
                http_get=fake_get, input_fn=lambda prompt:"s") == 0
    output=json.loads(capsys.readouterr().out)
    _assert_saved_result(tmp_path,output,"ibge_sidra_4709_93_2022")
    assert len(calls)==1

def test_download_bcb_end_to_end_without_network(tmp_path, capsys):
    payload=[{"data":"01/01/2020","valor":"4,5"}]; calls=[]
    def fake_get(url,timeout): calls.append(url); return json.dumps(payload).encode()
    assert main(["baixar","bcb","--codigo","4390","--inicio","01/01/2020","--fim","31/12/2020","--pasta",str(tmp_path)],
                http_get=fake_get,input_fn=lambda prompt:"sim")==0
    output=json.loads(capsys.readouterr().out)
    _assert_saved_result(tmp_path,output,"bcb_sgs_4390")
    assert len(calls)==1

def test_download_ipea_end_to_end_without_network(tmp_path, capsys):
    metadata={"SERCODIGO":"X123","SERNOME":"Série de teste","UNINOME":"índice"}
    values={"value":[{"VALDATA":"2020-01-01T00:00:00","VALVALOR":12.5}]}; calls=[]
    def fake_get(url,timeout):
        calls.append(url)
        return json.dumps(metadata if "/Metadados(" in url and "/Valores" not in url else values).encode()
    assert main(["baixar","ipea","--serie","X123","--pasta",str(tmp_path)],
                http_get=fake_get,input_fn=lambda prompt:"s")==0
    output=json.loads(capsys.readouterr().out)
    _assert_saved_result(tmp_path,output,"ipeadata_X123")
    assert len(calls)==2

def test_download_requires_confirmation(tmp_path,capsys):
    called=[]
    assert main(["baixar","bcb","--codigo","4390","--inicio","01/01/2020","--fim","31/12/2020","--pasta",str(tmp_path)],
                http_get=lambda u,t:called.append(u),input_fn=lambda prompt:"n")==1
    assert called==[] and "cancelada" in capsys.readouterr().out



def test_catalog_search_ignores_accents_and_case(capsys):
    assert main(["catalogo", "--buscar", "INFLAÇÃO"]) == 0
    output = capsys.readouterr().out
    assert "PRECOS12_IPCA12" in output
    assert "PRECOS12_IPCAG12" in output
    assert "Comando para baixar: indicia baixar ipea --serie PRECOS12_IPCA12 --pasta ./dados" in output
    assert "https://www.ipeadata.gov.br/ExibeSerie.aspx?serid=38513" in output
    assert "Situação: testado ao vivo" in output
    assert "Situação: não testado ao vivo" in output


def test_catalog_search_matches_without_diacritics(capsys):
    assert main(["catalogo", "--buscar", "inflacao"]) == 0
    output = capsys.readouterr().out
    assert "IPCA geral" in output


def test_catalog_records_exact_three_live_tested_queries(capsys):
    assert main(["catalogo", "list", "--json"]) == 0
    records = json.loads(capsys.readouterr().out)
    tested = {record["dataset_id"]: record for record in records if record["live_tested"]}
    assert set(tested) == {
        "ibge_sidra_population_2022",
        "bcb_sgs_4390_2020_2024",
        "ipea_precos12_ipca12",
    }
    assert tested["ibge_sidra_population_2022"]["code"] == "SIDRA tabela 4709 / variável 93 / 2022"
    assert tested["bcb_sgs_4390_2020_2024"]["code"] == "SGS 4390 (2020–2024)"
    assert tested["ipea_precos12_ipca12"]["code"] == "PRECOS12_IPCA12"
    assert all(record["download_command"] and record["official_url"] for record in tested.values())


def test_catalog_search_empty_result_has_guidance(capsys):
    assert main(["catalogo", "--buscar", "termo-que-nao-existe"]) == 1
    assert "Nenhuma fonte encontrada" in capsys.readouterr().out
