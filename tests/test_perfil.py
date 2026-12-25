"""Perfil de arquivos (Fase 1) e a opção "tenho um arquivo" do assistente."""
import hashlib
import json
from zipfile import ZipFile

import pandas as pd
import pytest

from indicia.assistente import assistente
from indicia.cli import main
from indicia.data import DataValidationError
from indicia.perfil import perfil_do_arquivo, salvar_perfil, telas

LINHAS = [
    {"CODMUNRES": "120040", "ANO": "2021", "DTOBITO": "05012021", "SERIE": "007", "UF": "AC", "OBS": ""},
    {"CODMUNRES": "120010", "ANO": "2021", "DTOBITO": "17032021", "SERIE": "010", "UF": "AC", "OBS": "x"},
    {"CODMUNRES": "120010", "ANO": "2021", "DTOBITO": "17032021", "SERIE": "010", "UF": "AC", "OBS": "x"},
]


def _gravar(tmp_path, formato):
    tabela = pd.DataFrame(LINHAS)
    caminho = tmp_path / f"dados.{formato}"
    if formato in {"csv", "tsv"}:
        tabela.to_csv(caminho, index=False, sep="\t" if formato == "tsv" else ";")
    elif formato == "parquet":
        tabela.to_parquet(caminho, index=False)
    elif formato == "json":
        caminho.write_text(json.dumps(LINHAS), encoding="utf-8")
    elif formato == "xlsx":
        tabela.to_excel(caminho, index=False)
    else:
        with ZipFile(caminho, "w") as pacote:
            pacote.writestr("tabela.csv", tabela.to_csv(index=False))
            pacote.writestr("tabela.origem.json", "{}")
    return caminho


@pytest.mark.parametrize("formato", ["csv", "tsv", "parquet", "json", "xlsx", "zip"])
def test_perfil_de_cada_formato_preserva_zeros_e_o_original(tmp_path, formato):
    caminho = _gravar(tmp_path, formato)
    antes = hashlib.sha256(caminho.read_bytes()).hexdigest()
    perfil = perfil_do_arquivo(caminho)
    colunas = {c["nome"]: c for c in perfil["colunas"]}
    assert perfil["linhas"] == 3 and len(colunas) == 6 and perfil["linhas_iguais"] == 2
    assert colunas["SERIE"]["com_zero_a_esquerda"]
    assert colunas["OBS"]["vazios"] == 1 and colunas["UF"]["constante"]
    assert colunas["CODMUNRES"]["parece"] == ["município"]
    assert colunas["ANO"]["parece"] == ["ano"] and colunas["DTOBITO"]["parece"] == ["data"]
    assert len(telas(perfil)) <= 12
    assert hashlib.sha256(caminho.read_bytes()).hexdigest() == antes


def test_relatorio_nao_mostra_registro_nem_sobrescreve(tmp_path):
    caminho = _gravar(tmp_path, "csv")
    primeiro, segundo = salvar_perfil(caminho), salvar_perfil(caminho)
    assert primeiro["relatorio"] != segundo["relatorio"]
    texto = open(primeiro["relatorio"], encoding="utf-8").read()
    assert "05012021" not in texto and "120040" not in texto
    assert "não é necessariamente erro" in texto


@pytest.mark.parametrize("nome,conteudo", [
    ("a.doc", b"x"), ("a.zip", b"nada"), ("a.json", b"{"), ("a.csv", b""), ("a.csv", b"a,b\n1\n"),
])
def test_arquivo_ruim_tem_mensagem(tmp_path, nome, conteudo):
    (tmp_path / nome).write_bytes(conteudo)
    with pytest.raises(DataValidationError):
        perfil_do_arquivo(tmp_path / nome)


def test_comando_perfil(tmp_path, capsys):
    assert main(["perfil", str(_gravar(tmp_path, "csv"))]) == 0
    assert "3 linhas e 6 colunas" in capsys.readouterr().out


PERSONAS = {
    "erra o caminho": ["arquivo", "C:/nao/existe.csv", "{csv}", "sair"],
    "desiste na hora": ["tenho um arquivo", "voltar", "sair"],
    "pergunta fora de hora": ["arquivo", "como?", "", "{csv}", "sair"],
    "cola com aspas": ["meu arquivo", '"{csv}"', "sair"],
    "manda o formato errado e desiste": ["arquivo", "{doc}", "nao", "sair"],
}


@pytest.mark.parametrize("persona", PERSONAS)
def test_persona_nunca_fica_presa(tmp_path, persona):
    (tmp_path / "x.doc").write_bytes(b"x")
    caminho = _gravar(tmp_path, "csv")
    respostas = iter([r.format(csv=caminho, doc=tmp_path / "x.doc") for r in PERSONAS[persona]])
    mensagens = []
    assistente(input_fn=lambda _p: next(respostas), output_fn=mensagens.append)
    assert mensagens[-1] == "Assistente encerrado."
    assert next(respostas, None) is None


def test_no_colab_o_envio_entrega_o_relatorio(tmp_path):
    caminho = _gravar(tmp_path, "csv")
    respostas, entregues = iter(["arquivo", "", "sair"]), []
    assistente(input_fn=lambda _p: next(respostas), output_fn=lambda _m: None,
               enviar=lambda: str(caminho), entregar=entregues.extend)
    assert [a.name for a in entregues] == ["dados.perfil.txt"]
