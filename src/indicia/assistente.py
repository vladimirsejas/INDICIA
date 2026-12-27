"""Assistente interativo em português, organizado por tema do catálogo."""
from __future__ import annotations

import difflib
import gzip
import hashlib
import json
import re
import sys
import tempfile
import textwrap
import unicodedata
from datetime import date
from pathlib import Path
from typing import Callable

from .catalog import POR_MUNICIPIO, default_catalog, group_catalog_by_theme, search_catalog, aviso_da_busca, linhas_da_ficha
from .connectors.datasus import validate_request
from .acquisition import AcquisitionError
from .data import DataValidationError
from .fluxo import acquire_dataset, build_city_population_gdp_2022
from .history import history_path
from .juncao import NAO, juntar, nome_de_saida, salvar_auditoria, sugerir, telas_da_juncao
from .mudancas import salvar_comparacao
from .perfil import ler_como_texto, salvar_perfil
from .sources import DataStore, _http_get
from .study import study_from_file, study_screen
from .sim_explain import explain_sim_csv
from .presets import FICHAS, anos_de, lista, montar_pedido
from .juncao import montar_grade
from .package import build_integration_package
from .parecidas import CRITERIOS, PADRAO, achar_parecidas
from .retrato import (BLOCOS, comparar_cidades, e_assunto, explicar_assunto, montar_retrato,
                      nomes_parecidos, tabela_de_municipios)


PRIVACY_NOTICE = (
    "Microdados são dados com uma linha por registro individual, sem nome. "
    "ATENÇÃO: este arquivo contém microdados. Não tente identificar pessoas, "
    "reidentificar registros ou cruzar informações com essa finalidade."
)


NOMES_SIMPLES = {
    "datasus_sim_uf_ano": "Mortes (óbitos), por estado e ano (SIM)",
    "datasus_sinasc_uf_ano": "Nascimentos, por estado e ano (SINASC)",
    "ibge_sidra_population_2022": "Quantas pessoas moram em cada cidade (Censo 2022)",
    "ibge_sidra_gdp_2022": "Riqueza produzida em cada cidade, o PIB (você escolhe o ano)",
    "ibge_sidra_population_gdp_2022": "População e PIB de cada cidade, juntos (2022)",
    "ipea_data_portal": "Outras séries do Ipea (só o endereço para consulta)",
    "bcb_sgs_4390_2020_2024": "Juros Selic, mês a mês (você escolhe os anos)",
    "ipea_precos12_ipca12": "Preços: índice da inflação oficial (IPCA)",
    "ipea_precos12_ipcag12": "Inflação de cada mês, em % (IPCA)",
    **{f["catalogo_id"]: f["nome_simples"] for f in FICHAS.values()},
    "cnes_habilitacoes": "Estabelecimentos habilitados (por código)",
    "egestor_atencao_primaria": "Cobertura da atenção primária em cada cidade",
    "siconfi_despesa_funcao": "Quanto cada cidade gasta, por área (Saúde e outras)",
    "ibge_municipios": "Lista oficial de cidades e seus códigos",
    "regioes_saude": "Região de saúde de cada cidade (tabela atual)",
    "siconfi_receita": "Quanto cada cidade arrecada e recebe",
    "ibge_cempre": "Empregos e empresas em cada cidade",
    "ipea_bolsa_familia": "Bolsa Família em cada cidade",
    "inep_ideb": "Nota das escolas (IDEB) em cada cidade",
    "ibge_areas": "Tamanho de cada cidade (área)",
    "ibge_vizinhos": "Cidades vizinhas",
    "ibge_localizacao": "Onde fica uma cidade (mapa: latitude e longitude)",
}


_ANOS = ("anos", "Quais anos? Exemplo: 2017-2024", "2017-2024")
_UF = ("uf", "Quais estados? Siglas separadas por vírgula, ou 'todas'", "")

# comando -> perguntas (nome, texto, o que o Enter usa)
PERGUNTAS_DA_FONTE = {
    "sia": (_UF, _ANOS, ("procedimento", "Código do procedimento (ou começo dele)", "030106")),
    "cnes": (_UF, _ANOS),
    "regiao": (_UF, ("anos", "Quais anos? Exemplo: 2023", "2023")),
    "populacao": (_ANOS, ("por", "Por idade? Escreva Faixa Etária 1, ou Enter para o total", "")),
    "leitos": (_ANOS,),
    "leitos-uti": (_ANOS,),
    "equipamentos": (_ANOS,),
    "medicos": (_ANOS,),
    "habilitacoes": (("codigos", "Códigos de habilitação, separados por vírgula", ""),),
    "aps": (("serie", "Qual série: ab (antiga, até 2020) ou aps (nova)", "aps"),
            ("anos", "Quais anos? Exemplo: 2023", "2023")),
    "planos": (("anos", "Quais anos? Exemplo: 2023", "2023"),),
    "gasto": (("uf", "Quais estados? Siglas, ou 'todas' (demora muitas horas)", "SP"),
              ("anos", "Quais anos? Exemplo: 2023", "2023"),
              ("funcao", "Qual função? 10 é Saúde", "10")),
    "municipios": (),
    "regioes": (),
    "obitos": (_ANOS,),
    "obitos-violentos": (_ANOS,),
    "obitos-infantis": (_ANOS,),
    "nascidos": (_ANOS,),
    "dengue": (_ANOS,),
    "receita": (("municipios", "Código da cidade (7 dígitos)", "3543907"),
                ("anos", "Quais anos? Exemplo: 2023", "2023")),
    "emprego": (_ANOS,),
    "bolsa-familia": (_ANOS,),
    "ideb": (("etapa", "anos_iniciais, anos_finais ou ensino_medio", "anos_iniciais"),),
    "area": (),
    "vizinhos": (),
    "localizacao": (("municipio", "Código da cidade (7 dígitos)", "3543907"),),
}


# bases cujos anos publicados são perguntados à fonte; sem resposta, vale a lista abaixo
PERIODOS_NA_FONTE = {
    "ibge_sidra_gdp_2022": "https://servicodados.ibge.gov.br/api/v3/agregados/5938/periodos",
}

# base -> (primeiro ano, último ano, o que o Enter baixa)
ANOS_PARA_ESCOLHER = {
    "ibge_sidra_gdp_2022": (2002, 2023, (2023, 2023)),
    "bcb_sgs_4390_2020_2024": (1986, date.today().year, (2020, date.today().year)),
}


TABELAS_POR_CIDADE = {"ibge_sidra_population_2022", "ibge_sidra_gdp_2022", "ibge_sidra_population_gdp_2022"}


AJUDA_ERRO = (
    "O que fazer: confira a internet e tente de novo. Se for mortes ou nascimentos, "
    "tente um ano anterior, porque o ano pedido pode não estar publicado."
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
PREPOSICOES_ESTADOS = {
    "AC": "do Acre", "AL": "de Alagoas", "AP": "do Amapá", "AM": "do Amazonas",
    "BA": "da Bahia", "CE": "do Ceará", "DF": "do Distrito Federal",
    "ES": "do Espírito Santo", "GO": "de Goiás", "MA": "do Maranhão",
    "MT": "de Mato Grosso", "MS": "de Mato Grosso do Sul", "MG": "de Minas Gerais",
    "PA": "do Pará", "PB": "da Paraíba", "PR": "do Paraná", "PE": "de Pernambuco",
    "PI": "do Piauí", "RJ": "do Rio de Janeiro", "RN": "do Rio Grande do Norte",
    "RS": "do Rio Grande do Sul", "RO": "de Rondônia", "RR": "de Roraima",
    "SC": "de Santa Catarina", "SP": "de São Paulo", "SE": "de Sergipe",
    "TO": "do Tocantins",
}


def _preposicao_estado(uf: str) -> str:
    """Retorna o nome da UF com a contração/preposição natural do português."""
    return PREPOSICOES_ESTADOS[uf]


UNIDADES_CIDADE = {"populacao": "moradores", "pib": "mil reais (PIB)"}


def _sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in decomposto if not unicodedata.combining(c)).casefold().strip()


# siglas que também são palavras comuns ("to no Acre", "se for", "pe de serra")
SIGLAS_AMBIGUAS = {"al", "am", "ap", "ce", "es", "ma", "pa", "pe", "se", "to"}


def _sigla_do_estado(resposta: str) -> str:
    """Encontra a UF em uma frase. Na dúvida, devolve a resposta para perguntar de novo.

    O nome por extenso vale mais que a sigla. Uma sigla que também é palavra comum
    só vale sozinha ou escrita em maiúsculas no meio de uma frase normal. Se a
    frase citar dois estados, nenhum é escolhido.
    """
    texto = _sem_acento(resposta)
    so_isso = texto.strip(" .,!?")
    if so_isso.upper() in ESTADOS:
        return so_isso.upper()
    achados = set()
    for sigla, nome in sorted(ESTADOS.items(), key=lambda par: -len(par[1])):
        padrao = rf"\b{re.escape(_sem_acento(nome))}\b"
        # "para" sem acento quase sempre é a preposição, não o Pará
        if sigla == "PA" and not (
            "pará" in unicodedata.normalize("NFC", resposta).casefold()
            or so_isso == "para"
            or re.search(r"\b(do|no) para\b", texto)
        ):
            continue
        if re.search(padrao, texto):
            achados.add(sigla)
            texto = re.sub(padrao, " ", texto)
    frase_em_maiusculas = resposta.isupper()
    for palavra in re.findall(r"[^\W\d_]+", resposta):
        sigla = palavra.upper()
        if sigla not in ESTADOS or _sem_acento(palavra) not in texto.split():
            continue
        if palavra.casefold() not in SIGLAS_AMBIGUAS or (
            palavra.isupper() and not frase_em_maiusculas
        ):
            achados.add(sigla)
    return achados.pop() if len(achados) == 1 else resposta


def _no_estado(uf: str) -> str:
    """'no Acre', 'na Bahia', 'em São Paulo'."""
    if uf in {"AC", "AP", "AM", "CE", "DF", "ES", "MA", "PA", "PR", "PI", "RJ", "RN", "RS", "TO"}:
        artigo = "no"
    elif uf in {"BA", "PB"}:
        artigo = "na"
    else:
        artigo = "em"
    return f"{artigo} {ESTADOS[uf]}"


PALAVRAS_DE_PERGUNTA = re.compile(
    r"\b(quant[oa]s?|moradores|habitantes|populacao|morreu|morreram|mortes|nasceu|nasceram|"
    r"nascimentos|pib|tem|teve|capital)\b"
)


def _achar_cidades(limpos, completos, procurado: str):
    """Marca as linhas cuja cidade corresponde ao que a pessoa escreveu.

    Tenta, nesta ordem: nome exato; nome seguido do estado ("campinas são paulo");
    pedaço do nome; e, só quando a resposta é uma pergunta, o nome dentro da frase.
    """
    achadas = (limpos == procurado) | (completos == procurado)
    if achadas.any():
        return achadas
    for nome in sorted((_sem_acento(n) for n in ESTADOS.values()), key=len, reverse=True):
        if procurado.endswith(" " + nome):
            achadas = limpos == procurado[: -len(nome)].strip(" -")
            if achadas.any():
                return achadas
    achadas = completos.str.contains(procurado, regex=False)
    if achadas.any() or not PALAVRAS_DE_PERGUNTA.search(procurado):
        return achadas
    frase = f" {procurado} "
    dentro = {nome for nome in limpos.unique() if f" {nome} " in frase}
    # "claro" não conta quando "rio claro" também está na frase
    dentro = {n for n in dentro if not any(n != m and f" {n} " in f" {m} " for m in dentro)}
    return limpos.isin(dentro)


def _ano_da_resposta(resposta: str) -> str | None:
    """Extrai um ano de quatro dígitos de uma frase comum."""
    encontrado = re.search(r"\b((?:19|20)\d{2})\b", resposta)
    return encontrado.group(1) if encontrado else None


def _consulta_cidade(resposta: str) -> str:
    """Tira pedidos do começo e ano ou sigla do fim, sem mexer no meio do nome."""
    texto = _sem_acento(resposta)
    # nome do estado só sai quando vem separado: "Rio Claro, São Paulo"
    estados = "|".join(_sem_acento(nome) for nome in ESTADOS.values())
    texto = re.sub(rf"(?<=\w)\s*(,|/|\(| - )\s*(estado de )?({estados})\b", " ", texto)
    texto = " ".join(re.sub(r"[?!.,;:/()]+", " ", texto).split())
    inicio = (r"^(por favor|quero saber|quero ver|quero|gostaria de saber|gostaria de ver|"
              r"gostaria de|me diga|me mostre|mostre|consultar|ver|saber|a cidade de|cidade de|"
              r"o municipio de|municipio de|na cidade de|em)(\s+|$)")
    siglas = "|".join(sigla.casefold() for sigla in ESTADOS)
    fim = rf"(\s+(por favor|(em |no ano de |de )?(19|20)\d\d|(- )?({siglas})))$"
    anterior = None
    while texto != anterior:
        anterior = texto
        texto = re.sub(fim, "", re.sub(inicio, "", texto)).strip()
    return texto


SINONIMOS = {
    "datasus_sim_uf_ano": "morte mortes morreu morreram obito obitos obtos mortalidade falecimento falecimentos",
    "datasus_sinasc_uf_ano": "nascimento nascimentos nacimento nacimentos nascidos nasceu nasceram bebe bebes natalidade parto partos",
    "ibge_sidra_population_2022": "populacao populacoa habitantes moradores pessoas gente censo cidade cidades municipio",
    "ibge_sidra_gdp_2022": "pib riqueza produto interno bruto",
    "ibge_sidra_population_gdp_2022": "populacao pib pessoa pessoas riqueza produto interno bruto juntos",
    "bcb_sgs_4390_2020_2024": "juros juro selic selci taxa",
    "ipea_precos12_ipca12": "precos preco ipca indice",
    "ipea_precos12_ipcag12": "inflacao inflacao mensal porcentagem taxa",
}

PEDIDOS_FORA_ESCOPO = {
    "bairro", "bairros", "cpf", "nomes", "previsao", "prever",
    "identificar", "reidentificar",
}

PALAVRAS_SAIR = {"sair", "fim", "parar", "encerrar", "tchau"}
PALAVRAS_VOLTAR = {"voltar", "volta", "menu"}
PALAVRAS_AJUDA = {"?", "ajuda", "help", "nao sei", "como", "o que"}
PALAVRAS_SIM = {"s", "sim", "ok", "pode", "quero", "claro", "isso"}
PALAVRAS_NAO = {"n", "nao", "cancelar"}


def _comando(resposta: str) -> str:
    """Devolve 'sair', 'voltar', 'ajuda' ou a própria resposta simplificada."""
    texto = _sem_acento(resposta).rstrip(".! ")
    if texto in PALAVRAS_SAIR:
        return "sair"
    if texto in PALAVRAS_VOLTAR:
        return "voltar"
    if texto in PALAVRAS_AJUDA:
        return "ajuda"
    return texto


NUMEROS = {
    "um": "1", "uma": "1", "primeiro": "1", "primeira": "1", "dois": "2", "duas": "2",
    "segundo": "2", "segunda": "2", "tres": "3", "terceiro": "3", "terceira": "3",
    "quatro": "4", "cinco": "5",
}


def _numero(resposta: str) -> str:
    """Transforma 'um', '1.', '1)' ou 'opção 1' em '1'; o resto volta igual."""
    texto = re.sub(r"^(opcao|numero|o|a|n\.?)\s+", "", _comando(resposta))
    texto = texto.rstrip(".)º° ")
    texto = NUMEROS.get(texto, texto)
    return texto if texto.isdigit() else resposta


def _procurar(records, consulta: str):
    """Busca por frase, sinônimos e pequenos erros de digitação."""
    achados = search_catalog(records, consulta)
    if achados:
        return achados
    palavras = {
        palavra for palavra in re.findall(r"[a-z0-9]+", _sem_acento(consulta))
        if palavra not in {"a", "o", "as", "os", "de", "do", "da", "em", "no", "na",
                           "por", "para", "pra", "e", "qual", "quais", "quanto", "quantos",
                           "quantas", "quero", "gostaria", "saber", "ver", "me", "diga",
                           "mostre", "teve", "tem", "houve", "ano", "cidade", "municipio"}
    }
    encontrados = []
    for record in records:
        sinonimos = set(SINONIMOS.get(record.dataset_id, "").split())
        direta = bool(palavras & sinonimos)
        aproximada = any(
            len(palavra) >= 5
            and difflib.get_close_matches(palavra, sinonimos, n=1, cutoff=0.78)
            for palavra in palavras
        )
        if direta or aproximada:
            encontrados.append(record)
    return encontrados


def _baixar(arguments, http_get):
    """Executa diretamente o caso de uso de aquisição; não chama a CLI nem captura stdout."""
    def value(flag, default=None):
        if flag not in arguments:
            return default
        index = arguments.index(flag)
        return arguments[index + 1] if index + 1 < len(arguments) else default

    try:
        if len(arguments) < 2 or arguments[0] != "baixar":
            raise DataValidationError("Comando de aquisição inválido.")
        provider = arguments[1]
        destination = value("--pasta", "./dados")
        if provider == "datasus":
            receipt = acquire_dataset(
                "datasus", destination,
                dataset=arguments[2], uf=value("--uf"), ano=int(value("--ano")),
            )
        elif provider == "ibge":
            receipt = acquire_dataset(
                "ibge", destination, http_get=http_get,
                table=value("--tabela"), variable=value("--variavel"),
                period=value("--periodo"), value_column=value("--coluna", "valor"),
                level=value("--nivel", "n6"), territory=value("--territorio", "all"),
                unit=value("--unidade", ""),
            )
        elif provider == "bcb":
            receipt = acquire_dataset(
                "bcb", destination, http_get=http_get, code=int(value("--codigo")),
                start=value("--inicio"), end=value("--fim"),
                name=value("--nome", "Série SGS"), unit=value("--unidade", ""),
            )
        elif provider == "ipea":
            receipt = acquire_dataset(
                "ipea", destination, http_get=http_get,
                series_code=value("--serie"), name=value("--nome"),
            )
        else:
            raise DataValidationError(f"Fonte de aquisição desconhecida: {provider!r}.")
        return receipt, False, None
    except AcquisitionError as exc:
        repetido = re.search(r"Já existe arquivo de saída para (\S+): (.+)", str(exc))
        if repetido:
            seguro = re.sub(r"[^A-Za-z0-9_.-]", "_", repetido.group(1))
            caminho = Path(repetido.group(2).strip()) / f"{seguro}.csv"
            if caminho.exists():
                return {"csv": str(caminho)}, True, None
        return None, False, str(exc)
    except (DataValidationError, OSError, ValueError, KeyError, IndexError) as exc:
        return None, False, str(exc) or exc.__class__.__name__

def _contar_na_cidade(caminho_csv, sistema, estado, ano, pasta, input_fn, output_fn, http_get):
    """Conta registros por município de residência e calcula taxas com o Censo 2022."""
    import pandas as pd

    o_que = "mortes" if sistema == "sim" else "nascimentos"
    indicador = "mortes" if sistema == "sim" else "nascimentos"
    quantos = "quantas" if sistema == "sim" else "quantos"
    cidades = None
    codigos = None
    total_estado = 0
    populacao_estado = None
    outra = None

    while True:
        resposta, outra = (outra, None) if outra is not None else (input_fn(
            f"Quer saber {quantos} {o_que} houve em uma cidade? Escreva o nome dela, por exemplo Rio Claro, "
            "e aperte Enter. Para pular, só aperte Enter: "
        ), None)
        procurado = _comando(resposta)
        if procurado == "sair":
            return "sair"
        if procurado in {"", "voltar"} | PALAVRAS_NAO:
            return None
        if procurado == "ajuda":
            output_fn("Escreva o nome de uma cidade, como Rio Claro, ou aperte Enter para pular.")
            continue
        procurado = _consulta_cidade(procurado)
        if not procurado:
            output_fn("Escreva somente o nome da cidade, por exemplo: Rio Claro.")
            continue

        if cidades is None:
            tabela = pd.read_csv(caminho_csv, dtype=str, usecols=lambda c: c == "CODMUNRES")
            if "CODMUNRES" not in tabela.columns:
                output_fn("Este arquivo não traz o município de residência (CODMUNRES); não consigo contar.")
                return None
            # A chave é o município de residência; município de ocorrência não é utilizado.
            codigos = tabela["CODMUNRES"].fillna("").str.slice(0, 6)
            recibo, _, erro = _baixar(
                ["baixar", "ibge", "--tabela", "4709", "--variavel", "93", "--periodo", "2022",
                 "--coluna", "populacao", "--pasta", str(pasta)],
                http_get,
            )
            if erro:
                output_fn(
                    "Não consegui buscar a população e os nomes das cidades no IBGE agora. "
                    "A contagem não será feita porque não consigo identificar o município."
                )
                return None
            nomes = pd.read_csv(recibo["csv"], dtype={"municipality_code": str})
            if "municipality_name" not in nomes.columns:
                output_fn("A consulta do IBGE não trouxe os nomes dos municípios; não consigo identificar a cidade.")
                return None
            if "populacao" not in nomes.columns:
                nomes["populacao"] = pd.NA
            do_estado = nomes["municipality_name"].astype(str).str.contains(
                rf"(?:- {estado}|\({estado}\))$", regex=True
            )
            cidades = nomes[do_estado].copy()
            codigos_estado = set(cidades["municipality_code"].astype(str).str.slice(0, 6))
            total_estado = int(codigos.isin(codigos_estado).sum())
            valores_estado = pd.to_numeric(cidades["populacao"], errors="coerce")
            if (
                not cidades.empty
                and valores_estado.notna().all()
                and (valores_estado > 0).all()
            ):
                populacao_estado = float(valores_estado.sum())

        limpos = cidades["municipality_name"].map(_sem_acento).str.replace(
            r"(\s+-\s+[a-z]{2}|\s*\([a-z]{2}\))$", "", regex=True
        )
        # só o nome, sem "- SP": escrever a sigla sozinha não lista o estado inteiro
        if e_assunto(resposta) and not (limpos == procurado).any():
            output_fn(explicar_assunto(resposta))
            continue
        achadas = cidades[_achar_cidades(limpos, limpos, procurado)]
        if achadas.empty:
            parecidas = _parecidas_na_lista(cidades, limpos, procurado)
            if parecidas.empty:
                output_fn(f"Não achei essa cidade {_no_estado(estado)}. Confira o nome.")
                continue
            achadas = _escolher_sugestao(parecidas, input_fn, output_fn)
            if isinstance(achadas, tuple):
                outra = achadas[0]
                continue
            if isinstance(achadas, str):
                return "sair" if achadas == "sair" else None
        if len(achadas) > 10:
            output_fn("Há muitas cidades com esse pedaço de nome. Escreva o nome inteiro.")
            continue

        for _, linha in achadas.iterrows():
            codigo_municipio = str(linha["municipality_code"])[:6]
            total_cidade = int((codigos == codigo_municipio).sum())
            numero = f"{total_cidade:,}".replace(",", ".")
            output_fn(f"{linha['municipality_name']}: {numero} {o_que} de moradores em {ano}")

            populacao_cidade = pd.to_numeric(
                pd.Series([linha.get("populacao")]), errors="coerce"
            ).iloc[0]
            if pd.notna(populacao_cidade) and populacao_cidade > 0:
                taxa_cidade = total_cidade / float(populacao_cidade) * 1000
                taxa_formatada = f"{taxa_cidade:.1f}".replace(".", ",")
                output_fn(f"{taxa_formatada} {indicador} a cada 1.000 habitantes.")
            else:
                output_fn(
                    "Não há taxa municipal porque a população de 2022 deste município "
                    "não está disponível na consulta do IBGE."
                )

            if populacao_estado is not None and populacao_estado > 0:
                taxa_estado = total_estado / populacao_estado * 1000
                taxa_formatada = f"{taxa_estado:.1f}".replace(".", ",")
                total_formatado = f"{total_estado:,}".replace(",", ".")
                output_fn(
                    f"No estado {_preposicao_estado(estado)}, foram {total_formatado} "
                    f"{o_que} de residentes. A taxa foi {taxa_formatada} "
                    f"{indicador} a cada 1.000 habitantes."
                )
            else:
                output_fn(
                    "Não há taxa estadual porque falta população de 2022 de um ou mais "
                    "municípios na consulta do IBGE."
                )

            if str(ano) != "2022":
                output_fn(
                    f"A população usada é do Censo 2022 e pode ser de ano diferente dos dados de {ano}."
                )
            if sistema == "sim":
                output_fn(
                    "Cidades com mais idosos tendem a ter mais mortes; por isso, a taxa "
                    "não mostra onde o atendimento de saúde é melhor."
                )
            else:
                output_fn(
                    "Essa taxa é uma comparação descritiva e não mostra onde o atendimento "
                    "de saúde é melhor."
                )

        if len(achadas) == 1:
            linha = achadas.iloc[0]
            codigo_municipio = str(linha["municipality_code"])[:6]
            if (codigos == codigo_municipio).any():
                pergunta = "só com as mortes" if sistema == "sim" else "só com os nascimentos"
                quer = _comando(input_fn(
                    f"Quer um arquivo {pergunta} de {linha['municipality_name']}? Escreva s e "
                    "aperte Enter. Para continuar sem isso, só aperte Enter: "
                ))
                if quer == "sair":
                    return "sair"
                if quer in PALAVRAS_SIM:
                    completo = ler_como_texto(Path(caminho_csv))
                    so_da_cidade = completo[
                        completo["CODMUNRES"].fillna("").str.slice(0, 6) == codigo_municipio
                    ]
                    recorte = _salvar_recorte(
                        caminho_csv, so_da_cidade, str(linha["municipality_name"]), codigo_municipio
                    )
                    output_fn(f"Separei um arquivo só com essa cidade: {Path(recorte).name}")
                    return recorte


def _faixa_de_anos(dataset_id: str, http_get):
    """(primeiro, último, padrão do Enter), conforme a fonte publica hoje."""
    reserva = ANOS_PARA_ESCOLHER[dataset_id]
    if dataset_id not in PERIODOS_NA_FONTE:
        return reserva
    try:
        resposta = (http_get or _http_get)(PERIODOS_NA_FONTE[dataset_id], 10)
        anos = [int(item["id"]) for item in json.loads(resposta.decode("utf-8"))
                if re.fullmatch(r"(?:19|20)\d\d", str(item["id"]))]
        return min(anos), max(anos), (max(anos), max(anos))
    except Exception:  # sem resposta utilizável, o assistente segue com a lista conhecida
        return reserva


def _perguntar_anos(dataset_id: str, input_fn, output_fn, faixa=None):
    """Devolve (primeiro, último), "voltar" ou "sair"."""
    minimo, maximo, padrao = faixa or ANOS_PARA_ESCOLHER[dataset_id]
    enter = str(padrao[0]) if padrao[0] == padrao[1] else f"{padrao[0]} até {padrao[1]}"
    while True:
        resposta = _comando(input_fn(
            f"Quais anos? Há dados de {minimo} a {maximo}. Escreva um ano (2015), dois anos "
            f"(2010 2020) ou a palavra todos. Para {enter}, só aperte Enter: "
        ))
        if resposta in {"sair", "voltar"}:
            return resposta
        if not resposta:
            return padrao
        if resposta in {"todos", "todos os anos", "tudo"}:
            return minimo, maximo
        anos = sorted(int(ano) for ano in re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", resposta))
        if anos and minimo <= anos[0] and anos[-1] <= maximo:
            return anos[0], anos[-1]
        output_fn(f"Escreva anos entre {minimo} e {maximo}, com 4 números. Exemplo: 2010 2020.")


def _baixar_anos(partes, pasta, nome: str, output_fn, http_get):
    """Baixa uma ou várias partes e publica um único CSV com o comprovante de cada uma."""
    import pandas as pd

    destino = Path(pasta)
    destino.mkdir(parents=True, exist_ok=True)
    final = destino / f"{nome}.csv"
    comprovante = destino / f"{nome}.origem.json"
    if final.exists() and comprovante.exists():
        return {"csv": str(final.resolve()), "provenance": str(comprovante.resolve())}, True, None
    tabelas, origens = [], []
    with tempfile.TemporaryDirectory() as temporaria:
        for numero, (rotulo, argumentos) in enumerate(partes):
            if len(partes) > 1:
                output_fn(f"Baixando {rotulo} ({numero + 1} de {len(partes)})...")
            recibo, _, erro = _baixar(
                [*argumentos, "--pasta", str(Path(temporaria) / str(numero))], http_get
            )
            if erro:
                return None, False, erro
            tabelas.append(ler_como_texto(Path(recibo["csv"])))
            origem = Path(recibo["provenance"])
            dados = json.loads(origem.read_text(encoding="utf-8"))
            dados.pop("saved_csv", None)
            origens.append(dados)
    tudo = pd.concat(tabelas, ignore_index=True)
    tudo.to_csv(final, index=False, encoding="utf-8")
    comprovante.write_text(json.dumps({
        "arquivo": final.name,
        "linhas": int(len(tudo)),
        "sha256": hashlib.sha256(final.read_bytes()).hexdigest(),
        "partes": origens,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"csv": str(final.resolve()), "provenance": str(comprovante.resolve()),
            "rows": int(len(tudo))}, False, None


def _cidade_do_estado(estado, pasta, input_fn, output_fn, http_get):
    """Pergunta uma cidade do estado antes de baixar. None = estado inteiro."""
    import pandas as pd

    nomes = None
    outra = None
    while True:
        resposta, outra = (outra, None) if outra is not None else (input_fn(
            "Quer só uma cidade? Escreva o nome dela, por exemplo Rio Claro, e aperte Enter. "
            "Para o estado inteiro, só aperte Enter: "
        ), None)
        procurado = _comando(resposta)
        if procurado in {"sair", "voltar"}:
            return procurado
        if procurado in {""} | PALAVRAS_NAO:
            return None
        procurado = _consulta_cidade(procurado)
        if not procurado:
            output_fn("Escreva somente o nome da cidade, por exemplo: Rio Claro.")
            continue
        if nomes is None:
            recibo, _, erro = _baixar(
                ["baixar", "ibge", "--tabela", "4709", "--variavel", "93", "--periodo", "2022",
                 "--coluna", "populacao", "--pasta", str(pasta)],
                http_get,
            )
            if erro:
                output_fn("Não consegui buscar os nomes das cidades no IBGE agora. "
                          "Aperte Enter para baixar o estado inteiro, ou escreva voltar.")
                continue
            tabela = pd.read_csv(recibo["csv"], dtype={"municipality_code": str})
            nomes = tabela[tabela["municipality_name"].astype(str).str.contains(
                rf"(?:- {estado}|\({estado}\))$", regex=True)]
        limpos = nomes["municipality_name"].map(_sem_acento).str.replace(
            r"(\s+-\s+[a-z]{2}|\s*\([a-z]{2}\))$", "", regex=True
        )
        if e_assunto(resposta) and not (limpos == procurado).any():
            output_fn(explicar_assunto(resposta))
            continue
        achadas = nomes[_achar_cidades(limpos, limpos, procurado)]
        if achadas.empty:
            parecidas = _parecidas_na_lista(nomes, limpos, procurado)
            if parecidas.empty:
                output_fn(f"Não achei essa cidade {_no_estado(estado)}. Confira o nome.")
                continue
            achadas = _escolher_sugestao(parecidas, input_fn, output_fn)
            if isinstance(achadas, tuple):
                outra = achadas[0]
                continue
            if isinstance(achadas, str):
                return achadas
        if len(achadas) > 10:
            output_fn("Há muitas cidades com esse pedaço de nome. Escreva o nome inteiro.")
            continue
        if len(achadas) > 1:
            achadas = _escolher_cidade(achadas, input_fn, output_fn)
            if isinstance(achadas, str):
                if achadas == "sair":
                    return "sair"
                continue
        linha = achadas.iloc[0]
        output_fn(f"Cidade escolhida: {linha['municipality_name']}.")
        return str(linha["municipality_name"]), str(linha["municipality_code"])[:6]


def _baixar_saude_periodo(sistema, estado, primeiro, ultimo, pasta, cidade, output_fn, http_get):
    """Um download por ano. Com cidade: um CSV só. Sem cidade: um CSV por ano e um índice.

    Devolve (arquivo principal, outros arquivos para entregar) ou (None, []).
    """
    import pandas as pd

    destino = Path(pasta)
    o_que = "mortes" if sistema == "sim" else "nascimentos"
    anos_ok, faltaram, partes, extras, origens = [], [], [], [], []
    for ano in range(primeiro, ultimo + 1):
        output_fn(f"Baixando {ano} ({ano - primeiro + 1} de {ultimo - primeiro + 1})...")
        recibo, _, erro = _baixar(
            ["baixar", "datasus", sistema, "--uf", estado, "--ano", str(ano),
             "--pasta", str(destino)], http_get,
        )
        if erro:
            output_fn(f"Não consegui o ano {ano}: {erro}")
            faltaram.append(ano)
            continue
        arquivo = Path(recibo["csv"])
        origem = arquivo.with_name(f"{arquivo.stem}.origem.json")
        tabela = ler_como_texto(arquivo)
        if cidade is None:
            linhas = len(tabela)
            extras.append(arquivo)
            if origem.exists():
                extras.append(origem)
        else:
            if "CODMUNRES" not in tabela.columns:
                output_fn(f"O arquivo de {ano} não traz o município de residência; ficou de fora.")
                faltaram.append(ano)
                continue
            tabela = tabela[tabela["CODMUNRES"].fillna("").str.slice(0, 6) == cidade[1]].copy()
            tabela.insert(0, "ano_do_arquivo", ano)
            linhas = len(tabela)
            partes.append(tabela)
            output_fn(f"{ano}: {linhas} {o_que} de moradores de {cidade[0]}")
        if origem.exists():
            dados = json.loads(origem.read_text(encoding="utf-8"))
            dados.pop("saved_csv", None)
            origens.append(dados)
        anos_ok.append({"ano": ano, "arquivo": arquivo.name, "linhas": linhas})

    if not anos_ok:
        output_fn("Não consegui baixar nenhum ano desse período.")
        return None, []
    nome = f"datasus_{sistema}_{estado}_{primeiro}_{ultimo}"
    if cidade is None:
        tabela_final = pd.DataFrame(anos_ok)
    else:
        nome += "_" + re.sub(r"[^a-z0-9]+", "-", _sem_acento(cidade[0])).strip("-")
        tabela_final = pd.concat(partes, ignore_index=True)
    final = destino / f"{nome}.csv"
    tabela_final.to_csv(final, index=False, encoding="utf-8")
    final.with_name(f"{nome}.origem.json").write_text(json.dumps({
        "arquivo": final.name,
        "cidade": None if cidade is None else cidade[0],
        "anos_incluidos": [item["ano"] for item in anos_ok],
        "anos_que_faltaram": faltaram,
        "sha256": hashlib.sha256(final.read_bytes()).hexdigest(),
        "partes": origens,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    if faltaram:
        output_fn("Ficaram de fora os anos: " + ", ".join(map(str, faltaram)) + ".")
    if cidade is None:
        output_fn(f"Baixei um arquivo por ano. A lista deles é {final.name}.")
    else:
        output_fn(f"Juntei tudo em um arquivo: {final.name}")
    return str(final), extras


def _salvar_recorte(caminho_csv: str, linhas, cidade: str, codigo: str) -> str:
    """Grava um CSV só com as linhas da cidade, com o comprovante de origem.

    O arquivo completo continua onde está; o recorte ganha um nome próprio.
    """
    original = Path(caminho_csv)
    apelido = re.sub(r"[^a-z0-9]+", "-", _sem_acento(cidade)).strip("-")
    novo = original.with_name(f"{original.stem}_{apelido}.csv")
    linhas.to_csv(novo, index=False, encoding="utf-8")
    origem = original.with_name(f"{original.stem}.origem.json")
    comprovante = {
        "arquivo": novo.name,
        "recorte_de": original.name,
        "cidade": cidade,
        "codigo_municipio": codigo,
        "linhas": int(len(linhas)),
        "sha256": hashlib.sha256(novo.read_bytes()).hexdigest(),
        "origem_do_arquivo_completo": (
            json.loads(origem.read_text(encoding="utf-8")) if origem.exists() else None
        ),
    }
    novo.with_name(f"{novo.stem}.origem.json").write_text(
        json.dumps(comprovante, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    for texto in original.parent.glob(f"{original.stem}.entenda*.txt"):
        destino = novo.with_name(novo.stem + texto.name[len(original.stem):])
        destino.write_bytes(texto.read_bytes())
    return str(novo)


def _escolher_cidade(achadas, input_fn, output_fn):
    """Nomes repetidos em estados diferentes: a pessoa escolhe pelo número."""
    nomes = [str(nome) for nome in achadas["municipality_name"]]
    output_fn("Encontrei mais de uma cidade:")
    for numero, nome in enumerate(nomes, start=1):
        output_fn(f"{numero}. {nome}")
    while True:
        resposta = _comando(input_fn(
            "Qual delas? Escreva o número e aperte Enter (ou 'voltar'/'sair'): "
        ))
        if resposta in {"sair", "voltar"}:
            return resposta
        if resposta.isdigit() and 1 <= int(resposta) <= len(nomes):
            return achadas.iloc[[int(resposta) - 1]]
        output_fn(f"Escreva um número de 1 a {len(nomes)}.")


def _escolher_sugestao(achadas, input_fn, output_fn):
    """Cidades parecidas, numeradas. Devolve a linha escolhida, "voltar", "sair" ou o outro
    nome que a pessoa escreveu (em uma tupla)."""
    nomes = [str(nome) for nome in achadas["municipality_name"]]
    output_fn("Não achei esse nome. Você quis dizer:")
    for numero, nome in enumerate(nomes, start=1):
        output_fn(f"{numero}. {nome}")
    while True:
        resposta = input_fn(
            "Escreva o número, ou outro nome de cidade (ou 'voltar'/'sair'): ").strip()
        comando = _comando(resposta)
        if comando in {"sair", "voltar"}:
            return comando
        if comando.isdigit():
            if 1 <= int(comando) <= len(nomes):
                return achadas.iloc[[int(comando) - 1]]
        elif comando:
            return (resposta,)
        output_fn(f"Escreva um número de 1 a {len(nomes)} ou o nome de uma cidade.")


def _parecidas_na_lista(tabela, limpos, procurado: str):
    """Linhas de ``tabela`` com nome parecido; ``limpos`` são os nomes sem estado."""
    escolhidos = nomes_parecidos(list(limpos), procurado)
    ordem = {nome: i for i, nome in enumerate(escolhidos)}
    linhas = tabela[limpos.isin(escolhidos)]
    return linhas.iloc[limpos[linhas.index].map(ordem).argsort(kind="stable")].head(8)


LISTA_DE_CIDADES = "https://servicodados.ibge.gov.br/api/v1/localidades/municipios?view=nivelado"


def _ler_lista_de_cidades(dados: bytes) -> list[dict]:
    if dados[:2] == b"\x1f\x8b":  # o IBGE pode responder compactado
        dados = gzip.decompress(dados)
    itens = json.loads(dados.decode("utf-8"))
    if not isinstance(itens, list) or not itens:
        raise ValueError("lista de cidades vazia")
    return [{
        "municipality_code": str(item["municipio-id"]),
        "municipality_name": f"{item['municipio-nome']} - {item['UF-sigla']}",
    } for item in itens]


PALAVRAS_BRASIL = {"1", "brasil", "brasil inteiro", "o brasil", "o brasil inteiro", "todo o brasil", "pais inteiro", "tudo"}


def _perguntar_brasil_ou_cidade(pasta, input_fn, output_fn, http_get):
    """Devolve (nome, código), None para o Brasil inteiro, "voltar" ou "sair"."""
    while True:
        resposta = input_fn(
            "O que você quer baixar? Escreva 1 para o Brasil inteiro ou 2 para uma cidade, "
            "e aperte Enter: "
        )
        escolha = _comando(_numero(resposta))  # "um", "1." e "opção 2" também valem
        if escolha in {"sair", "voltar"}:
            return escolha
        if escolha in PALAVRAS_NAO:
            return "voltar"
        if escolha in PALAVRAS_BRASIL:
            return None
        if not escolha or escolha in {"ajuda", "?"} or "nao sei" in escolha:
            output_fn("1 traz todas as cidades do país em um arquivo. 2 traz só a cidade que "
                      "você disser. Escreva 1 ou 2.")
            continue
        # quem já escreve o nome da cidade aqui não precisa escrever de novo
        nome = None if escolha in {"2", "cidade", "uma cidade"} else resposta
        cidade = _perguntar_cidade(pasta, input_fn, output_fn, http_get, nome)
        if cidade != "voltar":
            return cidade


def _perguntar_cidade(pasta, input_fn, output_fn, http_get, primeira=None):
    """Antes de baixar. Devolve (nome, código), None para o Brasil, "voltar" ou "sair".

    Só a lista de nomes e códigos é consultada aqui; os dados vêm depois, da cidade escolhida.
    """
    import pandas as pd

    lista = None
    while True:
        resposta, primeira = (primeira, None) if primeira is not None else (input_fn(
            "Qual cidade? Escreva o nome dela (exemplo: Campinas) e aperte Enter "
            "(ou 'voltar'/'sair'): "
        ), None)
        procurado = _comando(resposta)
        if procurado in {"sair", "voltar"}:
            return procurado
        if procurado in PALAVRAS_BRASIL - {"1"}:
            return None
        if procurado in {""} | PALAVRAS_NAO:
            return "voltar"
        if procurado == "ajuda":
            output_fn("Escreva o nome de uma cidade, como Rio Claro, ou 'voltar' para continuar.")
            continue
        procurado = _consulta_cidade(procurado)
        if not procurado:
            output_fn("Escreva somente o nome da cidade, por exemplo: Campinas.")
            continue
        if lista is None:
            try:
                buscar = http_get or _http_get
                guardado = DataStore(Path(pasta) / ".indicia-cache").get(
                    "ibge_localidades", url=LISTA_DE_CIDADES, params={},
                    fetcher=lambda: buscar(LISTA_DE_CIDADES, 90), validar=_ler_lista_de_cidades,
                )
                lista = pd.DataFrame(_ler_lista_de_cidades(guardado.path.read_bytes()))
            except Exception:
                output_fn("Não consegui buscar os nomes das cidades no IBGE agora. Tente o nome "
                          "de novo, ou escreva brasil para baixar o país inteiro.")
                continue
        completos = lista["municipality_name"].map(_sem_acento)
        cidades = completos.str.replace(r"\s+-\s+[a-z]{2}$", "", regex=True)
        if e_assunto(resposta) and not (cidades == procurado).any():
            output_fn(explicar_assunto(resposta))
            continue
        achadas = lista[_achar_cidades(cidades, completos, procurado)]
        if achadas.empty:
            parecidas = _parecidas_na_lista(lista, cidades, procurado)
            if parecidas.empty:
                output_fn("Não achei essa cidade. Confira se o nome está escrito certo.")
                continue
            achadas = _escolher_sugestao(parecidas, input_fn, output_fn)
            if isinstance(achadas, tuple):
                primeira = achadas[0]
                continue
            if isinstance(achadas, str):
                return achadas
        if len(achadas) > 15:
            output_fn("Há muitas cidades com esse pedaço de nome. Escreva o nome inteiro.")
            continue
        if len(achadas) > 1:
            achadas = _escolher_cidade(achadas, input_fn, output_fn)
            if isinstance(achadas, str):
                if achadas == "sair":
                    return "sair"
                continue
        linha = achadas.iloc[0]
        output_fn(f"Cidade escolhida: {linha['municipality_name']}.")
        return str(linha["municipality_name"]), str(linha["municipality_code"])


def _baixar_cidade(dataset_id: str, cidade, anos, pasta, output_fn, http_get):
    """Pede ao IBGE somente a cidade escolhida. Devolve (recibo, já existia, erro)."""
    nome, codigo = cidade
    apelido = re.sub(r"[^a-z0-9]+", "-", _sem_acento(nome)).strip("-")

    def pedido(tabela, variavel, ano, coluna):
        return ["baixar", "ibge", "--tabela", tabela, "--variavel", variavel,
                "--periodo", str(ano), "--coluna", coluna, "--territorio", codigo]

    if dataset_id == "ibge_sidra_population_2022":
        partes = [("2022", pedido("4709", "93", 2022, "populacao"))]
        return _baixar_anos(partes, pasta, f"ibge_populacao_2022_{apelido}", output_fn, http_get)
    if dataset_id == "ibge_sidra_gdp_2022":
        primeiro, ultimo = anos
        faixa = str(primeiro) if primeiro == ultimo else f"{primeiro}_{ultimo}"
        partes = [(str(ano), pedido("5938", "37", ano, "pib"))
                  for ano in range(primeiro, ultimo + 1)]
        return _baixar_anos(partes, pasta, f"ibge_pib_{apelido}_{faixa}", output_fn, http_get)

    destino = Path(pasta)
    destino.mkdir(parents=True, exist_ok=True)
    final = destino / f"ibge_populacao_pib_2022_{apelido}.csv"
    comprovante = final.with_name(f"{final.stem}.origem.json")
    if final.exists() and comprovante.exists():
        return {"csv": str(final.resolve()), "provenance": str(comprovante.resolve())}, True, None
    with tempfile.TemporaryDirectory() as temporaria:
        recibos = []
        for tabela, variavel, coluna in (("4709", "93", "populacao"), ("5938", "37", "pib")):
            recibo, _, erro = _baixar(
                [*pedido(tabela, variavel, 2022, coluna), "--pasta", str(Path(temporaria) / coluna)],
                http_get,
            )
            if erro:
                return None, False, erro
            recibos.append(recibo)
        junto = build_city_population_gdp_2022(
            recibos[0]["csv"], recibos[1]["csv"], Path(temporaria) / "junto"
        )
        final.write_bytes(Path(junto["csv"]).read_bytes())
        dados = json.loads(Path(junto["provenance"]).read_text(encoding="utf-8"))
        dados.pop("saved_csv", None)
        comprovante.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"csv": str(final.resolve()), "provenance": str(comprovante.resolve()),
            "rows": junto["rows"]}, False, None


def _mostrar_valores(caminho_csv: str, output_fn) -> None:
    """Escreve na tela os números da cidade baixada."""
    import pandas as pd

    tabela = pd.read_csv(caminho_csv, dtype={"municipality_code": str})

    def formatar(valor, casas=0):
        if pd.isna(valor):
            return "sem dado"
        return f"{float(valor):,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")

    for _, linha in tabela.iterrows():
        if "populacao" in tabela.columns and "pib" in tabela.columns:
            output_fn(
                f"{linha['municipality_name']}: população {formatar(linha.get('populacao'))} moradores; "
                f"PIB {formatar(linha.get('pib'), 1)} mil reais; "
                f"PIB por pessoa {formatar(linha.get('pib_por_pessoa_reais'), 2)} reais."
            )
        else:
            coluna = next(c for c in UNIDADES_CIDADE if c in tabela.columns)
            quando = f" em {int(linha['reference_year'])}" if len(tabela) > 1 else ""
            output_fn(f"{linha['municipality_name']}{quando}: "
                      f"{formatar(linha[coluna])} {UNIDADES_CIDADE[coluna]}")


def _listar_opcoes(records, output_fn: Callable[[str], None], tema: str) -> None:
    output_fn(f"\nOpções em {tema}:")
    for number, record in enumerate(records, start=1):
        output_fn(f"{number}. {NOMES_SIMPLES.get(record.dataset_id, record.name)}")


def _exibir_resultados(records, output_fn: Callable[[str], None], titulo: str) -> None:
    output_fn(f"\nResultados {titulo}:")
    for number, record in enumerate(records, start=1):
        output_fn(f"{number}. {record.name} — fonte: {record.institution}")


def _fonte_municipal(record, destino: Path, input_fn, output_fn, http_get, entregar) -> str | None:
    """Pergunta o mínimo, confirma e baixa uma das fontes por município."""
    respostas: dict[str, str] = {}
    for nome, texto, padrao in PERGUNTAS_DA_FONTE[record.source]:
        dica = f" (Enter: {padrao})" if padrao else ""
        while True:
            resposta = input_fn(f"{texto}{dica}. Ou 'voltar'/'sair': ").strip()
            if _comando(resposta) == "sair":
                output_fn("Assistente encerrado.")
                return "sair"
            if _comando(resposta) == "voltar":
                return None
            resposta = resposta or padrao
            if resposta or nome == "por":
                break
            output_fn("Preciso de uma resposta para continuar.")
        respostas[nome] = resposta
    try:
        fonte, pedido = montar_pedido(record.source, respostas)
    except (DataValidationError, ValueError) as exc:
        output_fn(str(exc))
        return None
    confirmacao = _confirmar(input_fn, output_fn,
                             "Posso baixar? Escreva s (sim) ou n (não) (ou 'voltar'/'sair'): ")
    if confirmacao != "sim":
        return "sair" if confirmacao == "sair" else None
    output_fn("Baixando... pode demorar vários minutos. Não feche esta janela.")
    try:
        receipt = acquire_dataset(fonte, destino, http_get=http_get, avisar=output_fn, **pedido)
    except (DataValidationError, AcquisitionError, OSError, ValueError) as exc:
        output_fn(str(exc))
        output_fn(AJUDA_ERRO)
        return None
    output_fn(f"Arquivo salvo em: {receipt['csv']}")
    output_fn(f"Linhas: {receipt['rows']}")
    output_fn(f"Comprovante de onde os dados vieram: {receipt['provenance']}")
    if entregar is not None:
        _levar_para_o_computador(receipt["csv"], entregar, output_fn)
    output_fn("\nPronto. Quer mais alguma coisa? Escolha de novo ou escreva sair.")
    return None


def _confirmar(input_fn, output_fn, prompt: str) -> str:
    while True:
        answer = _comando(input_fn(prompt))
        primeira = re.split(r"[\s,.;!]+", answer)[0]
        if primeira in PALAVRAS_SIM | PALAVRAS_NAO:
            answer = primeira
        if answer in PALAVRAS_SIM:
            return "sim"
        if answer in PALAVRAS_NAO:
            output_fn("Download cancelado.")
            return "nao"
        if answer == "voltar":
            return "voltar"
        if answer == "sair":
            output_fn("Assistente encerrado.")
            return "sair"
        output_fn(
            "Resposta inválida. Para baixar, escreva s ou sim; para cancelar, "
            "escreva n ou não. Exemplo: sim."
        )


def _perguntar_entenda_sim(input_fn, output_fn) -> str:
    """Interpreta respostas afirmativas, negativas, dúvidas e comandos sem ambiguidade."""
    while True:
        raw = input_fn(
            "Quer que eu explique esta planilha? Escreva s (sim) ou n (não): "
        )
        resposta = _sem_acento(raw).strip().casefold()
        resposta = re.sub(r"[.!]+$", "", resposta).strip()
        palavras = re.findall(r"[a-z]+", resposta)

        if not resposta:
            output_fn("Não recebi uma resposta. S significa sim; n significa não. Pode responder de novo.")
            continue
        if resposta == "sair":
            return "sair"
        if resposta == "voltar":
            return "voltar"
        if "nao" in palavras and "sei" in palavras:
            output_fn("Se escrever s, eu explico as colunas na tela e salvo um TXT. Se escrever n, pulo a explicação e continuo para a contagem por cidade.")
            continue
        if "?" in raw or resposta.startswith(("o que", "que e", "como assim", "qual")):
            output_fn("Posso explicar a planilha. Responda s para ver a explicação ou n para pular.")
            continue
        if "sim" in palavras:
            return "sim"
        if "sair" in palavras and "nao" not in palavras:
            return "sair"
        if resposta in {"s", "pode ser", "claro", "quero", "quero sim", "isso mesmo"}:
            return "sim"
        if resposta in {"n", "nao", "agora nao", "nao quero", "prefiro nao", "depois"}:
            return "nao"
        if "nao" in palavras:
            return "nao"
        if "quero" in palavras and "nao" not in palavras:
            return "sim"
        output_fn("Não entendi. Escreva s para explicar ou n para pular. Se não souber, escreva 'não sei' e eu explico a diferença.")


def _pedir_parametros_datasus(dataset: str, input_fn, output_fn, destino: Path):
    while True:
        uf = input_fn(
            "De qual estado? Escreva as 2 letras ou o nome, por exemplo SP ou São Paulo "
            "(ou 'voltar'/'sair'): "
        ).strip()
        if _comando(uf) in {"sair", "voltar"}:
            return _comando(uf)
        try:
            state, _ = validate_request(dataset, _sigla_do_estado(uf), 2000)
        except Exception as exc:
            output_fn(str(exc))
            output_fn("Estes dados são por estado. A cidade eu pergunto depois de baixar. "
                      "Escreva um destes:")
            output_fn(", ".join(f"{sigla} {nome}" for sigla, nome in ESTADOS.items()))
            continue
        break

    while True:
        raw_year = input_fn(
            "De qual ano? Escreva um ano (2021) ou dois para pegar o período inteiro "
            "(2008 2024). Os anos mais recentes podem ainda não estar publicados "
            "(ou 'voltar'/'sair'): "
        ).strip()
        if _comando(raw_year) in {"sair", "voltar"}:
            return _comando(raw_year)
        anos = sorted({int(a) for a in re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", raw_year)})
        if len(anos) > 1:
            try:
                for ano in (anos[0], anos[-1]):
                    validate_request(dataset, state, ano)
            except Exception as exc:
                output_fn(str(exc))
                continue
            return state, (anos[0], anos[-1]), destino
        ano_extraido = _ano_da_resposta(raw_year)
        raw_year = ano_extraido or re.sub(r"(?i)^ano\s+|[.\s]", "", raw_year)
        try:
            if not raw_year.isdigit():
                raise ValueError("Não encontrei o ano. Escreva os 4 números, por exemplo 2021.")
            _, year = validate_request(dataset, state, int(raw_year))
        except Exception as exc:
            output_fn(str(exc))
            continue
        return state, year, destino


LARGURA_DA_TELA = 90


def _quebrar_linhas(texto: str) -> str:
    """Quebra textos compridos para ninguém precisar rolar a tela para o lado."""
    return "\n".join(
        textwrap.fill(linha, LARGURA_DA_TELA, break_long_words=False, break_on_hyphens=False)
        for linha in texto.split("\n")
    )


def _entregar_no_colab(arquivos: list[Path]) -> None:
    """Junta os arquivos em um ZIP e pede ao Colab que o envie ao navegador."""
    from zipfile import ZIP_DEFLATED, ZipFile

    from google.colab import files

    pacote = arquivos[0].with_name(f"{arquivos[0].stem}.zip")
    with ZipFile(pacote, "w", compression=ZIP_DEFLATED) as zip_:
        for arquivo in arquivos:
            zip_.write(arquivo, arcname=arquivo.name)
    files.download(str(pacote))


def assistente(
    *,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
    pasta: str | Path | None = None,
    http_get: Callable | None = None,
    entregar: Callable[[list[Path]], None] | None = None,
    enviar: Callable[[], str | None] | None = None,
) -> None:
    """Pesquisa no catálogo e executa downloads após confirmação explícita.

    ``entregar`` leva os arquivos ao computador da pessoa. No Google Colab é
    escolhido automaticamente; fora dele os arquivos já ficam no computador.
    """
    if entregar is None and "google.colab" in sys.modules:
        entregar = _entregar_no_colab
    if enviar is None and "google.colab" in sys.modules:
        enviar = _enviar_do_computador
    if output_fn is print:
        def output_fn(texto: str) -> None:
            print(_quebrar_linhas(texto))
    if input_fn is input:
        def input_fn(pergunta: str) -> str:
            return input(_quebrar_linhas(pergunta.rstrip()) + " ")
    output_fn("Assistente INDICIA — descubra e baixe dados públicos.")
    catalog = default_catalog()
    themes = group_catalog_by_theme(catalog)
    por_municipio = [r for r in catalog if r.theme == POR_MUNICIPIO]

    while True:
        output_fn("\nTemas disponíveis:")
        available_themes = list(themes)
        for number, theme in enumerate(available_themes, start=1):
            output_fn(f"{number}. {theme}")
        output_fn("Já tem um arquivo? Escreva: arquivo. Para juntar dois: juntar. Para ver o que mudou: comparar. Para um estudo: investigar. Para dados de saúde e população de cada cidade, ano a ano: cidades. Para saber tudo de uma cidade: retrato. Para achar cidades parecidas: parecidas. Para montar uma tabela com vários arquivos: grade, e depois pacote")

        selected_record = None
        while selected_record is None:
            theme_choice = input_fn(
                "Sobre qual assunto? Escreva 1, 2 ou 3 e aperte Enter. Para procurar, "
                "escreva uma palavra, como inflação (ou 'sair'): "
            ).strip()
            if _comando(theme_choice) == "sair":
                output_fn("Assistente encerrado.")
                return
            if _pedido_em_frase(_comando(theme_choice)) in PEDIDOS_DE_ARQUIVO:
                if _entender_arquivo(input_fn, output_fn, entregar, enviar) == "sair":
                    output_fn("Assistente encerrado.")
                    return
                break
            if _pedido_em_frase(_comando(theme_choice)) in PEDIDOS_DE_JUNCAO:
                if _juntar_arquivos(input_fn, output_fn, entregar, enviar) == "sair":
                    output_fn("Assistente encerrado.")
                    return
                break
            if _pedido_em_frase(_comando(theme_choice)) in PEDIDOS_DE_COMPARACAO:
                if _comparar_arquivos(input_fn, output_fn, entregar, enviar) == "sair":
                    output_fn("Assistente encerrado.")
                    return
                break
            if _pedido_em_frase(_comando(theme_choice)) in PEDIDOS_DE_ESTUDO:
                if _investigar(input_fn, output_fn, entregar, enviar) == "sair":
                    output_fn("Assistente encerrado.")
                    return
                break
            feito = _telas_de_cidade(
                _pedido_em_frase(_comando(theme_choice)), input_fn, output_fn, entregar, enviar,
                Path(pasta).expanduser() if pasta is not None else Path("./dados"), http_get)
            if feito == "sair":
                output_fn("Assistente encerrado.")
                return
            if feito:
                break
            if _comando(theme_choice) in PEDIDOS_POR_CIDADE:
                _listar_opcoes(por_municipio, output_fn, "dados por município")
                selected_record = _selecionar_resultado(por_municipio, input_fn, output_fn)
                if selected_record == "sair":
                    return
                if selected_record is None:
                    break
                continue
            if _comando(theme_choice) in {"ajuda", "voltar"}:
                output_fn("Escreva 1 para Saúde (mortes e nascimentos), 2 para População "
                          "(moradores) ou 3 para Economia (PIB, juros, preços).")
                continue
            for number, theme in enumerate(available_themes, start=1):
                if _sem_acento(theme) == _comando(theme_choice):
                    theme_choice = str(number)

            theme_choice = _numero(theme_choice)

            if theme_choice.isdigit():
                if not 1 <= int(theme_choice) <= len(available_themes):
                    output_fn("Opção inválida. Informe um dos números dos temas ou um termo de busca.")
                    continue
                theme = available_themes[int(theme_choice) - 1]

                while True:
                    _listar_opcoes(themes[theme], output_fn, theme)
                    query = input_fn(
                        "Qual você quer? Escreva o número da opção ou uma palavra do nome, "
                        "por exemplo mortes, população ou Selic (ou 'voltar'/'sair'): "
                    ).strip()
                    if _comando(query) == "sair":
                        output_fn("Assistente encerrado.")
                        return
                    if _comando(query) == "voltar":
                        break
                    if set(re.findall(r"[a-z]+", _sem_acento(query))) & PEDIDOS_FORA_ESCOPO:
                        output_fn(
                            "Ainda não consulto dados por bairro nem faço previsões ou "
                            "identificação de pessoas. Posso ajudar com dados agregados "
                            "por município. Exemplo: mortes em Rio Claro em 2021."
                        )
                        continue
                    if not query or _comando(query) == "ajuda":
                        output_fn("Digite o número de uma das opções, por exemplo 1, ou uma palavra como mortes.")
                        continue
                    query = _numero(query)
                    if query.isdigit():
                        if not 1 <= int(query) <= len(themes[theme]):
                            output_fn("Não existe essa opção. Digite um dos números da lista.")
                            continue
                        selected_record = themes[theme][int(query) - 1]
                        break
                    results = _procurar(themes[theme], query) or _procurar(catalog, query)
                    if not results:
                        output_fn("Nenhum resultado encontrado. Escreva o número de uma das "
                                  "opções da lista, ou 'voltar' para trocar de assunto.")
                        continue
                    if aviso_da_busca(query):
                        output_fn(aviso_da_busca(query))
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
                if len(theme_choice) < 2 or _comando(theme_choice) in PALAVRAS_SIM | PALAVRAS_NAO:
                    output_fn("Aqui é para escolher o tema. Digite 1, 2 ou 3 (ou 'sair').")
                    continue
                if set(re.findall(r"[a-z]+", _sem_acento(theme_choice))) & PEDIDOS_FORA_ESCOPO:
                    output_fn(
                        "Ainda não consulto dados por bairro nem faço previsões ou "
                        "identificação de pessoas. Posso ajudar com dados agregados "
                        "por município. Exemplo: mortes em Rio Claro em 2021."
                    )
                    continue
                results = _procurar(catalog, theme_choice)
                if not results:
                    output_fn(
                        f"Nenhum resultado encontrado para '{theme_choice}' no catálogo inteiro. "
                        "Se é o nome de uma cidade, escolha antes o assunto: 1 para mortes "
                        "e nascimentos, 2 para moradores, 3 para PIB. A cidade eu pergunto depois. "
                        "Se é uma doença, como dengue ou câncer, escolha 1 e depois mortes: "
                        "a causa de cada morte vem dentro do arquivo."
                    )
                    continue
                if aviso_da_busca(theme_choice):
                    output_fn(aviso_da_busca(theme_choice))
                _exibir_resultados(results, output_fn, "no catálogo inteiro")
                selected_record = _selecionar_resultado(results, input_fn, output_fn)
                if selected_record == "sair":
                    return

        if selected_record is None:
            continue

        record = selected_record
        if not record.source and record.dataset_id != "ibge_sidra_population_gdp_2022":
            output_fn(
                "Esta opção ainda não baixa arquivo. "
                f"Consulte o site oficial: {record.official_url}"
            )
            continue

        output_fn("\n" + "\n".join(linhas_da_ficha(record)))
        if record.source in PERGUNTAS_DA_FONTE:
            destino = Path(pasta).expanduser() if pasta is not None else Path("./dados")
            if _fonte_municipal(record, destino, input_fn, output_fn, http_get, entregar) == "sair":
                return
            continue
        if record.dataset_id in TABELAS_POR_CIDADE:
            output_fn(
                "\nVocê escolhe: o Brasil inteiro ou só uma cidade. Não precisa de código."
            )

        arguments = ["baixar", *record.source.split()]
        if record.dataset_id == "ibge_sidra_population_gdp_2022":
            destination = Path(pasta).expanduser() if pasta is not None else Path("./dados")
            arguments = ["baixar", "ibge", "--pasta", str(destination)]
        for parameter, value in record.parameters:
            arguments.extend([f"--{parameter}", str(value)])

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
            output_fn(f"Estado escolhido: {ESTADOS[state]} ({state}). Se estiver errado, escreva voltar.")
            pasta_na_tela = "" if entregar is not None else f" | Pasta: {destination.resolve()}"
            periodo_dos_dados = year if isinstance(year, int) else " até ".join(map(str, year))
            output_fn(f"Sistema: {dataset.upper()} | Estado: {state} | Ano: {periodo_dos_dados}{pasta_na_tela}")
        elif pasta is not None:
            option = "--pasta" if "--pasta" in arguments else "--output"
            if option in arguments:
                index = arguments.index(option)
                arguments[index + 1] = str(Path(pasta).expanduser())

        cidade = None
        o_que_baixar = ""
        if record.dataset_id in TABELAS_POR_CIDADE:
            pasta_da_cidade = Path(pasta).expanduser() if pasta is not None else Path("./dados")
            cidade = _perguntar_brasil_ou_cidade(pasta_da_cidade, input_fn, output_fn, http_get)
            if cidade == "sair":
                output_fn("Assistente encerrado.")
                return
            if cidade == "voltar":
                output_fn("Voltando à seleção do catálogo.")
                continue
            o_que_baixar = " os dados do Brasil inteiro" if cidade is None else f" os dados de {cidade[0]}"

        confirmation = _confirmar(
            input_fn, output_fn,
            f"Posso baixar{o_que_baixar}? Escreva a letra s (sim) ou n (não) e aperte Enter "
            "(ou 'voltar'/'sair'): ",
        )
        if confirmation == "sair":
            return
        if confirmation == "voltar":
            output_fn("Voltando à seleção do catálogo.")
            continue
        if confirmation == "nao":
            continue

        anos = None
        if record.dataset_id in ANOS_PARA_ESCOLHER:
            anos = _perguntar_anos(record.dataset_id, input_fn, output_fn,
                                   _faixa_de_anos(record.dataset_id, http_get))
            if anos == "sair":
                output_fn("Assistente encerrado.")
                return
            if anos == "voltar":
                output_fn("Voltando à seleção do catálogo.")
                continue
            periodo = str(anos[0]) if anos[0] == anos[1] else f"{anos[0]} até {anos[1]}"
            output_fn(f"Anos escolhidos: {periodo}.")

        guardar = None
        if entregar is not None:
            guardar = _perguntar_destino(input_fn, output_fn)
            if guardar == "sair":
                output_fn("Assistente encerrado.")
                return
            if guardar == "voltar":
                output_fn("Voltando à seleção do catálogo.")
                continue

        if arguments[:2] == ["baixar", "datasus"] and isinstance(year, tuple):
            cidade = _cidade_do_estado(
                state, destination, input_fn, output_fn, http_get
            )
            if cidade == "sair":
                output_fn("Assistente encerrado.")
                return
            if cidade == "voltar":
                output_fn("Voltando à seleção do catálogo.")
                continue
            output_fn("Baixando... vários anos demoram. Não feche esta janela.")
            try:
                principal, extras = _baixar_saude_periodo(
                    dataset, state, *year, destination, cidade, output_fn, http_get
                )
            except Exception as exc:
                output_fn(str(exc) or exc.__class__.__name__)
                output_fn(AJUDA_ERRO)
                continue
            if principal is None:
                output_fn(AJUDA_ERRO)
                continue
            if guardar == "computador":
                _levar_para_o_computador(principal, entregar, output_fn, extras)
                return
            if guardar == "nuvem":
                output_fn("Para levar ao computador depois, aperte o ▶ do passo 3.")
            elif entregar is None:
                output_fn(f"Os arquivos estão em: {destination.resolve()}")
            output_fn("\nPronto. Quer mais alguma coisa? Escolha de novo ou escreva sair.")
            continue

        output_fn("Baixando... pode demorar alguns minutos. Não feche esta janela.")
        try:
            if cidade is not None:
                receipt, ja_existia, erro = _baixar_cidade(
                    record.dataset_id, cidade, anos, pasta_da_cidade, output_fn, http_get
                )
                if erro:
                    output_fn(erro)
                    output_fn(AJUDA_ERRO)
                    continue
                receipt.setdefault("rows", len(ler_como_texto(Path(receipt["csv"]))))
                receipt.setdefault("provenance", str(Path(receipt["csv"]).with_suffix(".origem.json")))
            elif record.dataset_id == "ibge_sidra_population_gdp_2022":
                population_args = [
                    "baixar", "ibge", "--tabela", "4709", "--variavel", "93",
                    "--periodo", "2022", "--coluna", "populacao", "--pasta", str(destination),
                ]
                gdp_args = [
                    "baixar", "ibge", "--tabela", "5938", "--variavel", "37",
                    "--periodo", "2022", "--coluna", "pib", "--pasta", str(destination),
                ]
                population_receipt, _, error = _baixar(population_args, http_get)
                if error:
                    output_fn(error)
                    output_fn(AJUDA_ERRO)
                    continue
                gdp_receipt, _, error = _baixar(gdp_args, http_get)
                if error:
                    output_fn(error)
                    output_fn(AJUDA_ERRO)
                    continue
                receipt = build_city_population_gdp_2022(
                    population_receipt["csv"], gdp_receipt["csv"], destination
                )
                ja_existia = receipt.get("already_exists", False)
                unmatched = receipt.get("unmatched_municipalities", {})
                output_fn(
                    f"Municípios sem par: {unmatched.get('total_sem_par', 0)} "
                    f"(sem PIB: {unmatched.get('sem_pib', 0)}; "
                    f"sem população: {unmatched.get('sem_populacao', 0)})."
                )
            else:
                if anos is not None:
                    pasta_final = Path(pasta).expanduser() if pasta is not None else Path("./dados")
                    primeiro, ultimo = anos
                    faixa = str(primeiro) if primeiro == ultimo else f"{primeiro}_{ultimo}"
                    if record.dataset_id == "ibge_sidra_gdp_2022":
                        partes = [(str(ano), [
                            "baixar", "ibge", "--tabela", "5938", "--variavel", "37",
                            "--periodo", str(ano), "--coluna", "pib",
                        ]) for ano in range(primeiro, ultimo + 1)]
                        nome_final = f"ibge_pib_cidades_{faixa}"
                    else:
                        fim = min(date(ultimo, 12, 31), date.today()).strftime("%d/%m/%Y")
                        partes = [("a Selic", [
                            "baixar", "bcb", "--codigo", "4390",
                            "--inicio", f"01/01/{primeiro}", "--fim", fim,
                        ])]
                        nome_final = f"selic_mensal_{faixa}"
                    receipt, ja_existia, erro = _baixar_anos(
                        partes, pasta_final, nome_final, output_fn, http_get
                    )
                    if receipt is not None and "rows" not in receipt:
                        receipt["rows"] = len(ler_como_texto(Path(receipt["csv"])))
                else:
                    receipt, ja_existia, erro = _baixar(arguments, http_get)
                if erro:
                    output_fn(erro)
                    output_fn(AJUDA_ERRO)
                    continue
            if entregar is not None:
                nome = Path(receipt["csv"]).name
                if ja_existia:
                    output_fn(f"Você já tinha baixado este arquivo: {nome}")
                else:
                    quantas = "1 linha" if receipt["rows"] == 1 else f"{receipt['rows']} linhas"
                    output_fn(f"Deu certo: {nome} ({quantas}).")
                    _resumir_download(receipt["csv"], lambda _caminho: None)
                output_fn(
                    "Ele vai para a pasta Downloads do seu computador assim que as perguntas "
                    "abaixo terminarem." if guardar == "computador" else
                    "Ele ficou na nuvem do Google, como você pediu."
                )
            elif ja_existia:
                output_fn(f"Você já tinha baixado este arquivo: {receipt['csv']}")
            else:
                output_fn(f"Arquivo salvo em: {receipt['csv']}")
                output_fn(f"Linhas: {receipt['rows']}")
                output_fn(f"Comprovante de onde os dados vieram: {receipt['provenance']}")
                _resumir_download(receipt["csv"], output_fn)
                output_fn("O arquivo .csv é a sua tabela. Ele está no caminho mostrado acima.")
            if arguments[:2] == ["baixar", "datasus"] and dataset == "sim":
                resposta_entenda = _perguntar_entenda_sim(input_fn, output_fn)
                if resposta_entenda in {"sair", "voltar"}:
                    depois = resposta_entenda
                else:
                    if resposta_entenda == "sim":
                        try:
                            explicacao = explain_sim_csv(receipt["csv"])
                            for mensagem in explicacao["screen"]:
                                output_fn(mensagem)
                            output_fn(
                                "A explicação completa vai junto com o arquivo." if entregar is not None
                                else f"Explicação completa salva em texto: {explicacao['report']}"
                            )
                        except Exception as exc:
                            output_fn(
                                "Não consegui explicar esta planilha agora "
                                f"({exc}). Vou continuar para a contagem por cidade."
                            )
                    depois = _contar_na_cidade(
                        receipt["csv"], dataset, state, year, destination,
                        input_fn, output_fn, http_get,
                    )
            elif arguments[:2] == ["baixar", "datasus"]:
                depois = _contar_na_cidade(
                    receipt["csv"], dataset, state, year, destination,
                    input_fn, output_fn, http_get,
                )
            elif cidade is not None:
                _mostrar_valores(receipt["csv"], output_fn)
                depois = None
            else:
                depois = None
            # "depois" é o arquivo da cidade, quando a pessoa pediu um
            escolhido = receipt["csv"]
            if depois not in {None, "sair", "voltar"}:
                escolhido = depois
                if entregar is None:
                    output_fn(f"Ele está em: {escolhido}")
            if guardar == "computador":
                _levar_para_o_computador(escolhido, entregar, output_fn)
                return
            if guardar == "nuvem":
                output_fn("Para levar ao computador depois, aperte o ▶ do passo 3.")
            if depois == "sair":
                output_fn("Assistente encerrado.")
                return
            output_fn("\nPronto. Quer mais alguma coisa? Escolha de novo ou escreva sair.")
        except Exception as exc:
            output_fn(str(exc) or exc.__class__.__name__)
            output_fn(AJUDA_ERRO)


def _pedido_em_frase(resposta: str) -> str:
    """Entende "tenho um excel" ou "quero juntar as planilhas" como a palavra do menu."""
    for atalho, raizes in (("juntar", r"juntar?|junte|juncao"),
                           ("comparar", r"compara[r]?|compare"),
                           ("investigar", r"investigar?"),
                           ("arquivo", r"arquivos?|planilhas?|excel|csv|xlsx")):
        if re.search(rf"\b(?:{raizes})\b", resposta):
            return atalho
    return resposta


PEDIDOS_DE_ARQUIVO = {
    "arquivo", "tenho um arquivo", "tenho arquivo", "meu arquivo", "ja tenho um arquivo",
    "tenho uma planilha", "minha planilha", "tenho um csv",
}


def _enviar_do_computador() -> str | None:
    """No Colab, abre a janela de escolha e devolve o caminho do arquivo enviado."""
    from google.colab import files

    enviados = files.upload()
    return next(iter(enviados), None)


def _caminho_digitado(resposta: str) -> str:
    """Aceita o caminho colado entre aspas, como o Windows copia."""
    return resposta.strip().strip("\"'").strip()


def _entender_arquivo(input_fn, output_fn, entregar, enviar) -> str | None:
    """Fluxo "tenho um arquivo". Devolve "sair" ou None (volta ao menu)."""
    output_fn("Vou olhar o arquivo sem alterar nada e sem mostrar as linhas dele.")
    while True:
        if enviar is not None:
            resposta = _comando(input_fn(
                "Aperte Enter para escolher o arquivo no seu computador (ou 'voltar'/'sair'): "))
            if resposta in {"sair", "voltar"} | PALAVRAS_NAO:
                return "sair" if resposta == "sair" else None
            try:
                caminho = enviar()
            except Exception:
                output_fn("O envio não funcionou. Tente de novo ou escreva voltar.")
                continue
            if not caminho:
                output_fn("Nenhum arquivo foi escolhido.")
                continue
        else:
            bruto = input_fn(
                "Onde está o arquivo? Cole o caminho completo, por exemplo "
                "C:\\dados\\planilha.csv (ou 'voltar'/'sair'): ")
            resposta = _comando(bruto)
            if resposta in {"sair", "voltar"} | PALAVRAS_NAO:
                return "sair" if resposta == "sair" else None
            if resposta == "ajuda" or not bruto.strip():
                output_fn("No Windows, clique no arquivo com o botão direito, escolha "
                          "\"Copiar como caminho\" e cole aqui. Ou escreva voltar.")
                continue
            caminho = _caminho_digitado(bruto)
        try:
            resultado = salvar_perfil(caminho)
        except (DataValidationError, OSError, ValueError) as exc:
            output_fn(str(exc))
            output_fn("Confira o arquivo e tente outro, ou escreva voltar.")
            continue
        for linha in resultado["tela"]:
            output_fn(linha)
        output_fn(f"Detalhes salvos em: {resultado['relatorio']}")
        if entregar is not None:
            try:
                entregar([Path(resultado["relatorio"])])
                output_fn("O navegador vai baixar um .zip com os detalhes.")
            except Exception:
                output_fn("Não consegui enviar o relatório; ele está no caminho acima.")
        return None


PEDIDOS_DE_JUNCAO = {"juntar", "juntar arquivos", "quero juntar", "juntar dois arquivos"}


def _pedir_arquivo(qual: str, input_fn, output_fn, enviar):
    """Devolve (caminho, tabela), ou "sair"/None quando a pessoa desiste."""
    while True:
        if enviar is not None:
            resposta = _comando(input_fn(
                f"Aperte Enter para escolher o {qual} arquivo (ou 'voltar'/'sair'): "))
        else:
            bruto = input_fn(f"Cole o caminho do {qual} arquivo (ou 'voltar'/'sair'): ")
            resposta = _comando(bruto)
        if resposta == "sair":
            return "sair"
        if resposta == "voltar" or resposta in PALAVRAS_NAO:
            return None
        try:
            if enviar is not None:
                caminho = enviar()
                if not caminho:
                    output_fn("Nenhum arquivo foi escolhido.")
                    continue
            else:
                if resposta == "ajuda" or not bruto.strip():
                    output_fn("Clique no arquivo com o botão direito, escolha \"Copiar como "
                              "caminho\" e cole aqui. Ou escreva voltar.")
                    continue
                caminho = _caminho_digitado(bruto)
            tabela = ler_como_texto(caminho)
            tabela.columns = tabela.columns.map(str)
            return caminho, tabela
        except Exception as exc:
            output_fn(str(exc) or "O envio não funcionou.")
            output_fn("Tente outro arquivo, ou escreva voltar.")


def _juntar_arquivos(input_fn, output_fn, entregar, enviar) -> str | None:
    output_fn("Vou juntar dois arquivos: ficam todas as linhas do primeiro e entram as colunas "
              "do segundo. Antes, mostro o que vai acontecer.")
    escolhidos = []
    for qual in ("primeiro", "segundo"):
        escolhido = _pedir_arquivo(qual, input_fn, output_fn, enviar)
        if escolhido in (None, "sair"):
            return escolhido
        escolhidos.append(escolhido)
    (caminho_a, a), (caminho_b, b) = escolhidos
    try:
        boas = [d for d in sugerir(a, b) if d["linhas_com_par"]]
    except DataValidationError as exc:
        output_fn(str(exc))
        return None
    if not boas:
        output_fn("Não junte estes arquivos: não achei um código que apareça nos dois. "
                  "Nome de cidade não serve para juntar: os dois precisam ter o código do IBGE.")
        return None
    possiveis = [d for d in boas if d["veredito"] != NAO] or boas[:1]
    diagnostico = possiveis[0]
    if len(possiveis) > 1:
        output_fn("Há mais de um jeito de ligar os arquivos, e o resultado muda:")
        for numero, d in enumerate(possiveis, start=1):
            output_fn(f"{numero}. {d['chave'].descricao()}")
        while True:
            resposta = _comando(input_fn("Qual número? (ou 'voltar'/'sair'): "))
            if resposta in {"sair", "voltar"}:
                return "sair" if resposta == "sair" else None
            resposta = _numero(resposta)
            if resposta.isdigit() and 1 <= int(resposta) <= len(possiveis):
                diagnostico = possiveis[int(resposta) - 1]
                break
            output_fn("Escreva o número que está antes da opção, ou voltar.")
    for linha in telas_da_juncao(diagnostico):
        output_fn(linha)
    try:
        auditoria = salvar_auditoria(caminho_a, caminho_b, diagnostico["chave"])
        output_fn(f"Auditoria da integração salva em: {auditoria['relatorio']}")
    except (DataValidationError, OSError) as exc:
        output_fn(f"Não consegui salvar a auditoria: {exc}")
    if diagnostico["veredito"] == NAO:
        output_fn("Não vou juntar: o resultado ficaria errado.")
        return None
    while True:
        resposta = _comando(input_fn("Posso juntar? Escreva s (sim) ou n (não): "))
        if resposta == "sair":
            return "sair"
        if resposta == "voltar" or resposta in PALAVRAS_NAO:
            output_fn("Tudo bem, não juntei nada.")
            return None
        if resposta in PALAVRAS_SIM:
            break
        output_fn("Só junto se você escrever s. Para não juntar, escreva n.")
    try:
        feito = juntar(caminho_a, caminho_b, nome_de_saida(caminho_a), diagnostico["chave"])
    except (DataValidationError, OSError) as exc:
        output_fn(str(exc))
        return None
    output_fn(f"Arquivo criado: {feito['saida']} ({feito['linhas']} linhas). "
              "Os originais não mudaram.")
    if entregar is not None:
        try:
            saida = Path(feito["saida"])
            entregar([saida, *([history_path(saida)] if history_path(saida).exists() else [])])
            output_fn("O navegador vai baixar um .zip com o resultado.")
        except Exception:
            output_fn("Não consegui enviar o arquivo; ele está no caminho acima.")
    return None


PEDIDOS_POR_CIDADE = {"cidades", "por cidade", "dados por cidade", "por municipio", "municipios"}


PEDIDOS_DE_COMPARACAO = {"comparar", "quero comparar", "o que mudou", "comparar arquivos"}


def _comparar_arquivos(input_fn, output_fn, entregar, enviar) -> str | None:
    output_fn("Vou dizer o que mudou entre duas versões. Primeiro a antiga, depois a nova.")
    caminhos = []
    for qual in ("primeiro", "segundo"):
        escolhido = _pedir_arquivo(qual, input_fn, output_fn, enviar)
        if escolhido in (None, "sair"):
            return escolhido
        caminhos.append(escolhido[0])
    try:
        resultado = salvar_comparacao(*caminhos)
    except (DataValidationError, OSError) as exc:
        output_fn(str(exc))
        return None
    for linha in resultado["tela"]:
        output_fn(linha)
    output_fn(f"Detalhes salvos em: {resultado['relatorio']}")
    if entregar is not None:
        try:
            entregar([Path(resultado["relatorio"])])
        except Exception:
            output_fn("Não consegui enviar o relatório; ele está no caminho acima.")
    return None


PEDIDOS_DE_ESTUDO = {"investigar", "estudar", "quero investigar", "fazer um estudo"}


def _investigar(input_fn, output_fn, entregar, enviar) -> str | None:
    output_fn("O estudo pronto é sobre população e PIB por pessoa das cidades. Use a tabela "
              "\"População e PIB de cada cidade\" (opção do assunto 2).")
    while True:
        escolhido = _pedir_arquivo("seu", input_fn, output_fn, enviar)
        if escolhido in (None, "sair"):
            return escolhido
        try:
            resultado = study_from_file(escolhido[0], Path(escolhido[0]).parent / "estudo")
        except (DataValidationError, OSError) as exc:
            output_fn(str(exc))
            output_fn("Escolha outro arquivo, ou escreva voltar.")
            continue
        for linha in study_screen(resultado):
            output_fn(linha)
        if entregar is not None:
            try:
                entregar([Path(resultado["package"])])
            except Exception:
                output_fn("Não consegui enviar o pacote; ele está no caminho acima.")
        return None


PEDIDOS_DE_RETRATO = {"retrato", "retrato da cidade", "minha cidade", "quero o retrato"}
PEDIDOS_DE_PARECIDAS = {"parecidas", "cidades parecidas", "cidade parecida"}
PEDIDOS_DE_GRADE = {"grade", "tabela unica", "montar grade"}
PEDIDOS_DE_PACOTE = {"pacote", "montar pacote"}


class _Desistiu(Exception):
    def __init__(self, sair: bool):
        self.sair = sair


def _perguntar(input_fn, texto: str, padrao: str = "", obrigatorio: bool = True,
               output_fn=print) -> str:
    """Uma pergunta com resposta pronta no Enter; 'voltar' e 'sair' sempre valem."""
    dica = f" (Enter: {padrao})" if padrao else ""
    while True:
        resposta = input_fn(f"{texto}{dica}. Ou 'voltar'/'sair': ").strip()
        if _comando(resposta) in {"sair", "voltar"}:
            raise _Desistiu(_comando(resposta) == "sair")
        if resposta or padrao or not obrigatorio:
            return resposta or padrao
        output_fn("Preciso de uma resposta para continuar.")


def _perguntar_anos_livres(input_fn, output_fn, padrao: str = "2019-2023") -> list[int]:
    while True:
        try:
            return anos_de(_perguntar(input_fn, "Quais anos? Exemplo: 2015-2023", padrao,
                                      output_fn=output_fn))
        except (DataValidationError, ValueError) as exc:
            output_fn(str(exc))


def _pode_baixar(input_fn, output_fn) -> None:
    resposta = _confirmar(input_fn, output_fn,
                          "Posso baixar? Escreva s (sim) ou n (não) (ou 'voltar'/'sair'): ")
    if resposta != "sim":
        raise _Desistiu(resposta == "sair")


def _entregar_arquivos(entregar, output_fn, arquivos: list[str]) -> None:
    for arquivo in arquivos:
        output_fn(f"Arquivo: {arquivo}")
    if entregar is not None:
        try:
            entregar([Path(a) for a in arquivos])
            output_fn("O navegador vai baixar um .zip com os resultados.")
        except Exception:
            output_fn("Não consegui enviar os arquivos; eles estão nos caminhos acima.")


def _cidade_e_estado(input_fn, output_fn, destino: Path, http_get) -> tuple[str, str]:
    """Nome e estado, conferidos na lista do IBGE antes de qualquer download de dados."""
    import pandas as pd

    tabela = None
    nome = uf = ""
    while True:
        if not nome:
            nome = _perguntar(input_fn, "Nome da cidade (exemplo: Rio Claro)",
                              output_fn=output_fn)
        if tabela is None:
            output_fn("Um instante: vou conferir o nome na lista de cidades do IBGE.")
            tabela = tabela_de_municipios(destino, http_get)
            limpos = tabela.municipality_name.map(_sem_acento)
        procurado = _consulta_cidade(nome)
        # "Saúde" é assunto e também cidade da Bahia: só recusa o que não é nome de cidade
        if e_assunto(nome) and not (limpos == procurado).any():
            output_fn(explicar_assunto(nome))
            nome = ""
            continue
        while not uf:
            resposta = _perguntar(input_fn, "Sigla do estado (exemplo: SP)", output_fn=output_fn)
            sigla = _sigla_do_estado(resposta).upper()
            if sigla in ESTADOS:
                uf = sigla
            else:
                output_fn("Não conheço esse estado. Escreva as 2 letras, como SP, ou o nome.")
        exata = tabela[(tabela.uf == uf) & (limpos == procurado)]
        if not exata.empty:
            oficial = exata.municipality_name.iloc[0]
            output_fn(f"Cidade escolhida: {oficial} ({uf}).")
            return oficial, uf
        if e_assunto(nome):
            output_fn(explicar_assunto(nome))
            nome = ""
            continue
        do_estado = tabela[tabela.uf == uf]
        opcoes = _parecidas_na_lista(do_estado, limpos[do_estado.index], procurado)
        opcoes = pd.concat([tabela[limpos == procurado], opcoes])  # mesmo nome em outro estado
        if opcoes.empty:
            output_fn(f"Não achei essa cidade {_no_estado(uf)}. Escreva outro nome.")
            nome = ""
            continue
        opcoes = opcoes.assign(
            municipality_name=opcoes.municipality_name + " (" + opcoes.uf + ")")
        escolha = _escolher_sugestao(opcoes, input_fn, output_fn)
        if isinstance(escolha, str):
            raise _Desistiu(escolha == "sair")
        if isinstance(escolha, tuple):
            nome = escolha[0]
            continue
        linha = tabela.loc[escolha.index[0]]
        output_fn(f"Cidade escolhida: {linha.municipality_name} ({linha.uf}).")
        return linha.municipality_name, linha.uf


def _tela_retrato(input_fn, output_fn, entregar, destino: Path, http_get) -> None:
    output_fn("Retrato da cidade: todos os assuntos vêm juntos (população, economia, saúde, "
              "emprego, escolas e contas), ano a ano, com a fonte. Você não precisa escolher "
              "assunto. A próxima resposta é o NOME DE UMA CIDADE, por exemplo: Rio Claro.")
    nome, uf = _cidade_e_estado(input_fn, output_fn, destino, http_get)
    anos = _perguntar_anos_livres(input_fn, output_fn)
    _pode_baixar(input_fn, output_fn)
    output_fn("Baixando várias fontes... pode demorar muitos minutos. Não feche esta janela.")
    feito = montar_retrato(nome, uf, anos, destino, http_get=http_get, avisar=output_fn)
    output_fn(feito["texto"])
    _entregar_arquivos(entregar, output_fn,
                       [feito["tabela"], feito["resumo"], feito["auditoria"]])


def _tela_parecidas(input_fn, output_fn, entregar, destino: Path, http_get) -> None:
    output_fn("Cidades parecidas: primeiro diga a sua cidade (o NOME DE UMA CIDADE, por "
              "exemplo: Rio Claro); depois você escolhe o que quer dizer 'parecida'.")
    nome, uf = _cidade_e_estado(input_fn, output_fn, destino, http_get)
    opcoes = list(CRITERIOS)
    for numero, criterio in enumerate(opcoes, start=1):
        usado = " (já vem marcado)" if criterio in PADRAO else ""
        output_fn(f"{numero}. {CRITERIOS[criterio]}{usado}")
    while True:
        resposta = _perguntar(input_fn, "Números dos critérios, separados por vírgula",
                              ",".join(str(opcoes.index(c) + 1) for c in PADRAO),
                              output_fn=output_fn)
        escolhidos = lista(resposta)
        if escolhidos and all(n.isdigit() and 1 <= int(n) <= len(opcoes) for n in escolhidos):
            break
        output_fn("Escreva só os números da lista, como 1,2.")
    criterios = tuple(dict.fromkeys(opcoes[int(n) - 1] for n in escolhidos))
    pesos = {}
    if _perguntar(input_fn, "Algum critério vale mais? s ou n", "n",
                  output_fn=output_fn).casefold() in PALAVRAS_SIM:
        for criterio in criterios:
            while True:
                texto = _perguntar(input_fn, f"Peso de {CRITERIOS[criterio]}", "1",
                                   output_fn=output_fn)
                try:
                    pesos[criterio] = float(texto.replace(",", "."))
                    break
                except ValueError:
                    output_fn("Escreva um número, como 2.")
    onde = _comando(_perguntar(input_fn, "Procurar onde? brasil, regiao ou uf (o estado)",
                               "brasil", output_fn=output_fn))
    while True:
        ano = _perguntar(input_fn, "De que ano são os critérios?", "2021", output_fn=output_fn)
        if ano.isdigit():
            break
        output_fn("Escreva um ano, como 2021.")
    _pode_baixar(input_fn, output_fn)
    output_fn("Baixando... pode demorar alguns minutos.")
    feito = achar_parecidas(nome, uf, destino, ano=int(ano), criterios=criterios, pesos=pesos,
                            mesma=onde, http_get=http_get, avisar=output_fn)
    output_fn(feito["texto"])
    _entregar_arquivos(entregar, output_fn, [feito["tabela"]])
    if _perguntar(input_fn, "Comparar algum indicador entre essas cidades? s ou n", "n",
                  output_fn=output_fn).casefold() not in PALAVRAS_SIM:
        return
    nomes = [b.nome for b in BLOCOS]
    for numero, indicador in enumerate(nomes, start=1):
        output_fn(f"{numero}. {indicador.replace('_', ' ')}")
    while True:
        escolhidos = lista(_perguntar(input_fn, "Números, separados por vírgula",
                                      output_fn=output_fn))
        if escolhidos and all(n.isdigit() and 1 <= int(n) <= len(nomes) for n in escolhidos):
            break
        output_fn("Escreva só os números da lista.")
    anos = _perguntar_anos_livres(input_fn, output_fn)
    _pode_baixar(input_fn, output_fn)
    comparacao = comparar_cidades(feito["cidades"], [nomes[int(n) - 1] for n in escolhidos],
                                  anos, Path(destino) / "comparacao", http_get=http_get,
                                  avisar=output_fn)
    _entregar_arquivos(entregar, output_fn, [comparacao["tabela"], comparacao["auditoria"]])


def _tela_grade(input_fn, output_fn, entregar, enviar, destino: Path, http_get) -> None:
    output_fn("Grade: uma linha para cada cidade em cada ano, juntando os arquivos que você já "
              "baixou. Onde não houver dado, a casa fica vazia.")
    fontes = []
    while True:
        escolhido = _pedir_arquivo("primeiro" if not fontes else "próximo", input_fn, output_fn,
                                   enviar)
        if escolhido == "sair":
            raise _Desistiu(True)
        if escolhido is None:
            raise _Desistiu(False)
        fontes.append(escolhido[0])
        if _perguntar(input_fn, "Tem mais algum arquivo? s ou n", "n",
                      output_fn=output_fn).casefold() not in PALAVRAS_SIM:
            break
    uf = _perguntar(input_fn, "Quais cidades? A sigla de um estado, ou todas", "todas",
                    output_fn=output_fn).upper()
    anos = _perguntar_anos_livres(input_fn, output_fn)
    pasta = Path(fontes[0]).expanduser().parent
    cidades = tabela_de_municipios(Path(destino), http_get)
    if uf != "TODAS":
        cidades = cidades[cidades.uf.isin([u.strip() for u in uf.split(",")])]
    if cidades.empty:
        raise DataValidationError("Não conheço esse estado. Use a sigla, como SP.")
    numero = 1
    while any(pasta.glob(f"grade{numero}.*")):
        numero += 1
    oficial = pasta / f"grade{numero}.cidades.csv"
    cidades[["municipality_code", "municipality_name", "uf"]].to_csv(oficial, index=False,
                                                                    encoding="utf-8")
    feito = montar_grade(oficial, fontes, anos, pasta / f"grade{numero}.csv")
    output_fn(f"Situação da conferência: {feito['situacao']}")
    _entregar_arquivos(entregar, output_fn, [feito["saida"], feito["relatorio"]])


def _tela_pacote(input_fn, output_fn, entregar, enviar) -> None:
    output_fn("Pacote: um .zip com a grade, as fontes, a conferência e como citar. Escolha o "
              "arquivo da grade (a conferência .auditoria.txt precisa estar ao lado dele).")
    escolhido = _pedir_arquivo("da grade", input_fn, output_fn, enviar)
    if escolhido == "sair":
        raise _Desistiu(True)
    if escolhido is None:
        raise _Desistiu(False)
    grade = Path(escolhido[0]).expanduser()
    pacote = build_integration_package(grade, grade.parent)
    _entregar_arquivos(entregar, output_fn, [str(pacote)])


def _telas_de_cidade(pedido: str, input_fn, output_fn, entregar, enviar, destino, http_get):
    """Devolve None se o pedido não é daqui; "sair" ou "menu" depois de atender."""
    if pedido in PEDIDOS_DE_RETRATO:
        tela = lambda: _tela_retrato(input_fn, output_fn, entregar, destino, http_get)  # noqa: E731
    elif pedido in PEDIDOS_DE_PARECIDAS:
        tela = lambda: _tela_parecidas(input_fn, output_fn, entregar, destino, http_get)  # noqa: E731
    elif pedido in PEDIDOS_DE_GRADE:
        tela = lambda: _tela_grade(input_fn, output_fn, entregar, enviar, destino, http_get)  # noqa: E731
    elif pedido in PEDIDOS_DE_PACOTE:
        tela = lambda: _tela_pacote(input_fn, output_fn, entregar, enviar)  # noqa: E731
    else:
        return None
    try:
        tela()
    except _Desistiu as exc:
        return "sair" if exc.sair else "menu"
    except (DataValidationError, AcquisitionError, OSError, ValueError) as exc:
        output_fn(str(exc))
        output_fn("Nada foi apagado. Você pode tentar de novo.")
    return "menu"


def _resumir_download(caminho_csv: str, output_fn) -> None:
    """Perfil do arquivo recém-baixado; uma falha aqui não interrompe o download."""
    try:
        if not list(Path(caminho_csv).parent.glob(f"{Path(caminho_csv).stem}.perfil*.txt")):
            resultado = salvar_perfil(caminho_csv)
            output_fn(f"Resumo do arquivo (linhas, colunas, vazios): {resultado['relatorio']}")
    except Exception:
        output_fn("Não consegui fazer o resumo do arquivo agora; o arquivo está salvo.")


def _perguntar_destino(input_fn, output_fn) -> str:
    """No Colab, pergunta antes de baixar onde a pessoa quer o arquivo.

    Devolve "computador", "nuvem", "voltar" ou "sair".
    """
    while True:
        resposta = _comando(input_fn(
            "Onde você quer guardar o arquivo? Escreva 1 para a pasta Downloads do seu "
            "computador, ou 2 para deixar só na nuvem do Google, e aperte Enter: "
        ))
        if resposta in {"sair", "voltar"}:
            return resposta
        palavras = set(re.findall(r"[a-z]+", resposta))
        duvida = resposta in {"ajuda", ""} or resposta.endswith("?") or "nao sei" in resposta
        if not duvida and not palavras & PALAVRAS_NAO:
            computador = resposta == "1" or bool(
                palavras & {"computador", "downloads", "download", "notebook", "pc", "celular"})
            nuvem = resposta == "2" or "nuvem" in palavras
            if computador != nuvem:
                return "computador" if computador else "nuvem"
        output_fn(
            "Escreva 1 ou 2. Com 1, o arquivo vem para a pasta Downloads do seu computador "
            "(é o mais fácil de achar). Com 2, ele fica só nesta página e some quando você fechar."
        )


def _levar_para_o_computador(caminho_csv: str, entregar, output_fn, extras=()) -> str | None:
    """Entrega o arquivo ao navegador.

    O Colab só envia o arquivo quando o quadro para de fazer perguntas, por isso
    a entrega é o último ato do assistente.
    """
    csv = Path(caminho_csv)
    origem = csv.with_name(f"{csv.stem}.origem.json")
    arquivos = [csv]
    if origem.exists():
        arquivos.append(origem)
    arquivos.extend(sorted(csv.parent.glob(f"{csv.stem}.entenda*.txt")))
    arquivos.extend(sorted(csv.parent.glob(f"{csv.stem}.perfil*.txt")))
    if history_path(csv).exists():
        arquivos.append(history_path(csv))
    arquivos.extend(extras)
    try:
        entregar(arquivos)
    except Exception:
        output_fn("Não consegui enviar o arquivo. Aperte o ▶ do passo 3 para levar ao computador.")
        return None
    output_fn(
        f"Pronto: o navegador vai baixar o arquivo {csv.stem}.zip. "
        "Procure na pasta Downloads do seu computador."
    )
    output_fn("Se quiser outro dado, aperte o ▶ do passo 2 de novo.")
    return "entregue"


def _selecionar_resultado(results, input_fn, output_fn):
    if len(results) == 1:
        # Com uma opção só, exigir o número "1" prende quem responde outra coisa.
        resposta = input_fn(
            "Só há essa opção. Aperte Enter para continuar (ou 'voltar'/'sair'): "
        ).strip()
        comando = _comando(resposta)
        if comando == "sair":
            output_fn("Assistente encerrado.")
            return "sair"
        if comando == "voltar" or _sem_acento(resposta).casefold() in {"n", "nao"}:
            return None
        return results[0]
    while True:
        choice = input_fn("Escolha o número do item, por exemplo 1 (ou 'voltar'/'sair'): ").strip()
        if _comando(choice) == "sair":
            output_fn("Assistente encerrado.")
            return "sair"
        if _comando(choice) == "voltar":
            return None
        choice = _numero(choice)
        if choice.isdigit() and 1 <= int(choice) <= len(results):
            return results[int(choice) - 1]
        output_fn("Opção inválida. Escreva o número que está antes do item, ou 'voltar'.")
