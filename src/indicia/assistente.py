"""Assistente interativo em português, organizado por tema do catálogo."""
from __future__ import annotations

import contextlib
import io
import json
import shlex
import unicodedata
from pathlib import Path
from typing import Callable

from .catalog import default_catalog, group_catalog_by_theme, search_catalog
from .connectors.datasus import validate_request


PRIVACY_NOTICE = (
    "ATENÇÃO: este arquivo contém microdados. Não tente identificar pessoas, "
    "reidentificar registros ou cruzar informações com essa finalidade."
)


NOMES_SIMPLES = {
    "datasus_sim_uf_ano": "Mortes (óbitos), por estado e ano (SIM)",
    "datasus_sinasc_uf_ano": "Nascimentos, por estado e ano (SINASC)",
    "ibge_sidra_population_2022": "Quantas pessoas moram em cada cidade (Censo 2022)",
    "ibge_sidra_gdp_2022": "Riqueza produzida em cada cidade, o PIB (2022)",
    "ipea_data_portal": "Outras séries do Ipea (só o endereço para consulta)",
    "bcb_sgs_4390_2020_2024": "Juros Selic, mês a mês (2020 a 2024)",
    "ipea_precos12_ipca12": "Preços: índice da inflação oficial (IPCA)",
    "ipea_precos12_ipcag12": "Inflação de cada mês, em % (IPCA)",
}


TABELAS_POR_CIDADE = {"ibge_sidra_population_2022", "ibge_sidra_gdp_2022"}


AJUDA_ERRO = (
    "O que fazer: confira a internet, o estado e o ano, e tente de novo. "
    "Se o arquivo já existe na pasta, ele não é substituído."
)


ESTADOS = {
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia",
    "CE": "Ceará", "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás",
    "MA": "Maranhão", "MT": "Mato Grosso", "MS": "Mato Grosso do Sul",
    "MG": "Minas Gerais", "PA": "Pará", "PB": "Paraíba", "PR": "Paraná",
    "PE": "Pernambuco", "PI": "Piauí", "RJ": "Rio de Janeiro",
    "RN": "Rio Grande do Norte", "RS": "Rio Grande do Sul", "RO": "Rondônia",
    "RR": "Roraima", "SC": "Santa Catarina", "SP": "São Paulo", "SE": "Sergipe",
    "TO": "Tocantins",
}

# coluna de valor -> como mostrar o número de uma cidade
UNIDADES_CIDADE = {"populacao": "moradores", "pib": "mil reais (PIB)"}


def _sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in decomposto if not unicodedata.combining(c)).casefold().strip()


def _sigla_do_estado(resposta: str) -> str:
    """Aceita a sigla ou o nome do estado, com ou sem acento."""
    procurado = _sem_acento(resposta)
    for sigla, nome in ESTADOS.items():
        if _sem_acento(nome) == procurado:
            return sigla
    return resposta


def _consultar_cidades(caminho_csv: str, input_fn, output_fn) -> None:
    """Mostra o valor de uma cidade pelo nome; não exige código."""
    import pandas as pd

    tabela = pd.read_csv(caminho_csv, dtype={"municipality_code": str})
    if "municipality_name" not in tabela.columns:
        return
    coluna = next((c for c in UNIDADES_CIDADE if c in tabela.columns), None)
    if coluna is None:
        return
    nomes = tabela["municipality_name"].astype(str)
    completos = nomes.map(_sem_acento)
    # os nomes vêm como "Campinas - SP" ou "Campinas (SP)"
    cidades = completos.str.replace(r"(\s+-\s+[a-z]{2}|\s*\([a-z]{2}\))$", "", regex=True)
    while True:
        resposta = input_fn(
            "Quer ver uma cidade agora? Escreva o nome dela (exemplo: Campinas) "
            "e aperte Enter. Para pular, só aperte Enter: "
        )
        procurado = _sem_acento(resposta)
        if procurado in {"", "sair", "voltar", "n", "não", "nao"}:
            return
        achadas = tabela[(cidades == procurado) | (completos == procurado)]
        if achadas.empty:
            achadas = tabela[completos.str.contains(procurado, regex=False)]
        if achadas.empty:
            output_fn("Não achei essa cidade. Confira se o nome está escrito certo.")
            continue
        for _, linha in achadas.head(15).iterrows():
            numero = f"{linha[coluna]:,.0f}".replace(",", ".")
            output_fn(f"{linha['municipality_name']}: {numero} {UNIDADES_CIDADE[coluna]}")
        if len(achadas) > 15:
            output_fn("Há mais cidades com esse pedaço de nome. Escreva o nome inteiro.")


def _listar_opcoes(records, output_fn: Callable[[str], None], tema: str) -> None:
    output_fn(f"\nOpções em {tema}:")
    for number, record in enumerate(records, start=1):
        output_fn(f"{number}. {NOMES_SIMPLES.get(record.dataset_id, record.name)}")


def _exibir_resultados(records, output_fn: Callable[[str], None], titulo: str) -> None:
    output_fn(f"\nResultados {titulo}:")
    for number, record in enumerate(records, start=1):
        output_fn(f"{number}. {record.name} — fonte: {record.institution}")


def _confirmar(input_fn, output_fn, prompt: str) -> str:
    while True:
        answer = input_fn(prompt).strip().casefold()
        if answer in {"s", "sim"}:
            return "sim"
        if answer in {"n", "não", "nao"}:
            output_fn("Download cancelado.")
            return "nao"
        if answer == "voltar":
            return "voltar"
        if answer == "sair":
            output_fn("Assistente encerrado.")
            return "sair"
        output_fn("Resposta inválida. Digite s/sim, n/não/nao, voltar ou sair.")


def _pedir_parametros_datasus(dataset: str, input_fn, output_fn, destino: Path):
    while True:
        uf = input_fn(
            "De qual estado? Escreva as 2 letras ou o nome, por exemplo SP ou São Paulo "
            "(ou 'voltar'/'sair'): "
        ).strip()
        if uf.casefold() == "sair":
            return "sair"
        if uf.casefold() == "voltar":
            return "voltar"
        try:
            state, _ = validate_request(dataset, _sigla_do_estado(uf), 2000)
        except Exception as exc:
            output_fn(str(exc))
            continue
        break

    while True:
        raw_year = input_fn(
            "De qual ano? Escreva com 4 números, por exemplo 2021. Os anos mais "
            "recentes podem ainda não estar publicados (ou 'voltar'/'sair'): "
        ).strip()
        if raw_year.casefold() == "sair":
            return "sair"
        if raw_year.casefold() == "voltar":
            return "voltar"
        try:
            if not raw_year.isdigit():
                raise ValueError("Informe o ano usando somente números.")
            _, year = validate_request(dataset, state, int(raw_year))
        except Exception as exc:
            output_fn(str(exc))
            continue
        return state, year, destino


def assistente(
    *,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
    pasta: str | Path | None = None,
    http_get: Callable | None = None,
) -> None:
    """Pesquisa no catálogo e executa downloads após confirmação explícita."""
    output_fn("Assistente INDICIA — descubra e baixe dados públicos.")
    catalog = default_catalog()
    themes = group_catalog_by_theme(catalog)

    while True:
        output_fn("\nTemas disponíveis:")
        available_themes = list(themes)
        for number, theme in enumerate(available_themes, start=1):
            output_fn(f"{number}. {theme}")

        selected_record = None
        while selected_record is None:
            theme_choice = input_fn(
                "Sobre qual assunto? Escreva 1, 2 ou 3 e aperte Enter. Para procurar, "
                "escreva uma palavra, como inflação (ou 'sair'): "
            ).strip()
            if theme_choice.casefold() == "sair":
                output_fn("Assistente encerrado.")
                return

            if theme_choice.isdigit():
                if not 1 <= int(theme_choice) <= len(available_themes):
                    output_fn("Opção inválida. Informe um dos números dos temas ou um termo de busca.")
                    continue
                theme = available_themes[int(theme_choice) - 1]

                while True:
                    _listar_opcoes(themes[theme], output_fn, theme)
                    query = input_fn(
                        "Qual você quer? Escreva o número que está antes dela e aperte "
                        "Enter (ou 'voltar'/'sair'): "
                    ).strip()
                    if query.casefold() == "sair":
                        output_fn("Assistente encerrado.")
                        return
                    if query.casefold() == "voltar":
                        break
                    if not query:
                        output_fn("Digite o número de uma das opções ou uma palavra.")
                        continue
                    if query.isdigit():
                        if not 1 <= int(query) <= len(themes[theme]):
                            output_fn("Não existe essa opção. Digite um dos números da lista.")
                            continue
                        selected_record = themes[theme][int(query) - 1]
                        break
                    results = search_catalog(themes[theme], query)
                    if not results:
                        output_fn("Nenhum resultado encontrado neste tema. Tente outras palavras.")
                        continue
                    _exibir_resultados(results, output_fn, f"em {theme}")
                    selected_record = _selecionar_resultado(results, input_fn, output_fn)
                    if selected_record is not None:
                        break
                if selected_record == "sair":
                    return
                if selected_record is None:
                    continue
            else:
                if not theme_choice:
                    output_fn("Digite um número de tema ou uma palavra para pesquisar.")
                    continue
                if len(theme_choice) < 2 or theme_choice.casefold() in {"sim", "não", "nao"}:
                    output_fn("Aqui é para escolher o tema. Digite 1, 2 ou 3 (ou 'sair').")
                    continue
                results = search_catalog(catalog, theme_choice)
                if not results:
                    output_fn(
                        f"Nenhum resultado encontrado para '{theme_choice}' no catálogo inteiro. "
                        "Tente outra palavra."
                    )
                    continue
                _exibir_resultados(results, output_fn, "no catálogo inteiro")
                selected_record = _selecionar_resultado(results, input_fn, output_fn)
                if selected_record == "sair":
                    return

        if selected_record is None:
            continue

        record = selected_record
        if not record.download_command:
            output_fn(
                "Esta opção ainda não baixa arquivo. "
                f"Consulte o site oficial: {record.official_url}"
            )
            continue

        if record.dataset_id in TABELAS_POR_CIDADE:
            output_fn(
                "\nVem o Brasil inteiro, com o nome de cada cidade. Você não precisa "
                "de código. Depois de baixar, eu pergunto qual cidade você quer ver."
            )

        arguments = shlex.split(record.download_command)
        if arguments and arguments[0] == "indicia":
            arguments = arguments[1:]

        if record.dataset_id.startswith("datasus_sim_") or record.dataset_id.startswith("datasus_sinasc_"):
            dataset = "sim" if record.dataset_id.startswith("datasus_sim_") else "sinasc"
            destination = Path(pasta).expanduser() if pasta is not None else Path("./dados")
            params = _pedir_parametros_datasus(dataset, input_fn, output_fn, destination)
            if params == "sair":
                output_fn("Assistente encerrado.")
                return
            if params == "voltar":
                output_fn("Voltando à seleção do catálogo.")
                continue
            state, year, destination = params
            arguments = [
                "baixar", "datasus", dataset, "--uf", state, "--ano", str(year),
                "--pasta", str(destination),
            ]
            output_fn(PRIVACY_NOTICE)
            output_fn(
                f"Sistema: {dataset.upper()} | Estado: {state} | Ano: {year} | "
                f"Pasta: {destination.resolve()}"
            )
        elif pasta is not None:
            option = "--pasta" if "--pasta" in arguments else "--output"
            if option in arguments:
                index = arguments.index(option)
                arguments[index + 1] = str(Path(pasta).expanduser())

        confirmation = _confirmar(
            input_fn, output_fn,
            "Posso baixar? Escreva a letra s (sim) ou n (não) e aperte Enter "
            "(ou 'voltar'/'sair'): ",
        )
        if confirmation == "sair":
            return
        if confirmation == "voltar":
            output_fn("Voltando à seleção do catálogo.")
            continue
        if confirmation == "nao":
            continue

        output_fn("Baixando... pode demorar alguns minutos. Não feche esta janela.")
        try:
            from .cli import main

            captured_out, captured_err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(captured_out), contextlib.redirect_stderr(captured_err):
                status = main(arguments, http_get=http_get, input_fn=lambda _prompt: "s")
            if status != 0:
                message = captured_err.getvalue().strip() or captured_out.getvalue().strip()
                output_fn(message or "Não foi possível concluir o download.")
                output_fn(AJUDA_ERRO)
                continue

            captured_text = captured_out.getvalue()
            json_start = captured_text.find("{")
            if json_start < 0:
                raise ValueError(captured_err.getvalue().strip() or "A CLI não retornou o comprovante do download.")
            receipt = json.loads(captured_text[json_start:])
            output_fn(f"Arquivo salvo em: {receipt['csv']}")
            output_fn(f"Linhas: {receipt['rows']}")
            output_fn(f"Comprovante de onde os dados vieram: {receipt['provenance']}")
            output_fn("O arquivo .csv é a sua tabela. Ele está no caminho mostrado acima.")
            _consultar_cidades(receipt["csv"], input_fn, output_fn)
        except Exception as exc:
            output_fn(str(exc) or exc.__class__.__name__)
            output_fn(AJUDA_ERRO)


def _selecionar_resultado(results, input_fn, output_fn):
    while True:
        choice = input_fn("Escolha o número do item (ou 'voltar'/'sair'): ").strip()
        if choice.casefold() == "sair":
            output_fn("Assistente encerrado.")
            return "sair"
        if choice.casefold() == "voltar":
            return None
        if choice.isdigit() and 1 <= int(choice) <= len(results):
            return results[int(choice) - 1]
        output_fn("Opção inválida. Informe um dos números da lista.")
