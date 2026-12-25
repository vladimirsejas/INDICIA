"""Interface de linha de comando do INDICIA."""
from __future__ import annotations
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import re
import sys
from typing import Callable
from .acquisition import AcquisitionError, DownloadManager, DownloadRequest
from .catalog import default_catalog, group_catalog_by_theme, search_catalog
from .connectors import BcbSgsConnector, IpeadataConnector, SidraConnector
from .connectors.datasus import PySUSSimConnector, PySUSSinascConnector, validate_request
from .data import DataValidationError, audit_frame, read_dataset_with_metadata
from .sources import DataStore


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="indicia", description="Descubra, baixe e inspecione dados públicos.")
    commands = parser.add_subparsers(dest="command", required=True)
    download = commands.add_parser("baixar", help="Consultar uma fonte pública e salvar CSV com proveniência.")
    providers = download.add_subparsers(dest="provider", required=True)
    ibge = providers.add_parser("ibge", help="Baixar uma consulta do IBGE SIDRA.")
    for flag in ("tabela", "variavel", "periodo"): ibge.add_argument(f"--{flag}", required=True)
    ibge.add_argument("--coluna", default="valor"); ibge.add_argument("--nivel", default="n6")
    ibge.add_argument("--territorio", default="all"); ibge.add_argument("--unidade", default="")
    ibge.add_argument("--pasta", required=True, type=Path)
    bcb = providers.add_parser("bcb", help="Baixar uma série do Banco Central/SGS.")
    bcb.add_argument("--codigo", required=True, type=int); bcb.add_argument("--inicio", required=True)
    bcb.add_argument("--fim", required=True); bcb.add_argument("--nome", default="Série SGS")
    bcb.add_argument("--unidade", default=""); bcb.add_argument("--pasta", required=True, type=Path)
    ipea = providers.add_parser("ipea", help="Baixar uma série numérica do Ipeadata.")
    ipea.add_argument("--serie", required=True); ipea.add_argument("--nome")
    ipea.add_argument("--pasta", required=True, type=Path)
    datasus = providers.add_parser("datasus", help="Baixar microdados do DATASUS via PySUS.")
    datasus_commands = datasus.add_subparsers(dest="datasus_dataset", required=True)
    sim = datasus_commands.add_parser("sim", help="Baixar óbitos do SIM por UF e ano.")
    sim.add_argument("--uf", required=True, type=str.upper)
    sim.add_argument("--ano", required=True, type=int)
    sim.add_argument("--pasta", required=True, type=Path)
    sinasc = datasus_commands.add_parser("sinasc", help="Baixar microdados de nascidos vivos do SINASC.")
    sinasc.add_argument("--uf", required=True, type=str.upper)
    sinasc.add_argument("--ano", required=True, type=int)
    sinasc.add_argument("--pasta", required=True, type=Path)
    legacy = commands.add_parser("download", help="Download HTTP(S) explícito de um arquivo.")
    legacy.add_argument("--source-id", required=True); legacy.add_argument("--url", required=True)
    legacy.add_argument("--output", required=True, type=Path); legacy.add_argument("--sha256")
    legacy.add_argument("--max-bytes", type=int, default=2_000_000_000)
    legacy.add_argument("--timeout", type=int, default=60); legacy.add_argument("--overwrite", action="store_true")
    commands.add_parser("assistente", help="Abrir o assistente interativo de busca e download.")
    catalog = commands.add_parser("catalog", aliases=["catalogo"], help="Listar fontes catalogadas.")
    catalog.add_argument("action", choices=["list"], nargs="?", default="list")
    catalog.add_argument("--buscar", metavar="PALAVRA", help="Buscar palavras no nome e na descrição das fontes.")
    catalog.add_argument("--json", action="store_true")
    inspect = commands.add_parser("inspect", aliases=["inspecionar"], help="Inspecionar CSV, Parquet, JSON, XLSX ou ZIP local.")
    inspect.add_argument("path", type=Path); inspect.add_argument("--key", "--chave", dest="key")
    inspect.add_argument("--separador", choices=[",", ";", "\t", "|"])
    inspect.add_argument("--decimal", choices=[",", "."])
    convert = commands.add_parser("converter", help="Converter entre CSV e Parquet sem sobrescrever.")
    convert.add_argument("origem", type=Path); convert.add_argument("--para", required=True, choices=["csv", "parquet"])
    convert.add_argument("--saida", type=Path)
    convert.add_argument("--separador", choices=[",", ";", "\t", "|"])
    convert.add_argument("--decimal", choices=[",", "."])
    return parser


def _save_connector_result(result, folder: Path) -> dict:
    folder = folder.expanduser(); folder.mkdir(parents=True, exist_ok=True)
    safe_id = re.sub(r"[^A-Za-z0-9._-]+", "_", result.dataset_id).strip("._")
    csv_path, metadata_path = folder / f"{safe_id}.csv", folder / f"{safe_id}.origem.json"
    if csv_path.exists() or metadata_path.exists():
        raise FileExistsError(f"Já existe arquivo de saída para {result.dataset_id}: {folder}")
    temporary_csv, temporary_json = folder / f".{safe_id}.csv.part", folder / f".{safe_id}.origem.json.part"
    try:
        result.frame.to_csv(temporary_csv, index=False, encoding="utf-8")
        csv_digest = hashlib.sha256(temporary_csv.read_bytes()).hexdigest()
        metadata = {**result.provenance, "source_id": result.dataset_id, "source_url": result.source_url,
                    "parameters": result.parameters, "institution": result.institution,
                    "saved_csv": str(csv_path.resolve()), "csv_sha256": csv_digest,
                    "csv_size_bytes": temporary_csv.stat().st_size,
                    "registration_date_utc": result.provenance.get("acquisition_date_utc")}
        temporary_json.write_text(json.dumps(metadata, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
        temporary_csv.replace(csv_path); temporary_json.replace(metadata_path)
    finally:
        temporary_csv.unlink(missing_ok=True); temporary_json.unlink(missing_ok=True)
    return {"csv": str(csv_path.resolve()), "provenance": str(metadata_path.resolve()),
            "csv_sha256": csv_digest, "rows": int(len(result.frame))}


def _inspect(path: Path, key: str | None, separator: str | None = None,
             decimal: str | None = None) -> dict:
    frame, file_info = read_dataset_with_metadata(path, separator=separator, decimal=decimal)
    columns = [{"nome": str(name), "tipo": str(dtype), "ausentes": int(frame[name].isna().sum())}
               for name, dtype in frame.dtypes.items()]
    duplicate_rows = int(frame.duplicated(keep=False).sum())
    result = {"caminho": str(path.resolve()), "formato": file_info["format"],
              "codificacao": file_info["encoding"], "linhas": int(len(frame)),
              "colunas": columns, "linhas_duplicadas": duplicate_rows,
              "valores_ausentes": int(frame.isna().sum().sum()),
              "separador": file_info["separator"], "decimal": file_info["decimal"]}
    if key:
        keys = [item.strip() for item in key.split(",") if item.strip()]
        audit = audit_frame(frame, key_columns=keys)
        result["auditoria_chaves"] = {
            "colunas_chave": audit["key_columns"],
            "linhas": audit["rows"],
            "linhas_chaves_duplicadas": audit["duplicate_key_rows"],
            "exemplos_chaves_duplicadas": audit["duplicate_key_examples"],
            "ausentes_por_coluna": audit["missing_by_column"],
        }
    return result


def _convert(source: Path, target_format: str, output: Path | None,
             separator: str | None = None, decimal: str | None = None) -> dict:
    frame, file_info = read_dataset_with_metadata(source, separator=separator, decimal=decimal)
    suffix = ".parquet" if target_format == "parquet" else ".csv"
    destination = output or source.with_suffix(suffix)
    if destination.suffix.lower() != suffix:
        raise ValueError(f"O arquivo de saída deve terminar em {suffix}.")
    metadata_path = destination.with_suffix(destination.suffix + ".origem.json")
    if source.resolve() == destination.resolve():
        raise ValueError("Origem e destino não podem ser o mesmo arquivo.")
    if destination.exists() or metadata_path.exists():
        raise FileExistsError(f"Destino ou registro de origem já existe: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    temp_output = destination.with_name(f".{destination.name}.part")
    temp_metadata = metadata_path.with_name(f".{metadata_path.name}.part")
    output_separator = separator or file_info["separator"] or ","
    output_decimal = decimal or file_info["decimal"] or "."
    try:
        if target_format == "parquet":
            frame.to_parquet(temp_output, index=False)
        else:
            frame.to_csv(temp_output, index=False, encoding="utf-8",
                         sep=output_separator, decimal=output_decimal)
        output_hash = hashlib.sha256(temp_output.read_bytes()).hexdigest()
        metadata = {
            "operacao": "conversao", "origem": str(source.resolve()),
            "formato_origem": file_info["format"], "sha256_origem": source_hash,
            "destino": str(destination.resolve()), "formato_destino": target_format,
            "sha256_destino": output_hash, "linhas": int(len(frame)),
            "colunas": [str(c) for c in frame.columns],
            "separador": output_separator if target_format == "csv" else (file_info["separator"] or separator),
            "decimal": output_decimal if target_format == "csv" else (file_info["decimal"] or decimal),
            "data_registro_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        temp_metadata.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temp_output.replace(destination)
        temp_metadata.replace(metadata_path)
    finally:
        temp_output.unlink(missing_ok=True)
        temp_metadata.unlink(missing_ok=True)
    return {"destino": str(destination.resolve()), "proveniencia": str(metadata_path.resolve()),
            "linhas": int(len(frame)), "sha256": output_hash,
            "separador": output_separator if target_format == "csv" else (file_info["separator"] or separator),
            "decimal": output_decimal if target_format == "csv" else (file_info["decimal"] or decimal)}



PRIVACY_NOTICE = (
    "ATENÇÃO: este arquivo contém microdados. Não tente identificar pessoas, "
    "reidentificar registros ou cruzar informações com essa finalidade."
)


def _confirm(prompt: str, input_fn: Callable[[str], str] | None = None) -> bool:
    ask = input_fn or input
    while True:
        answer = ask(prompt).strip().casefold()
        if answer in {"s", "sim"}:
            return True
        if answer in {"n", "não", "nao"}:
            print("Operação cancelada; nenhum dado foi solicitado.")
            return False
        if answer == "sair":
            print("Operação encerrada.")
            return False
        print("Resposta inválida. Digite s/sim para confirmar, n/não/nao para cancelar ou sair.")


def _main(argv: list[str] | None = None, *, http_get: Callable | None = None,
         input_fn: Callable[[str], str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "assistente":
        from .assistente import assistente
        assistente()
        return 0
    if args.command == "baixar" and args.provider == "datasus":
        dataset = args.datasus_dataset
        state, year = validate_request(dataset, args.uf, args.ano)
        dataset_id = f"datasus_{dataset}_{state}_{year}"
        if (args.pasta / f"{dataset_id}.csv").exists() or (args.pasta / f"{dataset_id}.origem.json").exists():
            raise AcquisitionError(f"Já existe arquivo de saída para {dataset_id}: {args.pasta}")
        print(PRIVACY_NOTICE)
        print(f"Sistema: {dataset.upper()} | UF: {state} | Ano: {year} | Destino: {args.pasta.expanduser()}")
        if not _confirm("Confirma o download? [s/N] ", input_fn):
            return 1
        store = DataStore(args.pasta / ".indicia-cache")
        connector = PySUSSimConnector if dataset == "sim" else PySUSSinascConnector
        result = connector(store).fetch(uf=state, ano=year)
        print(json.dumps(_save_connector_result(result, args.pasta), ensure_ascii=False, indent=2))
        return 0
    if args.command == "baixar":
        if not _confirm(f"Confirma consulta à fonte {args.provider.upper()} e gravação em {args.pasta}? [s/N] ", input_fn):
            return 1
        store = DataStore(args.pasta / ".indicia-cache")
        injection = {"http_get": http_get} if http_get else {}
        if args.provider == "ibge":
            result = SidraConnector(store, **injection).fetch(
                table=args.tabela, variable=args.variavel, period=args.periodo, value_column=args.coluna,
                level=args.nivel, territory=args.territorio, unit=args.unidade)
        elif args.provider == "bcb":
            result = BcbSgsConnector(store, **injection).fetch(
                code=args.codigo, start=args.inicio, end=args.fim, name=args.nome, unit=args.unidade)
        else:
            result = IpeadataConnector(store, **injection).fetch(series_code=args.serie, name=args.nome)
        print(json.dumps(_save_connector_result(result, args.pasta), ensure_ascii=False, indent=2)); return 0
    if args.command == "download":
        receipt = DownloadManager().download(DownloadRequest(
            source_id=args.source_id, url=args.url, destination=args.output, expected_sha256=args.sha256,
            max_bytes=args.max_bytes, timeout=args.timeout, overwrite=args.overwrite))
        print(json.dumps(receipt.to_dict(), ensure_ascii=False, indent=2)); return 0
    if args.command in {"catalog", "catalogo"}:
        records = default_catalog()
        if args.buscar is not None:
            records = search_catalog(records, args.buscar)
            if args.json:
                print(json.dumps([record.__dict__ for record in records], ensure_ascii=False, indent=2))
            elif not records:
                print("Nenhuma fonte encontrada. Tente outra palavra ou consulte os catálogos oficiais.")
            else:
                for record in records:
                    status = "testado ao vivo" if record.live_tested else "não testado ao vivo"
                    print(
                        f"Tema: {record.theme}\n"
                        f"Fonte: {record.institution}\n"
                        f"Código: {record.code or 'não informado'}\n"
                        f"Descrição: {record.description}\n"
                        f"Comando para baixar: {record.download_command or 'consulte o portal oficial'}\n"
                        f"Situação: {status}\n"
                        f"Link oficial: {record.official_url or record.source_url}\n"
                    )
            return 0 if records else 1
        serialized = [record.__dict__ for record in records]
        if args.json:
            print(json.dumps(serialized, ensure_ascii=False, indent=2))
        else:
            for theme, theme_records in group_catalog_by_theme(records).items():
                print()
                print(theme)
                for record in theme_records:
                    print(f"  {record.institution} | {record.dataset_id} | {record.name}")
                    print(f"    {record.source_url}")
        return 0
    if args.command in {"inspect", "inspecionar"}:
        print(json.dumps(_inspect(args.path, args.key, args.separador, args.decimal),
                         ensure_ascii=False, indent=2, default=str)); return 0
    if args.command == "converter":
        print(json.dumps(_convert(args.origem, args.para, args.saida, args.separador, args.decimal),
                         ensure_ascii=False, indent=2)); return 0
    return 2


def main(argv: list[str] | None = None, *, http_get: Callable | None = None,
         input_fn: Callable[[str], str] | None = None) -> int:
    """Run the CLI, reporting expected data-validation failures without tracebacks."""
    try:
        return _main(argv, http_get=http_get, input_fn=input_fn)
    except (DataValidationError, AcquisitionError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
