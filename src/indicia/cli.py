"""Interface de linha de comando do INDICIA."""
from __future__ import annotations
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Callable
from .conferencia import IGUAL, conferir
from .acquisition import AcquisitionError, DownloadManager, DownloadRequest
from .catalog import default_catalog, group_catalog_by_theme, search_catalog, aviso_da_busca, linhas_da_ficha
from .connectors.datasus import validate_request
from .connectors.tabnet import BASE as TABNET_BASE
from .package import build_integration_package
from .parecidas import CRITERIOS, PADRAO, achar_parecidas
from .retrato import NOMES_DOS_BLOCOS, comparar_cidades, montar_retrato
from .presets import FICHAS, anos_de, lista, montar_pedido
from .fluxo import acquire_dataset, save_connector_result
_save_connector_result = save_connector_result
from .data import DataValidationError, audit_frame, read_dataset_with_metadata
from .history import describe, record as registrar
from .juncao import (NAO, Chave, chaves_candidatas, diagnosticar, juntar, nome_de_saida, montar_grade,
                     salvar_auditoria, sugerir, telas_da_juncao)
from .mudancas import salvar_comparacao
from .study import study_from_file, study_screen
from .perfil import ler_como_texto, perfil_do_arquivo, salvar_perfil, telas
from . import censo, censo_perfil


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="indicia", description="Descubra, baixe e inspecione dados públicos.")
    commands = parser.add_subparsers(dest="command", required=True)
    census = commands.add_parser("censo", help="Rendimento e aluguel por cidade, dos microdados do Censo 2022.")
    census.add_argument("--pasta", help="Pasta do Censo extraída. Se faltar, o programa pergunta.")
    census.add_argument("--uf", help="Códigos dos estados, ex.: 35 ou 35,41.")
    census.add_argument("--municipios", help='Nomes ou códigos separados por vírgula; "" = todos.')
    census.add_argument("--saida", help="Arquivo CSV de resultado (padrão: pasta Downloads).")
    census.add_argument("--repeticoes", type=int, default=censo.REPETICOES_PADRAO)
    census.add_argument("--minimo", type=int, default=censo.MINIMO_PADRAO,
                        help="Mínimo de entrevistas para divulgar um grupo.")
    census.add_argument("--idade-minima", type=int, default=14)
    census.add_argument("--perfil", action="store_true",
                        help="Idade, desemprego e ocupação; um arquivo por estado (--saida = pasta).")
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
    for nome, ajuda in (*((c, f["nome"]) for c, f in FICHAS.items()),
                        ("tabnet", "Qualquer tabulação TabNet.")):
        ficha = FICHAS.get(nome, {})
        p = providers.add_parser(nome, help=ajuda)
        p.add_argument("--anos", required=True, help="Ex.: 2017-2024 ou 2019,2022.")
        if ficha:
            p.add_argument("--municipio", default="",
                           help="Códigos do IBGE; baixa só essas cidades.")
        if nome == "dengue":
            p.add_argument("--mensal", action="store_true", help="Uma linha por mês.")
        if "definicao_uf" in ficha or nome == "tabnet":
            p.add_argument("--uf", default="",
                           help="Siglas separadas por vírgula; sem isto, o país inteiro.")
        if ficha.get("filtro_pedido"):
            p.add_argument(f"--{ficha['filtro_pedido']}", required=True,
                           help="Códigos ou começos de código, ex.: 030106 (cada um separado).")
        if nome == "populacao":
            p.add_argument("--por", help='Coluna de idade, ex.: "Faixa Etária 1". Sem isto, o total.')
        if "mes" in ficha:
            p.add_argument("--mes", type=int, default=ficha["mes"],
                           help="Competência usada em cada ano.")
        if nome == "tabnet":
            p.add_argument("--def", dest="definicao", required=True, help="Ex.: sia/cnv/qa{uf}.def")
            p.add_argument("--linha", default="Município"); p.add_argument("--coluna")
            p.add_argument("--conteudo"); p.add_argument("--mes", type=int)
            p.add_argument("--filtro", action="append", default=[], metavar="NOME=VALOR[,VALOR]")
            p.add_argument("--separar"); p.add_argument("--base", default=TABNET_BASE)
            p.add_argument("--abrir", default="deftohtm.exe?")
            p.add_argument("--valor", default="quantidade", help="Nome da coluna de valor.")
        p.add_argument("--pasta", required=True, type=Path)
    gasto = providers.add_parser("gasto", help="Gasto municipal por função (SICONFI).")
    gasto.add_argument("--anos", required=True)
    gasto.add_argument("--uf", default="", help="Siglas separadas por vírgula; sem isto, o país.")
    gasto.add_argument("--municipios", default="", help="Códigos de 7 dígitos.")
    gasto.add_argument("--funcao", default="", help="Ex.: 10 (Saúde). Sem isto, todas as contas.")
    gasto.add_argument("--pasta", required=True, type=Path)
    receita = providers.add_parser("receita", help="Receita municipal (SICONFI).")
    receita.add_argument("--anos", required=True)
    receita.add_argument("--uf", default=""); receita.add_argument("--municipios", default="")
    receita.add_argument("--pasta", required=True, type=Path)
    for nome, ajuda in (("emprego", "Emprego formal e empresas (CEMPRE)."),
                        ("bolsa-familia", "Bolsa Família em dezembro de cada ano (Ipeadata).")):
        p = providers.add_parser(nome, help=ajuda)
        p.add_argument("--anos", required=True)
        p.add_argument("--municipio", default="", help="Códigos de 7 dígitos.")
        p.add_argument("--pasta", required=True, type=Path)
    ideb = providers.add_parser("ideb", help="IDEB por município (INEP).")
    ideb.add_argument("--etapa", default="anos_iniciais",
                      choices=["anos_iniciais", "anos_finais", "ensino_medio"])
    ideb.add_argument("--municipio", default="")
    ideb.add_argument("--pasta", required=True, type=Path)
    centro = providers.add_parser("localizacao", help="Centro e área de cada cidade (IBGE).")
    centro.add_argument("--municipio", required=True)
    centro.add_argument("--pasta", required=True, type=Path)
    for nome, ajuda in (("municipios", "Tabela oficial de municípios do IBGE."),
                        ("area", "Área de cada município (IBGE)."),
                        ("vizinhos", "Municípios vizinhos (IBGE)."),
                        ("regioes", "Regiões de Saúde de cada município.")):
        providers.add_parser(nome, help=ajuda).add_argument("--pasta", required=True, type=Path)
    hab = providers.add_parser("habilitacoes", help="Estabelecimentos habilitados no CNES.")
    hab.add_argument("--codigos", required=True, help="Ex.: 8201,8202")
    hab.add_argument("--sem-municipio", action="store_true")
    hab.add_argument("--pasta", required=True, type=Path)
    aps = providers.add_parser("aps", help="Cobertura da Atenção Primária (e-Gestor).")
    aps.add_argument("--serie", required=True, choices=["ab", "aps"])
    aps.add_argument("--anos", required=True); aps.add_argument("--mes", type=int, default=12)
    aps.add_argument("--pasta", required=True, type=Path)
    legacy = commands.add_parser("download", help="Download HTTP(S) explícito de um arquivo.")
    legacy.add_argument("--source-id", required=True); legacy.add_argument("--url", required=True)
    legacy.add_argument("--output", required=True, type=Path); legacy.add_argument("--sha256")
    legacy.add_argument("--max-bytes", type=int, default=2_000_000_000)
    legacy.add_argument("--timeout", type=int, default=60); legacy.add_argument("--overwrite", action="store_true")
    check = commands.add_parser("conferir", help="Ver se uma tabela baixada continua igual ao original.")
    check.add_argument("arquivo", type=Path)
    commands.add_parser("assistente", help="Abrir o assistente interativo de busca e download.")
    catalog = commands.add_parser("catalog", aliases=["catalogo"], help="Listar fontes catalogadas.")
    catalog.add_argument("action", choices=["list"], nargs="?", default="list")
    catalog.add_argument("--buscar", metavar="PALAVRA", help="Buscar palavras no nome e na descrição das fontes.")
    catalog.add_argument("--json", action="store_true")
    catalog.add_argument("--ficha", action="store_true", help="Mostrar responsável, período e data de verificação.")
    inspect = commands.add_parser("inspect", aliases=["inspecionar"], help="Inspecionar CSV, Parquet, JSON, XLSX ou ZIP local.")
    inspect.add_argument("path", type=Path); inspect.add_argument("--key", "--chave", dest="key")
    inspect.add_argument("--separador", choices=[",", ";", "\t", "|"])
    inspect.add_argument("--decimal", choices=[",", "."])
    profile = commands.add_parser("perfil", help="Resumo de um arquivo: linhas, colunas, vazios e repetições.")
    profile.add_argument("path", type=Path)
    profile.add_argument("--sem-relatorio", action="store_true", help="Só mostrar na tela, sem gravar o .txt.")
    past = commands.add_parser("historico", help="Ver o que já foi feito com um arquivo.")
    past.add_argument("path", type=Path)
    join = commands.add_parser("juntar", help="Ver se dois arquivos podem ser juntados; só junta com o seu sim.")
    join.add_argument("primeiro", type=Path); join.add_argument("segundo", type=Path)
    join.add_argument("--chave", help="Coluna(s) do primeiro arquivo, separadas por vírgula.")
    join.add_argument("--chave-segundo", help="Nome(s) no segundo arquivo, se forem diferentes.")
    join.add_argument("--saida", type=Path)
    grid = commands.add_parser("grade", help="Juntar várias fontes numa grade município x ano.")
    grid.add_argument("fontes", nargs="+", type=Path)
    grid.add_argument("--municipios", required=True, type=Path,
                      help="CSV de: indicia baixar municipios.")
    grid.add_argument("--anos", required=True)
    grid.add_argument("--separar", help="Coluna(s) que viram uma coluna por categoria, separadas por vírgula.")
    grid.add_argument("--saida", required=True, type=Path)
    pack = commands.add_parser("pacote", help="Zip da grade com fontes, auditoria e somas.")
    pack.add_argument("grade", type=Path); pack.add_argument("--saida", type=Path, default=Path("."))
    portrait = commands.add_parser("retrato", help="Tudo sobre uma cidade, ano a ano, com resumo.")
    portrait.add_argument("cidade"); portrait.add_argument("uf")
    portrait.add_argument("--anos", default="2019-2023")
    portrait.add_argument("--so", default="", help=f"Só estes: {','.join(NOMES_DOS_BLOCOS)}")
    portrait.add_argument("--pasta", type=Path, default=Path("dados"))
    alike = commands.add_parser("parecidas", help="Cidades mais parecidas com a sua.")
    alike.add_argument("cidade"); alike.add_argument("uf")
    alike.add_argument("--ano", type=int, default=2021)
    alike.add_argument("--criterios", default=",".join(PADRAO),
                       help=f"Opções: {','.join(CRITERIOS)}")
    alike.add_argument("--peso", action="append", default=[], metavar="CRITERIO=NUMERO")
    alike.add_argument("--mesma", choices=["uf", "regiao", "brasil"], default="brasil")
    alike.add_argument("--quantas", type=int, default=10)
    alike.add_argument("--comparar", default="", help="Indicadores, como em retrato --so.")
    alike.add_argument("--anos", default="2019-2023", help="Anos da comparação.")
    alike.add_argument("--pasta", type=Path, default=Path("dados"))
    diff = commands.add_parser("comparar", help="O que mudou entre duas versões de um arquivo.")
    diff.add_argument("antigo", type=Path); diff.add_argument("novo", type=Path)
    study = commands.add_parser("estudar", help="Estudo exploratório da tabela de população e PIB.")
    study.add_argument("path", type=Path); study.add_argument("--saida", type=Path)
    convert = commands.add_parser("converter", help="Converter entre CSV e Parquet sem sobrescrever.")
    convert.add_argument("origem", type=Path); convert.add_argument("--para", required=True, choices=["csv", "parquet"])
    convert.add_argument("--saida", type=Path)
    convert.add_argument("--separador", choices=[",", ";", "\t", "|"])
    convert.add_argument("--decimal", choices=[",", "."])
    return parser


def _parametros_tabnet(args) -> tuple[str, dict]:
    """Traduz os subcomandos de TabNet, habilitações e atenção primária para o serviço."""
    fonte, pedido = montar_pedido(args.provider, vars(args))
    if args.provider != "tabnet":
        return fonte, pedido
    filtros = {}
    for item in args.filtro:
        nome, igual, valores = item.partition("=")
        if not igual:
            raise DataValidationError("Escreva o filtro como NOME=VALOR.")
        filtros[nome.strip()] = lista(valores)
    pedido.update(definicao=args.definicao, linha=args.linha, coluna=args.coluna,
                  conteudo=args.conteudo, mes=args.mes, filtros=filtros,
                  separar=args.separar, base=args.base, abrir=args.abrir, valor=args.valor)
    return fonte, pedido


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


def _juntar(args, input_fn) -> int:
    a, b = ler_como_texto(args.primeiro), ler_como_texto(args.segundo)
    if args.chave:
        primeiro = tuple(c.strip() for c in args.chave.split(",") if c.strip())
        segundo = tuple(c.strip() for c in (args.chave_segundo or args.chave).split(",") if c.strip())
        if not primeiro or len(primeiro) != len(segundo):
            raise DataValidationError("Informe a mesma quantidade de colunas nos dois arquivos.")
        opcoes = [c for c in chaves_candidatas(a, b) if (c.primeiro, c.segundo) == (primeiro, segundo)]
        diagnostico = diagnosticar(a, b, opcoes[0] if opcoes else Chave(primeiro, segundo))
    else:
        boas = [d for d in sugerir(a, b) if d["linhas_com_par"]]
        if not boas:
            print("Não achei coluna em comum. Não junte, ou indique as colunas com --chave e --chave-segundo.")
            return 1
        possiveis = [d for d in boas if d["veredito"] != NAO]
        if len(possiveis) > 1:
            print("Há mais de um jeito de ligar os arquivos. Escolha com --chave e --chave-segundo:")
            for d in possiveis:
                print(f"  --chave {','.join(d['chave'].primeiro)} --chave-segundo {','.join(d['chave'].segundo)}")
            return 1
        diagnostico = (possiveis or boas)[0]
    print("\n".join(telas_da_juncao(diagnostico)))
    auditoria = salvar_auditoria(args.primeiro, args.segundo, diagnostico["chave"])
    print(f"Auditoria da integração: {auditoria['relatorio']}")
    if diagnostico["veredito"] == NAO:
        return 1
    if not _confirm("Juntar? [s/N] ", input_fn):
        return 1
    feito = juntar(args.primeiro, args.segundo, args.saida or nome_de_saida(args.primeiro),
                   diagnostico["chave"])
    print(f"Arquivo criado: {feito['saida']} ({feito['linhas']} linhas). Os originais não mudaram.")
    return 0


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
        registrar("conversao", inputs=[source], outputs=[destination],
               parameters={"para": target_format, "separador": output_separator, "decimal": output_decimal})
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
    if args.command == "censo" and args.perfil:
        destino = censo_perfil.comando(args.pasta, args.uf, args.municipios, args.saida,
                                       args.repeticoes, args.minimo, input_fn or input)
        print(f"Pronto. Arquivos perfil_UF.csv em: {destino}")
        print("\n".join(censo_perfil.METODO))
        return 0
    if args.command == "censo":
        destino = censo.comando(args.pasta, args.uf, args.municipios, args.saida, args.repeticoes,
                                args.minimo, args.idade_minima, input_fn or input)
        print(f"Pronto. Tabela: {destino}")
        print("\n".join(censo.METODO))
        return 0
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
        receipt = acquire_dataset(
            "datasus", args.pasta, dataset=dataset, uf=state, ano=year
        )
        print(json.dumps(receipt, ensure_ascii=False, indent=2))
        return 0
    if args.command == "baixar":
        if not _confirm(f"Confirma consulta à fonte {args.provider.upper()} e gravação em {args.pasta}? [s/N] ", input_fn):
            return 1
        if args.provider not in {"ibge", "bcb", "ipea"}:
            fonte, pedido = _parametros_tabnet(args)
            receipt = acquire_dataset(fonte, args.pasta, http_get=http_get,
                                      avisar=lambda texto: print(texto, file=sys.stderr), **pedido)
        elif args.provider == "ibge":
            receipt = acquire_dataset(
                "ibge", args.pasta, http_get=http_get, table=args.tabela,
                variable=args.variavel, period=args.periodo, value_column=args.coluna,
                level=args.nivel, territory=args.territorio, unit=args.unidade,
            )
        elif args.provider == "bcb":
            receipt = acquire_dataset(
                "bcb", args.pasta, http_get=http_get, code=args.codigo,
                start=args.inicio, end=args.fim, name=args.nome, unit=args.unidade,
            )
        else:
            receipt = acquire_dataset(
                "ipea", args.pasta, http_get=http_get, series_code=args.serie, name=args.nome,
            )
        print(json.dumps(receipt, ensure_ascii=False, indent=2))
        return 0
    if args.command == "grade":
        if not _confirm(f"Montar a grade e gravar em {args.saida}? [s/N] ", input_fn):
            return 1
        resultado = montar_grade(args.municipios, args.fontes, anos_de(args.anos), args.saida,
                                 separar=args.separar)
        print(f"Situação: {resultado['situacao']}. {resultado['linhas']} linhas.")
        for nivel, texto in resultado["checagens"]:
            if nivel != "PASSOU":
                print(f"- {nivel}: {texto}")
        print(f"Grade: {resultado['saida']}\nAuditoria: {resultado['relatorio']}")
        return 0 if resultado["situacao"] != "FALHOU" else 1
    if args.command == "retrato":
        if not _confirm(f"Baixar os dados de {args.cidade} ({args.uf}) para {args.pasta}? [s/N] ",
                        input_fn):
            return 1
        r = montar_retrato(args.cidade, args.uf, anos_de(args.anos), args.pasta,
                           blocos=lista(args.so), http_get=http_get,
                           avisar=lambda texto: print(texto, file=sys.stderr))
        print(r["texto"])
        print(f"Tabela: {r['tabela']}\nResumo: {r['resumo']}\nAuditoria: {r['auditoria']}")
        return 0
    if args.command == "parecidas":
        if not _confirm(f"Baixar os dados das cidades para {args.pasta}? [s/N] ", input_fn):
            return 1
        pesos = {}
        for item in args.peso:
            nome, _, numero = item.partition("=")
            try:
                pesos[nome.strip()] = float(numero.replace(",", "."))
            except ValueError as exc:
                raise DataValidationError("Escreva o peso como CRITERIO=NUMERO.") from exc
        avisar = lambda texto: print(texto, file=sys.stderr)  # noqa: E731
        r = achar_parecidas(args.cidade, args.uf, args.pasta, ano=args.ano,
                            criterios=tuple(lista(args.criterios)), pesos=pesos,
                            mesma=args.mesma, quantas=args.quantas, http_get=http_get,
                            avisar=avisar)
        print(r["texto"])
        print(f"Tabela: {r['tabela']}")
        if args.comparar:
            c = comparar_cidades(r["cidades"], lista(args.comparar), anos_de(args.anos),
                                 args.pasta / "comparacao", http_get=http_get, avisar=avisar)
            print(f"Comparação: {c['tabela']}\nAuditoria: {c['auditoria']}")
        return 0
    if args.command == "pacote":
        print(f"Pacote: {build_integration_package(args.grade, args.saida)}")
        return 0
    if args.command == "download":
        receipt = DownloadManager().download(DownloadRequest(
            source_id=args.source_id, url=args.url, destination=args.output, expected_sha256=args.sha256,
            max_bytes=args.max_bytes, timeout=args.timeout, overwrite=args.overwrite))
        registrar("download", outputs=[args.output], parameters=receipt.standard())
        print(json.dumps(receipt.to_dict(), ensure_ascii=False, indent=2)); return 0
    if args.command in {"catalog", "catalogo"}:
        records = default_catalog()
        if args.buscar is not None:
            records = search_catalog(records, args.buscar)
            if aviso_da_busca(args.buscar) and not args.json:
                print(aviso_da_busca(args.buscar))
        if args.ficha and not args.json:
            for record in records:
                print(f"\n{record.name}")
                print("\n".join(linhas_da_ficha(record)))
            return 0 if records else 1
        if args.buscar is not None:
            if args.json:
                print(json.dumps([record.__dict__ for record in records], ensure_ascii=False, indent=2))
            elif not records:
                print("Nenhuma fonte encontrada. Tente outra palavra ou consulte os catálogos oficiais.")
            else:
                for record in records:
                    status = "testado ao vivo (só nos casos listados no README)" if record.live_tested else "não testado ao vivo"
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
            for theme, theme_records in group_catalog_by_theme(records, por_municipio=True).items():
                print()
                print(theme)
                for record in theme_records:
                    print(f"  {record.institution} | {record.dataset_id} | {record.name}")
                    print(f"    {record.source_url}")
        return 0
    if args.command == "conferir":
        resultados = conferir(args.arquivo)
        for resultado in resultados:
            print(resultado.mensagem)
        return 0 if all(r.situacao == IGUAL for r in resultados) else 1
    if args.command in {"inspect", "inspecionar"}:
        print(json.dumps(_inspect(args.path, args.key, args.separador, args.decimal),
                         ensure_ascii=False, indent=2, default=str)); return 0
    if args.command == "perfil":
        if args.sem_relatorio:
            print("\n".join(telas(perfil_do_arquivo(args.path))))
        else:
            resultado = salvar_perfil(args.path)
            print("\n".join(resultado["tela"]))
            print(f"Detalhes: {resultado['relatorio']}")
        return 0
    if args.command == "historico":
        print("\n".join(describe(args.path)))
        return 0
    if args.command == "juntar":
        return _juntar(args, input_fn)
    if args.command == "comparar":
        resultado = salvar_comparacao(args.antigo, args.novo)
        print("\n".join(resultado["tela"]))
        print(f"Detalhes: {resultado['relatorio']}")
        return 0
    if args.command == "estudar":
        resultado = study_from_file(args.path, args.saida or args.path.parent / "estudo")
        print("\n".join(study_screen(resultado)))
        return 0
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
