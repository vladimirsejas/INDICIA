"""Interface de linha de comando do INDICIA."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
from typing import Callable
from .acquisition import DownloadManager, DownloadRequest
from .catalog import default_catalog
from .connectors import BcbSgsConnector, IpeadataConnector, SidraConnector
from .data import audit_frame, read_dataset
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
    legacy = commands.add_parser("download", help="Download HTTP(S) explícito de um arquivo.")
    legacy.add_argument("--source-id", required=True); legacy.add_argument("--url", required=True)
    legacy.add_argument("--output", required=True, type=Path); legacy.add_argument("--sha256")
    legacy.add_argument("--max-bytes", type=int, default=2_000_000_000)
    legacy.add_argument("--timeout", type=int, default=60); legacy.add_argument("--overwrite", action="store_true")
    catalog = commands.add_parser("catalog", aliases=["catalogo"], help="Listar fontes catalogadas.")
    catalog.add_argument("action", choices=["list"], nargs="?", default="list"); catalog.add_argument("--json", action="store_true")
    inspect = commands.add_parser("inspect", aliases=["inspecionar"], help="Inspecionar CSV ou Parquet local.")
    inspect.add_argument("path", type=Path); inspect.add_argument("--key", "--chave", dest="key")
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

def main(argv: list[str] | None = None, *, http_get: Callable | None = None,
         input_fn: Callable[[str], str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "baixar":
        answer = (input_fn or input)(f"Confirma consulta à fonte {args.provider.upper()} e gravação em {args.pasta}? [s/N] ")
        if answer.strip().lower() not in {"s", "sim"}:
            print("Operação cancelada; nenhum dado foi solicitado."); return 1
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
        records = [record.__dict__ for record in default_catalog()]
        if args.json: print(json.dumps(records, ensure_ascii=False, indent=2))
        else:
            for record in records:
                print(f"{record['institution']} | {record['dataset_id']} | {record['name']}\n  {record['source_url']}")
        return 0
    if args.command in {"inspect", "inspecionar"}:
        frame = read_dataset(args.path)
        columns = [{"name": str(name), "dtype": str(dtype), "missing": int(frame[name].isna().sum())}
                   for name, dtype in frame.dtypes.items()]
        result = {"path": str(args.path.resolve()), "rows": int(len(frame)), "columns": columns,
                  "caminho": str(args.path.resolve()), "linhas": int(len(frame)),
                  "colunas": [{"nome": x["name"], "tipo": x["dtype"], "ausentes": x["missing"]} for x in columns]}
        if args.key:
            keys = [item.strip() for item in args.key.split(",") if item.strip()]
            result["key_audit"] = audit_frame(frame, key_columns=keys); result["auditoria_chaves"] = result["key_audit"]
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str)); return 0
    return 2
