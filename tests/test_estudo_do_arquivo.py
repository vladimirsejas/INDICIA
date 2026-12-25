"""Investigar e reproduzir a partir do arquivo preparado (Fase 8)."""
import json
import zipfile

import pandas as pd
import pytest

from indicia.assistente import assistente
from indicia.cli import main
from indicia.fluxo import build_city_population_gdp_2022


def _tabela(tmp_path, cidades=40):
    codigos = [str(3500000 + i) for i in range(cidades)]
    nomes = [f"Cidade {i} - SP" for i in range(cidades)]
    for nome, coluna, valores, tabela, variavel in (
        ("pop", "populacao", [1000 + 137 * i for i in range(cidades)], "4709", "93"),
        ("pib", "pib", [5000 + 911 * i + (i % 7) * 300 for i in range(cidades)], "5938", "37")):
        pd.DataFrame({"municipality_code": codigos, "municipality_name": nomes,
                      coluna: valores}).to_csv(tmp_path / f"{nome}.csv", index=False)
        (tmp_path / f"{nome}.origem.json").write_text(json.dumps({
            "dataset_id": f"ibge_sidra_{tabela}_{variavel}_2022", "institution": "IBGE",
            "source_url": "https://apisidra.ibge.gov.br/", "table": tabela,
            "variable": variavel}), encoding="utf-8")
    return build_city_population_gdp_2022(tmp_path / "pop.csv", tmp_path / "pib.csv", tmp_path)["csv"]


def test_pacote_leva_origem_e_historico(tmp_path, capsys):
    csv = _tabela(tmp_path)
    assert main(["estudar", csv, "--saida", str(tmp_path / "s")]) == 0
    assert "não mostra que uma coisa causa a outra" in capsys.readouterr().out
    with zipfile.ZipFile(tmp_path / "s" / "package" / "indicia_package.zip") as pacote:
        nomes = set(pacote.namelist())
        relatorio = json.loads(pacote.read("report/indicia_report.json"))
    assert {"data/ibge_sidra_population_gdp_2022.origem.json",
            "data/ibge_sidra_population_gdp_2022.csv.historico.json"} <= nomes
    assert [o["kind"] for o in relatorio["history"]["ibge_sidra_population_gdp_2022.csv"]][-1] == "juncao"


def test_sem_origem_nao_estuda(tmp_path, capsys):
    csv = _tabela(tmp_path)
    (tmp_path / "ibge_sidra_population_gdp_2022.origem.json").unlink()
    assert main(["estudar", csv]) == 1
    assert "origem" in capsys.readouterr().err


PERSONAS = {
    "arquivo errado": ["investigar", "{outro}", "{csv}", "sair"],
    "desiste": ["estudar", "voltar", "sair"],
    "pede ajuda": ["investigar", "ajuda", "{csv}", "sair"],
    "poucas cidades": ["investigar", "{pouco}", "voltar", "sair"],
    "sai na hora": ["fazer um estudo", "sair"],
}


@pytest.mark.parametrize("persona", PERSONAS)
def test_persona_investiga_ou_sai_sem_ficar_presa(tmp_path, persona):
    csv = _tabela(tmp_path)
    (tmp_path / "poucas").mkdir()
    pouco = _tabela(tmp_path / "poucas", cidades=5)
    respostas = iter([r.format(csv=csv, outro=tmp_path / "pop.csv", pouco=pouco)
                      for r in PERSONAS[persona]])
    mensagens = []
    assistente(input_fn=lambda _p: next(respostas), output_fn=mensagens.append)
    assert mensagens[-1] == "Assistente encerrado." and next(respostas, None) is None
