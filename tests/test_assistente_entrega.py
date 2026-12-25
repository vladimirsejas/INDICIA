from pathlib import Path

import pytest

from indicia import assistente as modulo


def _rodar(monkeypatch, tmp_path, respostas, entregar, ja_existia=False):
    csv = tmp_path / "datasus_sinasc_DF_2010.csv"
    csv.write_text("CODMUNRES\n530010\n", encoding="utf-8")
    csv.with_name(f"{csv.stem}.origem.json").write_text("{}", encoding="utf-8")
    recibo = {"csv": str(csv), "rows": 1, "provenance": "origem.json"}
    monkeypatch.setattr(modulo, "_baixar", lambda *_: (recibo, ja_existia, None))
    monkeypatch.setattr(modulo, "_contar_na_cidade", lambda *_: None)
    fila = iter(respostas)
    mensagens = []
    modulo.assistente(
        input_fn=lambda _: next(fila),
        output_fn=mensagens.append,
        pasta=tmp_path,
        entregar=entregar,
    )
    return "\n".join(mensagens)


BAIXAR = ["1", "2", "df", "2010", "s"]


def test_sim_entrega_tabela_e_comprovante_e_encerra(monkeypatch, tmp_path):
    entregues = []
    texto = _rodar(monkeypatch, tmp_path, BAIXAR + ["1"], entregues.extend)
    assert [a.name for a in entregues] == [
        "datasus_sinasc_DF_2010.csv",
        "datasus_sinasc_DF_2010.origem.json",
        "datasus_sinasc_DF_2010.perfil.txt",
        "datasus_sinasc_DF_2010.csv.historico.json",
    ]
    assert "Downloads" in texto
    assert str(tmp_path) not in texto


def test_nuvem_e_respeitada_e_ensina_o_passo_3(monkeypatch, tmp_path):
    entregues = []
    texto = _rodar(monkeypatch, tmp_path, BAIXAR + ["2", "sair"], entregues.extend)
    assert entregues == []
    assert "passo 3" in texto


def test_arquivo_ja_baixado_tambem_pode_ser_levado(monkeypatch, tmp_path):
    entregues = []
    _rodar(monkeypatch, tmp_path, BAIXAR + ["1"], entregues.extend, ja_existia=True)
    assert len(entregues) == 2


def test_falha_no_envio_nao_derruba_o_assistente(monkeypatch, tmp_path):
    def falha(_):
        raise OSError("sem navegador")

    texto = _rodar(monkeypatch, tmp_path, BAIXAR + ["1"], falha)
    assert "Não consegui enviar o arquivo" in texto


def test_linhas_compridas_sao_quebradas_sem_perder_texto():
    texto = ", ".join(f"{s} {n}" for s, n in modulo.ESTADOS.items())
    quebrado = modulo._quebrar_linhas(texto)
    assert max(map(len, quebrado.split("\n"))) <= modulo.LARGURA_DA_TELA
    assert quebrado.split() == texto.split()


def test_entrega_no_colab_monta_o_zip(monkeypatch, tmp_path):
    import sys
    import types
    from zipfile import ZipFile

    enviados = []
    colab = types.ModuleType("google.colab")
    colab.files = types.SimpleNamespace(download=enviados.append)
    monkeypatch.setitem(sys.modules, "google", types.ModuleType("google"))
    monkeypatch.setitem(sys.modules, "google.colab", colab)
    csv = tmp_path / "dados.csv"
    csv.write_text("a\n1\n", encoding="utf-8")

    modulo._entregar_no_colab([csv])

    assert Path(enviados[0]).name == "dados.zip"
    with ZipFile(enviados[0]) as pacote:
        assert pacote.namelist() == ["dados.csv"]


@pytest.mark.parametrize(
    "resposta,destino",
    [("1", "computador"), ("no meu computador", "computador"), ("downloads", "computador"),
     ("2", "nuvem"), ("na nuvem", "nuvem"), ("voltar", "voltar"), ("sair", "sair")],
)
def test_entende_onde_a_pessoa_quer_guardar(resposta, destino):
    assert modulo._perguntar_destino(lambda _: resposta, lambda _: None) == destino


@pytest.mark.parametrize("duvida", ["?", "não sei", "onde?", "", "s", "no computador ou na nuvem"])
def test_duvida_e_explicada_antes_de_decidir(duvida):
    fila = iter([duvida, "2"])
    mensagens = []
    assert modulo._perguntar_destino(lambda _: next(fila), mensagens.append) == "nuvem"
    assert "pasta Downloads" in mensagens[0]
