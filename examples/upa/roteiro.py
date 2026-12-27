"""Pronto atendimento antes, durante e depois da COVID: baixar e juntar só com o INDICIA.

É um exemplo de uso: nada aqui é especial do programa. Cada passo é um comando que também
pode ser digitado no terminal. Não filtra resultado, não preenche vazio e não diz causa.

    python examples/upa/roteiro.py --pasta dados_upa --uf SP
    python examples/upa/roteiro.py --pasta dados_upa            (Brasil inteiro)

Se parar no meio, rode de novo: o que já foi baixado vem do cache.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from indicia.cli import main
from indicia.presets import anos_de

QUALIFICADAS = "8201,8202,8203,8256,8257,8258,8259,8260,8266,8267,8268,8269,8270"
HABILITADAS = "8204,8205,8206,8241,8242,8243,8263,8264"
PROCEDIMENTOS = "030106"  # todos os 030106xxxx do formulário, cada um separado
PIB_ATE = 2023  # último ano publicado na tabela 5938 quando o roteiro foi escrito

ESTABELECIMENTOS = {
    "hospitais": "HOSPITAL GERAL,HOSPITAL ESPECIALIZADO",
    "prontos_socorros": "PRONTO SOCORRO GERAL,PRONTO SOCORRO ESPECIALIZADO",
    "unidades_basicas": "CENTRO DE SAUDE/UNIDADE BASICA,POSTO DE SAUDE",
}


def _comando(*argumentos: str) -> None:
    print("\n> indicia " + " ".join(argumentos), flush=True)
    if main(list(argumentos), input_fn=lambda _pergunta: "s") != 0:
        raise SystemExit("O comando acima falhou; corrija e rode o roteiro de novo.")


def _baixar(pasta: Path, apelido: str, *argumentos: str) -> Path:
    """Cada download fica na própria subpasta; se o arquivo já existe, não baixa de novo."""
    destino = pasta / apelido
    prontos = sorted(destino.glob("*.origem.json"))
    if not prontos:
        _comando("baixar", *argumentos, "--pasta", str(destino))
        prontos = sorted(destino.glob("*.origem.json"))
    return prontos[0].with_name(prontos[0].name.replace(".origem.json", ".csv"))


def rodar(argv: list[str] | None = None) -> Path:
    opcoes = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    opcoes.add_argument("--pasta", type=Path, default=Path("dados_upa"))
    opcoes.add_argument("--uf", default="todas")
    opcoes.add_argument("--anos", default="2017-2024")
    args = opcoes.parse_args(argv)
    anos = anos_de(args.anos)
    periodo = f"{anos[0]}-{anos[-1]}"
    pasta = args.pasta

    habilitacoes = _baixar(pasta, "habilitacoes", "habilitacoes", "--codigos",
                           f"{QUALIFICADAS},{HABILITADAS}")
    tabela = pd.read_csv(habilitacoes, dtype=str)
    qualificadas = set(tabela.cnes[tabela.habilitacao_codigo.isin(QUALIFICADAS.split(","))])
    todas = set(tabela.cnes)
    print(f"\nUPAs: {len(todas)} ({len(qualificadas)} qualificadas, "
          f"{len(todas - qualificadas)} só habilitadas), "
          f"em {tabela.municipality_code.nunique()} municípios. Situação na data da consulta.")

    estado = [] if args.uf == "todas" else ["--uf", args.uf]
    municipios = _baixar(pasta, "municipios", "municipios")
    atendimentos = _baixar(pasta, "atendimentos", "sia", *estado, "--anos", periodo,
                           "--procedimento", PROCEDIMENTOS)
    fontes = [atendimentos, _baixar(pasta, "populacao", "populacao", "--anos", periodo)]
    idade = _baixar(pasta, "populacao_por_idade", "populacao", "--anos", periodo,
                    "--por", "Faixa Etária 1")
    anos_pib = [a for a in anos if a <= PIB_ATE]
    if anos_pib:
        fontes.append(_baixar(pasta, "pib", "ibge", "--tabela", "5938", "--variavel", "37",
                              "--periodo", f"{anos_pib[0]}-{anos_pib[-1]}", "--coluna", "pib"))
    definicao = "estabbr" if not estado else "estab{uf}"
    for nome, tipos in ESTABELECIMENTOS.items():
        fontes.append(_baixar(
            pasta, nome, "tabnet", "--def", f"cnes/cnv/{definicao}.def", *estado,
            "--anos", periodo, "--mes", "12", "--valor", nome,
            "--coluna", "Tipo de Estabelecimento",
            "--filtro", f"Tipo de Estabelecimento={tipos}"))
    fontes.append(idade)

    painel = pasta / "painel.csv"
    if not painel.exists():
        _comando("grade", *map(str, fontes), "--municipios", str(municipios), "--anos", periodo,
                 "--separar", "procedimento,tipo_de_estabelecimento,faixa_etaria_1",
                 "--saida", str(painel))
    if not (pasta / "painel.zip").exists():
        _comando("pacote", str(painel), "--saida", str(pasta))
    print(f"\nTabela final: {painel}")
    print("Leia painel.auditoria.txt: diz o que casou e o que ficou sem par.")
    return painel


if __name__ == "__main__":
    rodar(sys.argv[1:])
