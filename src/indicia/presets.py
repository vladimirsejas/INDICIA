"""Consultas prontas sobre o conector TabNet: só valores iniciais, todos substituíveis."""
from __future__ import annotations

from .connectors.tabnet import UFS
from .data import DataValidationError

PRESETS = {
    "sia": {
        "definicao": "sia/cnv/qa{uf}.def", "coluna": "Ano atendimento",
        "conteudo": "Qtd.aprovada", "separar": "Procedimento", "conjunto": "tabnet_sia",
        "instituicao": "Ministério da Saúde — DATASUS (SIA/SUS)",
    },
    "populacao": {
        "definicao": "ibge/cnv/popsvs2024br.def", "valor": "populacao",
        "conjunto": "tabnet_populacao", "instituicao": "Ministério da Saúde — DATASUS (população)",
    },
    # município x região: cada município só tem valor na coluna da própria região
    "regiao": {
        "definicao": "cnes/cnv/estab{uf}.def", "coluna": "Região de Saúde (CIR)", "mes": 12,
        "so_com_valor": True, "valor": "estabelecimentos", "conjunto": "tabnet_regiao",
        "instituicao": "Ministério da Saúde — DATASUS (CNES)",
    },
    "planos": {
        "definicao": "dados/tabnet_02.def", "coluna": "Competência", "mes": 12,
        "base": "http://www.ans.gov.br/anstabnet/cgi-bin/", "abrir": "dh?",
        "valor": "beneficiarios", "conjunto": "tabnet_planos",
        "instituicao": "Agência Nacional de Saúde Suplementar (ANS)",
    },
    "cnes": {
        "definicao": "cnes/cnv/estab{uf}.def", "coluna": "Tipo de Estabelecimento", "mes": 12,
        "valor": "estabelecimentos", "conjunto": "tabnet_cnes",
        "instituicao": "Ministério da Saúde — DATASUS (CNES)",
    },
}


def anos_de(texto: str) -> list[int]:
    """"2017-2019,2022" vira a lista de anos."""
    anos: list[int] = []
    for parte in str(texto).split(","):
        inicio, _, fim = parte.strip().partition("-")
        if not (inicio.isdigit() and len(inicio) == 4 and (not fim or (fim.isdigit() and len(fim) == 4))):
            raise DataValidationError("Informe os anos como 2017-2024 ou 2019,2021.")
        anos += range(int(inicio), int(fim or inicio) + 1)
    if not anos:
        raise DataValidationError("O intervalo de anos está ao contrário.")
    return sorted(set(anos))


def lista(texto: str) -> list[str]:
    return [p.strip() for p in str(texto).split(",") if p.strip()]


def ufs_de(texto: str) -> list[str]:
    if texto.strip().casefold() in {"todas", "todos", "all", "brasil"}:
        return list(UFS)
    ufs = lista(texto.upper())
    if set(ufs) - set(UFS):
        raise DataValidationError("Informe siglas de estados, como SP,RJ, ou todas.")
    return ufs


def montar_pedido(fonte: str, valores: dict) -> tuple[str, dict]:
    """Das respostas simples (anos, uf, procedimento...) ao pedido para o serviço de aquisição."""
    if fonte == "habilitacoes":
        return "habilitacoes", {"codigos": lista(valores["codigos"]),
                                "sem_municipio": bool(valores.get("sem_municipio"))}
    if fonte == "aps":
        return "aps", {"serie": valores["serie"], "anos": anos_de(valores["anos"]),
                       "mes": int(valores.get("mes") or 12)}
    pedido = dict(PRESETS.get(fonte, {}))
    pedido["anos"] = anos_de(valores["anos"])
    if valores.get("uf"):
        pedido["ufs"] = ufs_de(valores["uf"])
    if valores.get("mes"):
        pedido["mes"] = int(valores["mes"])
    if fonte == "sia":
        pedido["filtros"] = {"Procedimento": lista(valores["procedimento"])}
    elif fonte == "populacao":
        pedido["coluna"] = valores.get("por") or None
    return "tabnet", pedido
