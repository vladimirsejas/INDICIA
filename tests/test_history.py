"""Identidade e histórico (Fase 3)."""
import json

import pandas as pd

from indicia.cli import main
from indicia.history import describe, load_history, record
from indicia.perfil import salvar_perfil


def test_conversao_e_perfil_guardam_a_cadeia_sem_valores_nem_pastas(tmp_path, capsys):
    origem = tmp_path / "x.csv"
    pd.DataFrame({"codigo": ["007"], "segredo": ["valor-unico"]}).to_csv(origem, index=False)
    salvar_perfil(origem)
    assert main(["converter", str(origem), "--para", "parquet"]) == 0
    destino = tmp_path / "x.parquet"
    operacoes = load_history(destino)
    assert [o["kind"] for o in operacoes] == ["perfil", "conversao"]
    assert operacoes[-1]["inputs"][0]["file"] == "x.csv" and operacoes[-1]["outputs"][0]["sha256"]
    texto = (tmp_path / "x.parquet.historico.json").read_text(encoding="utf-8")
    assert "valor-unico" not in texto and str(tmp_path) not in texto
    assert (tmp_path / "x.parquet.origem.json").exists()
    capsys.readouterr()
    assert main(["historico", str(destino)]) == 0
    assert "Convertido em" in capsys.readouterr().out


def test_aviso_quando_o_arquivo_muda_e_registro_impossivel_nao_quebra(tmp_path):
    arquivo = tmp_path / "a.csv"
    arquivo.write_text("a\n1\n", encoding="utf-8")
    assert describe(arquivo) == ["Este arquivo não tem histórico registrado."]
    record("download", outputs=[arquivo])
    arquivo.write_text("a\n2\n", encoding="utf-8")
    assert "mudou" in describe(arquivo)[-1]
    assert record("download", outputs=[tmp_path / "nao_existe.csv"]) is None
    (tmp_path / "a.csv.historico.json").write_text(json.dumps([1]), encoding="utf-8")
    assert load_history(arquivo) == []
