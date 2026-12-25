"""Assistente interativo em português, organizado por tema do catálogo."""
from __future__ import annotations

import contextlib
import io
import json
import shlex
from pathlib import Path
from typing import Callable

from .catalog import default_catalog, group_catalog_by_theme, search_catalog


def assistente(
    *,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
    pasta: str | Path | None = None,
    http_get: Callable | None = None,
) -> None:
    """Pesquisa por tema, confirma a escolha e baixa usando os conectores existentes."""
    output_fn("Assistente INDICIA — descubra e baixe dados públicos.")
    themes = group_catalog_by_theme(default_catalog())

    while True:
        output_fn("\nTemas disponíveis:")
        available_themes = list(themes)
        for number, theme in enumerate(available_themes, start=1):
            output_fn(f"{number}. {theme}")

        while True:
            theme_choice = input_fn("Escolha um tema pelo número (ou 'sair'): ").strip()
            if theme_choice.casefold() == "sair":
                output_fn("Assistente encerrado.")
                return
            if theme_choice.isdigit() and 1 <= int(theme_choice) <= len(available_themes):
                theme = available_themes[int(theme_choice) - 1]
                break
            output_fn("Opção inválida. Informe um dos números dos temas.")

        while True:
            query = input_fn(
                f"\nO que você procura em {theme}? (digite 'voltar' ou 'sair'): "
            ).strip()
            if query.casefold() == "sair":
                output_fn("Assistente encerrado.")
                return
            if query.casefold() == "voltar":
                break
            if not query:
                output_fn("Digite um termo para pesquisar.")
                continue

            results = search_catalog(themes[theme], query)
            if not results:
                output_fn("Nenhum resultado encontrado neste tema. Tente outras palavras.")
                continue

            output_fn(f"\nResultados em {theme}:")
            for number, record in enumerate(results, start=1):
                status = "testado ao vivo" if record.live_tested else "não testado ao vivo"
                output_fn(
                    f"{number}. {record.name} — {record.institution} "
                    f"[{record.code or record.dataset_id}] — {status}"
                )

            while True:
                choice = input_fn("Escolha o número do item (ou 'voltar'/'sair'): ").strip()
                if choice.casefold() == "sair":
                    output_fn("Assistente encerrado.")
                    return
                if choice.casefold() == "voltar":
                    break
                if choice.isdigit() and 1 <= int(choice) <= len(results):
                    record = results[int(choice) - 1]
                    break
                output_fn("Opção inválida. Informe um dos números da lista.")
            else:
                continue
            if choice.casefold() == "voltar":
                continue

            if not record.download_command:
                output_fn(
                    "Este registro é apenas informativo e ainda não possui um comando "
                    "de aquisição implementado. Consulte o link oficial no catálogo."
                )
                continue

            confirmation = input_fn("Confirma o download? [s/N] (ou 'sair'): ").strip()
            if confirmation.casefold() == "sair":
                output_fn("Assistente encerrado.")
                return
            if confirmation.casefold() not in {"s", "sim"}:
                output_fn("Download cancelado.")
                continue

            try:
                arguments = shlex.split(record.download_command)
                if arguments and arguments[0] == "indicia":
                    arguments = arguments[1:]
                if pasta is not None:
                    option = "--pasta" if "--pasta" in arguments else "--output"
                    if option in arguments:
                        index = arguments.index(option)
                        arguments[index + 1] = str(Path(pasta).expanduser())

                from .cli import main

                captured_out, captured_err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(captured_out), contextlib.redirect_stderr(captured_err):
                    status = main(arguments, http_get=http_get, input_fn=lambda _prompt: "s")
                if status != 0:
                    message = captured_err.getvalue().strip() or captured_out.getvalue().strip()
                    output_fn(message or "Não foi possível concluir o download.")
                    continue

                receipt = json.loads(captured_out.getvalue())
                output_fn(f"Arquivo salvo em: {receipt['csv']}")
                output_fn(f"Linhas: {receipt['rows']}")
                output_fn(f"Registro de proveniência: {receipt['provenance']}")
            except Exception as exc:
                output_fn(str(exc) or exc.__class__.__name__)
