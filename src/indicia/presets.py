"""Consultas prontas sobre o conector TabNet: só valores iniciais, todos substituíveis."""
from __future__ import annotations

import json
from importlib.resources import files

from .connectors.tabnet import UFS
from .data import DataValidationError

_CAMPOS = ("definicao", "linha", "coluna", "conteudo", "separar", "mes", "base", "abrir", "valor",
           "so_com_valor", "conjunto", "instituicao", "quebras")


def fichas() -> list[dict]:
    """Uma base TabNet é uma ficha: incluir outra é escrever mais uma no arquivo."""
    texto = files("indicia").joinpath("data/fichas_tabnet.json").read_text(encoding="utf-8")
    return json.loads(texto)["fichas"]


FICHAS = {f["chave"]: f for f in fichas()}
PRESETS = {chave: {c: f[c] for c in _CAMPOS if c in f} for chave, f in FICHAS.items()}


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
    if fonte in {"gasto", "receita"}:
        anexo = {"anexo": "I-C"} if fonte == "receita" else {}
        return "siconfi", {"anos": anos_de(valores["anos"]), "ufs": _ufs(valores.get("uf")),
                           "codigos": lista(valores.get("municipios") or ""),
                           "funcoes": lista(valores.get("funcao") or ""), **anexo}
    if fonte in {"emprego", "bolsa-familia"}:
        return fonte, {"anos": anos_de(valores["anos"]),
                       "municipios": lista(valores.get("municipio") or "")}
    if fonte == "ideb":
        return "ideb", {"etapa": valores.get("etapa") or "anos_iniciais",
                        "municipios": lista(valores.get("municipio") or "")}
    if fonte == "localizacao":
        return "territorio", {"tabela": fonte, "codigos": lista(valores.get("municipio") or "")}
    if fonte == "gasto":
        return "siconfi", {"anos": anos_de(valores["anos"]), "ufs": _ufs(valores.get("uf")),
                           "codigos": lista(valores.get("municipios") or ""),
                           "funcoes": lista(valores.get("funcao") or "")}
    if fonte in {"municipios", "regioes", "area", "vizinhos"}:
        return "territorio", {"tabela": fonte}
    pedido = dict(PRESETS.get(fonte, {}))
    pedido["anos"] = anos_de(valores["anos"])
    ficha = FICHAS.get(fonte, {})
    ufs = _ufs(valores.get("uf"))
    # sem estado pedido, o arquivo nacional responde numa consulta só
    if ufs:
        if "definicao_uf" in ficha:
            pedido["definicao"] = ficha["definicao_uf"]
        elif fonte != "tabnet":
            raise DataValidationError("Esta base é nacional: não informe o estado.")
        pedido["ufs"] = ufs
    elif "{uf}" in pedido.get("definicao", "") and fonte != "tabnet":
        pedido["ufs"] = list(UFS)  # esta tabulação não tem arquivo nacional
    if valores.get("mes"):
        pedido["mes"] = int(valores["mes"])
    if ficha.get("filtro_pedido"):
        pedido["filtros"] = {ficha["separar"]: lista(valores[ficha["filtro_pedido"]])}
    if fonte == "populacao":
        pedido["coluna"] = valores.get("por") or None
    if fonte == "dengue" and valores.get("mensal"):
        pedido["coluna"] = "Mês 1º Sintoma(s)"
    if valores.get("municipio"):
        # só a cidade pedida: a fonte já devolve menos dados
        cidades = [c[:6] for c in lista(valores["municipio"])]
        pedido["filtros"] = {**pedido.get("filtros", {}), pedido.get("linha", "Município"): cidades}
    return "tabnet", pedido


def _ufs(texto: str | None) -> list[str]:
    """Lista de estados; "todas" ou vazio quer dizer o país inteiro."""
    if not texto or texto.strip().casefold() in {"todas", "todos", "all", "brasil"}:
        return []
    return ufs_de(texto)
