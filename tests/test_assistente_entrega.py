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
    texto = _rodar(monkeypatch, tmp_path, BAIXAR + ["s"], entregues.extend)
    assert [a.name for a in entregues] == [
        "datasus_sinasc_DF_2010.csv",
        "datasus_sinasc_DF_2010.origem.json",
        "datasus_sinasc_DF_2010.perfil.txt",
        "datasus_sinasc_DF_2010.csv.historico.json",
    ]
    assert "AINDA NÃO está no seu computador" in texto
    assert "Downloads" in texto


def test_nao_respeita_e_ensina_o_passo_3(monkeypatch, tmp_path):
    entregues = []
    texto = _rodar(monkeypatch, tmp_path, BAIXAR + ["n", "sair"], entregues.extend)
    assert entregues == []
    assert "passo 3" in texto


def test_arquivo_ja_baixado_tambem_pode_ser_levado(monkeypatch, tmp_path):
    entregues = []
    _rodar(monkeypatch, tmp_path, BAIXAR + ["s"], entregues.extend, ja_existia=True)
    assert len(entregues) == 2


def test_falha_no_envio_nao_derruba_o_assistente(monkeypatch, tmp_path):
    def falha(_):
        raise OSError("sem navegador")

    texto = _rodar(monkeypatch, tmp_path, BAIXAR + ["s", "sair"], falha)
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
    "resposta,quer",
    [("s", True), ("quero sim", True), ("pode mandar", True), ("manda", True),
     ("não quero", False), ("agora não", False), ("depois", False)],
)
def test_entende_o_jeito_das_pessoas_responderem(resposta, quer):
    entregues = []
    modulo._levar_para_o_computador(
        "x.csv", entregues.extend, lambda _: resposta, lambda _: None
    )
    assert bool(entregues) is quer


@pytest.mark.parametrize("duvida", ["?", "não sei", "como assim?", "onde?", ""])
def test_duvida_e_explicada_antes_de_decidir(duvida):
    fila = iter([duvida, "n"])
    mensagens = []
    modulo._levar_para_o_computador("x.csv", pytest.fail, lambda _: next(fila), mensagens.append)
    assert "pasta Downloads" in mensagens[0]
