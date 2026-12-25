"""Assistente interativo em português, organizado por tema do catálogo."""
from __future__ import annotations

import contextlib
import io
import json
import shlex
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


AJUDA_ERRO = (
    "O que fazer: confira a internet, o estado e o ano, e tente de novo. "
    "Se o arquivo já existe na pasta, ele não é substituído."
)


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
        uf = input_fn("Digite a sigla do estado, por exemplo SP, RJ ou AC (ou 'voltar'/'sair'): ").strip()
        if uf.casefold() == "sair":
            return "sair"
        if uf.casefold() == "voltar":
            return "voltar"
        try:
            state, _ = validate_request(dataset, uf, 2000)
        except Exception as exc:
            output_fn(str(exc))
            continue
        break

    while True:
        raw_year = input_fn("Digite o ano, por exemplo 2022 (ou 'voltar'/'sair'): ").strip()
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
                "Escolha um tema pelo número ou digite um termo para buscar "
                "no catálogo inteiro (ou 'sair'): "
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
                        "Digite o número da opção, ou uma palavra para procurar "
                        "(ou 'voltar'/'sair'): "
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
            "Posso baixar? Digite s para sim ou n para não (ou 'voltar'/'sair'): ",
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
