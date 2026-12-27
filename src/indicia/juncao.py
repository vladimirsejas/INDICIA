"""Junção com diagnóstico: dizer antes o que vai acontecer, e só juntar com o sim.

A regra é uma só: ficam todas as linhas do primeiro arquivo, e o segundo precisa ter
no máximo uma linha por código. Assim nenhuma linha é multiplicada.
"""
from __future__ import annotations

import os
import re
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .data import IBGE_UF_CODES, DataValidationError, merge_explicit
from .history import identify, record
from .mudancas import comparar
from .perfil import ler_como_texto, parece_ano, parece_data, parece_municipio

PODE, CUIDADO, NAO = "pode juntar", "pode juntar, com cuidado", "não junte"


@dataclass(frozen=True)
class Chave:
    """Colunas usadas em cada arquivo; ``municipio6`` compara só os 6 primeiros dígitos."""
    primeiro: tuple[str, ...]
    segundo: tuple[str, ...]
    municipio6: bool = False

    def descricao(self) -> str:
        return " + ".join(a if a == b else f"{a} = {b}"
                          for a, b in zip(self.primeiro, self.segundo))


def _texto(coluna: pd.Series) -> pd.Series:
    return coluna.astype("string").fillna("").str.strip()


def _colunas(tabela: pd.DataFrame, teste) -> list[str]:
    achadas = []
    for nome in map(str, tabela.columns):
        valores = _texto(tabela[nome])
        if teste(nome, valores[valores != ""]):
            achadas.append(nome)
    return achadas


def _anos(tabela: pd.DataFrame) -> set[str]:
    anos: set[str] = set()
    for nome in map(str, tabela.columns):
        valores = _texto(tabela[nome])
        valores = valores[valores != ""]
        # datas de nascimento não dizem o período dos dados
        if re.search("nasc|birth", nome, re.IGNORECASE):
            continue
        if parece_ano(nome, valores):
            anos |= set(valores.str[:4])
        elif parece_data(nome, valores):
            achados = valores.str.extract(r"^((?:19|20)\d\d)-|((?:19|20)\d\d)$")
            anos |= set(achados[0].fillna(achados[1]).dropna())
    return anos


def _valores_da_chave(tabela: pd.DataFrame, colunas: tuple[str, ...], seis: bool,
                      municipios: set[str]) -> pd.Series:
    """Uma chave por linha; vazia quando qualquer parte está vazia."""
    partes = []
    for nome in colunas:
        parte = _texto(tabela[nome])
        if seis and nome in municipios:
            parte = parte.str[:6]
        partes.append(parte)
    chave = partes[0]
    vazia = partes[0] == ""
    for parte in partes[1:]:
        chave = chave + "\x1f" + parte
        vazia |= parte == ""
    return chave.mask(vazia, "")


_NOME_DE_MUNICIPIO = r"mun|ibge|cidade"


def _municipais(tabela: pd.DataFrame, colunas: tuple[str, ...], seis: bool) -> set[str]:
    """Colunas de município. Com a regra dos 6 dígitos pedida, o nome da coluna da chave basta:
    códigos inválidos no meio não podem desligar a regra em silêncio."""
    achadas = set(_colunas(tabela, parece_municipio))
    if seis and re.search(_NOME_DE_MUNICIPIO, colunas[0], re.IGNORECASE):
        achadas.add(colunas[0])
    return achadas


def chaves_candidatas(primeiro: pd.DataFrame, segundo: pd.DataFrame) -> list[Chave]:
    municipios_1 = _colunas(primeiro, parece_municipio)
    municipios_2 = _colunas(segundo, parece_municipio)
    anos_1, anos_2 = _colunas(primeiro, parece_ano), _colunas(segundo, parece_ano)
    candidatas = []
    for a in municipios_1:
        for b in municipios_2:
            larguras = {len(v) for v in _texto(primeiro[a]) if v} | {
                len(v) for v in _texto(segundo[b]) if v}
            candidatas.append(Chave((a,), (b,), larguras == {6, 7}))
    nomes_2 = {str(c).casefold(): str(c) for c in segundo.columns}
    for a in map(str, primeiro.columns):
        b = nomes_2.get(a.casefold())
        identificador = re.search(r"(^|_)(id|cod|codigo|code|uf|data|date)", a, re.IGNORECASE)
        if b and identificador and a not in municipios_1:
            candidatas.append(Chave((a,), (b,)))
    # município + ano quando o segundo arquivo repete o município em vários anos
    if anos_1 and anos_2 and segundo[anos_2[0]].nunique() > 1:
        candidatas = [Chave((*c.primeiro, anos_1[0]), (*c.segundo, anos_2[0]), c.municipio6)
                      for c in candidatas
                      if c.primeiro[0] != anos_1[0]] + candidatas
    return candidatas


def diagnosticar(primeiro: pd.DataFrame, segundo: pd.DataFrame, chave: Chave) -> dict:
    for tabela, colunas, qual in ((primeiro, chave.primeiro, "primeiro"),
                                  (segundo, chave.segundo, "segundo")):
        faltam = [c for c in colunas if c not in tabela.columns]
        if faltam:
            raise DataValidationError(f"O {qual} arquivo não tem a coluna {', '.join(faltam)}.")
    municipios_1 = _municipais(primeiro, chave.primeiro, chave.municipio6)
    municipios_2 = _municipais(segundo, chave.segundo, chave.municipio6)
    a = _valores_da_chave(primeiro, chave.primeiro, chave.municipio6, municipios_1)
    b = _valores_da_chave(segundo, chave.segundo, chave.municipio6, municipios_2)
    contagem_b = b[b != ""].value_counts()
    casadas = a.isin(contagem_b.index)
    repeticoes = a[casadas].map(contagem_b)
    linhas_depois = int(len(a) - casadas.sum() + repeticoes.sum())
    repetidas_2 = bool((contagem_b > 1).any())
    repetidas_1 = bool(a[a != ""].duplicated().any())
    anos_1, anos_2 = _anos(primeiro), _anos(segundo)
    nas_chaves = set(chave.segundo)
    colunas_repetidas = [str(c) for c in segundo.columns
                         if c in primeiro.columns and c not in nas_chaves]
    cardinalidade = ("muitos para muitos" if repetidas_1 and repetidas_2 else
                     "um para muitos" if repetidas_2 else
                     "muitos para um" if repetidas_1 else "um para um")
    motivos, avisos = [], []
    if not casadas.any():
        motivos.append("nenhum código do primeiro arquivo aparece no segundo")
    if repetidas_2:
        motivos.append(f"o segundo arquivo repete códigos: as linhas passariam de {len(a)} para "
                       f"{linhas_depois}. Resuma-o a uma linha por código antes")
    if anos_1 and anos_2 and not anos_1 & anos_2:
        motivos.append(f"os períodos não se cruzam ({_faixa(anos_1)} e {_faixa(anos_2)})")
    elif anos_1 and anos_2 and anos_1 != anos_2:
        avisos.append(f"períodos diferentes ({_faixa(anos_1)} e {_faixa(anos_2)})")
    sem_par = int((~casadas).sum())
    if casadas.any() and sem_par:
        avisos.append(f"{sem_par} linhas do primeiro ficarão sem informação do segundo")
    if chave.municipio6:
        avisos.append("um arquivo usa código de 6 dígitos e o outro de 7; comparo os 6 primeiros")
    if colunas_repetidas:
        avisos.append("colunas com o mesmo nome nos dois ganharão o final _2")
    municipal = (chave.primeiro[0] in municipios_1
                 or bool(re.search(_NOME_DE_MUNICIPIO, chave.primeiro[0], re.IGNORECASE)))
    return {
        "chave": chave, "linhas_primeiro": len(a), "linhas_segundo": len(b),
        "linhas_com_par": int(casadas.sum()), "linhas_sem_par": sem_par,
        "codigos_sem_par_primeiro": int((~pd.Index(a[a != ""].unique()).isin(contagem_b.index)).sum()),
        "codigos_sem_par_segundo": int((~contagem_b.index.isin(a)).sum()),
        "vazios_primeiro": int((a == "").sum()), "vazios_segundo": int((b == "").sum()),
        "linhas_depois": linhas_depois, "cardinalidade": cardinalidade,
        "colunas_repetidas": colunas_repetidas, "periodo_primeiro": sorted(anos_1),
        "periodo_segundo": sorted(anos_2), "municipal": municipal,
        "motivos": motivos, "avisos": avisos,
        "veredito": NAO if motivos else CUIDADO if avisos else PODE,
    }


def _faixa(anos: set[str]) -> str:
    return min(anos) if len(anos) == 1 else f"{min(anos)} a {max(anos)}"


def sugerir(primeiro: pd.DataFrame, segundo: pd.DataFrame) -> list[dict]:
    """Diagnósticos das chaves candidatas, os melhores primeiro."""
    diagnosticos = [diagnosticar(primeiro, segundo, c) for c in chaves_candidatas(primeiro, segundo)]
    return sorted(diagnosticos, key=lambda d: (d["veredito"] == NAO, -d["linhas_com_par"]))


def telas_da_juncao(d: dict) -> list[str]:
    o_que = "Municípios" if d["municipal"] else "Códigos"
    linhas = [
        f"Ligação pela coluna: {d['chave'].descricao()} ({d['cardinalidade']}).",
        f"Linhas com par: {d['linhas_com_par']} de {d['linhas_primeiro']}.",
        f"{o_que} sem par: {d['codigos_sem_par_primeiro']} só no primeiro, "
        f"{d['codigos_sem_par_segundo']} só no segundo.",
        f"Se juntar: {d['linhas_depois']} linhas (hoje são {d['linhas_primeiro']}).",
        f"Conclusão: {d['veredito'].upper()}.",
    ]
    linhas += [f"- Por quê: {m}." for m in d["motivos"]]
    linhas += [f"- Atenção: {a}." for a in d["avisos"]]
    return linhas[:12]


def juntar(primeiro: str | Path, segundo: str | Path, saida: str | Path, chave: Chave) -> dict:
    """Grava a junção em um CSV novo. Recusa quando o diagnóstico diz para não juntar."""
    destino = Path(saida).expanduser()
    if destino.suffix.lower() != ".csv":
        raise DataValidationError("O arquivo de saída deve terminar em .csv.")
    if destino.exists():
        raise DataValidationError(f"O arquivo de saída já existe: {destino}")
    a, b = ler_como_texto(primeiro), ler_como_texto(segundo)
    a.columns, b.columns = a.columns.map(str), b.columns.map(str)
    d = diagnosticar(a, b, chave)
    if d["veredito"] == NAO:
        raise DataValidationError("Não juntei: " + "; ".join(d["motivos"]) + ".")
    k = "__indicia_chave__"
    esquerda = a.assign(**{k: _valores_da_chave(a, chave.primeiro, chave.municipio6,
                                                _municipais(a, chave.primeiro, chave.municipio6))})
    direita = b.assign(**{k: _valores_da_chave(b, chave.segundo, chave.municipio6,
                                               _municipais(b, chave.segundo, chave.municipio6))})
    direita = direita[direita[k] != ""]
    # códigos vazios do primeiro nunca casam: o segundo não tem chave vazia
    nomes, usados = {}, set(a.columns)
    for coluna in b.columns:
        if coluna in chave.segundo:
            continue
        novo, numero = coluna, 2
        while novo in usados:
            novo, numero = f"{coluna}_{numero}", numero + 1
        usados.add(novo)
        nomes[coluna] = novo
    direita = direita[[k, *nomes]].rename(columns=nomes)
    junta, _ = merge_explicit(esquerda, direita, on=[k], how="left", validate="many_to_one",
                              require_all_matches=False)
    junta = junta.drop(columns=k)
    destino.parent.mkdir(parents=True, exist_ok=True)
    descritor, temporario = tempfile.mkstemp(prefix=".juncao.", suffix=".part", dir=destino.parent)
    os.close(descritor)
    try:
        junta.to_csv(temporario, index=False, encoding="utf-8")
        try:
            os.link(temporario, destino)
        except FileExistsError as exc:
            raise DataValidationError(f"O arquivo de saída já existe: {destino}") from exc
        except OSError:
            with open(temporario, "rb") as origem, open(destino, "xb") as final:
                final.write(origem.read())
    finally:
        Path(temporario).unlink(missing_ok=True)
    record("juncao", inputs=[primeiro, segundo], outputs=[destino], parameters={
        "chave_primeiro": chave.primeiro, "chave_segundo": chave.segundo,
        "municipio_6_digitos": chave.municipio6, "tipo": "todas as linhas do primeiro",
        "linhas_com_par": d["linhas_com_par"], "linhas_sem_par": d["linhas_sem_par"]})
    return {"saida": str(destino.resolve()), "linhas": int(len(junta)),
            "colunas": int(junta.shape[1]), "diagnostico": d}


# ---------------------------------------------------------------- auditoria de integração

_UF_SIGLA = {11: "RO", 12: "AC", 13: "AM", 14: "RR", 15: "PA", 16: "AP", 17: "TO", 21: "MA",
             22: "PI", 23: "CE", 24: "RN", 25: "PB", 26: "PE", 27: "AL", 28: "SE", 29: "BA",
             31: "MG", 32: "ES", 33: "RJ", 35: "SP", 41: "PR", 42: "SC", 43: "RS", 50: "MS",
             51: "MT", 52: "GO", 53: "DF"}
_EXEMPLOS = 20

REGRAS = (
    "Exata: o texto da chave é idêntico nos dois arquivos, sem nenhum ajuste.",
    "Harmonizada: a mesma regra da junção. Tira espaços das pontas e, se um arquivo usa 6 "
    "dígitos e o outro 7, compara os 6 primeiros do código do município.",
    "Código válido: 6 ou 7 dígitos com prefixo de estado do IBGE. O dígito verificador não é "
    "conferido. Nenhum código é completado ou inventado.",
    "Nomes e UF só são comparados depois de o código casar; nome parecido não liga registros.",
    "Cobertura diz quantos municípios casaram, não se os valores estão corretos.",
)


def _valido(codigo: str) -> bool:
    return bool(re.fullmatch(r"\d{6,7}", codigo)) and int(codigo[:2]) in IBGE_UF_CODES


def _nome_simples(nome: str) -> str:
    nome = re.sub(r"\s*(-|\()\s*[A-Z]{2}\)?$", "", nome.strip())
    nome = re.sub(r"^[A-Z]{2}\s+-\s+", "", nome)
    decomposto = unicodedata.normalize("NFKD", nome.casefold())
    return re.sub(r"[^a-z0-9]+", " ", "".join(
        c for c in decomposto if not unicodedata.combining(c))).strip()


def _coluna(tabela: pd.DataFrame, padrao: str) -> str | None:
    return next((c for c in tabela.columns if re.fullmatch(padrao, c, re.IGNORECASE)), None)


def _crua(tabela: pd.DataFrame, colunas: tuple[str, ...]) -> pd.Series:
    partes = [tabela[c].astype("string").fillna("") for c in colunas]
    chave, vazia = partes[0], partes[0] == ""
    for parte in partes[1:]:
        chave = chave + "\x1f" + parte
        vazia |= parte == ""
    return chave.mask(vazia, "")


def auditar(primeiro: str | Path, segundo: str | Path, chave: Chave) -> dict:
    """Mede a integração dos dois arquivos pela chave, antes e depois da harmonização."""
    a, b = ler_como_texto(primeiro), ler_como_texto(segundo)
    a.columns, b.columns = a.columns.map(str), b.columns.map(str)
    diagnostico = diagnosticar(a, b, chave)
    lados = {}
    harmonizadas = {}
    for lado, caminho, tabela, colunas in (("primeiro", primeiro, a, chave.primeiro),
                                           ("segundo", segundo, b, chave.segundo)):
        municipais = _municipais(tabela, colunas, chave.municipio6)
        # a primeira coluna da chave é a do município, quando a junção é municipal
        coluna = colunas[0] if diagnostico["municipal"] else None
        harmonizada = _valores_da_chave(tabela, colunas, chave.municipio6, municipais)
        harmonizadas[lado] = harmonizada
        info = {"arquivo": Path(caminho).name, "sha256": identify(caminho).sha256,
                "registros": len(tabela), "chaves_vazias": int((harmonizada == "").sum()),
                "chaves_repetidas": int((harmonizada[harmonizada != ""].value_counts() > 1).sum()),
                "periodo": sorted(_anos(tabela))}
        if coluna:
            codigos = _texto(tabela[coluna])
            presentes = codigos[codigos != ""]
            validos = presentes.map(_valido).astype(bool)
            invalidos = sorted(set(presentes[~validos]))
            info.update({
                "coluna_municipio": coluna,
                "municipios": int(presentes[validos].str[:6].nunique()),
                "codigos_ausentes": int((codigos == "").sum()),
                "codigos_invalidos": int((~validos).sum()),
                "exemplos_invalidos": invalidos[:_EXEMPLOS],
                "digitos": sorted({len(v) for v in presentes[validos]})})
        ano = next((c for c in colunas[1:]), None) or _coluna(tabela, r"reference_year|ano|year")
        if coluna and ano:
            pares = tabela[[coluna, ano]].value_counts()
            info["granularidade"] = ("uma linha por município e ano" if (pares <= 1).all()
                                     else "várias linhas por município e ano")
        elif coluna:
            info["granularidade"] = ("uma linha por município" if not tabela[coluna].duplicated().any()
                                     else "várias linhas por município")
        lados[lado] = info

    cruas_a, cruas_b = _crua(a, chave.primeiro), _crua(b, chave.segundo)
    exata = (cruas_a != "") & cruas_a.isin(set(cruas_b[cruas_b != ""]))
    ha, hb = harmonizadas["primeiro"], harmonizadas["segundo"]
    contagem_b = hb[hb != ""].value_counts()
    unicas = set(contagem_b[contagem_b == 1].index)
    ambiguas = set(contagem_b[contagem_b > 1].index)
    casa = (ha != "") & ha.isin(unicas)
    resultado = {
        "chave": chave.descricao(), "municipal": diagnostico["municipal"],
        "veredito": diagnostico["veredito"], "motivos": diagnostico["motivos"],
        "avisos": diagnostico["avisos"], **lados,
        "linhas_exatas": int(exata.sum()), "linhas_harmonizadas": int(casa.sum()),
        "passam_a_casar": int((casa & ~exata).sum()),
        "deixam_de_casar": int((exata & ~casa).sum()),
        "linhas_ambiguas": int(((ha != "") & ha.isin(ambiguas)).sum()),
        "linhas_sem_correspondencia": int(((ha != "") & ~ha.isin(contagem_b.index)).sum()),
        "regras": list(REGRAS),
        "parametros": {"chave_primeiro": list(chave.primeiro), "chave_segundo": list(chave.segundo),
                       "municipio_6_digitos": chave.municipio6},
        "anos_so_no_primeiro": sorted(set(lados["primeiro"]["periodo"]) - set(lados["segundo"]["periodo"])),
        "anos_so_no_segundo": sorted(set(lados["segundo"]["periodo"]) - set(lados["primeiro"]["periodo"])),
    }
    if diagnostico["municipal"]:
        _auditar_municipios(resultado, a, b, chave, ha, hb, cruas_a, cruas_b, casa)

    # antes e depois: o mesmo comparador de versões, sobre uma cópia harmonizada
    with tempfile.TemporaryDirectory() as pasta:
        for lado, caminho, tabela, colunas in (("primeiro", primeiro, a, chave.primeiro),
                                               ("segundo", segundo, b, chave.segundo)):
            copia = tabela.copy()
            municipais = _municipais(tabela, colunas, chave.municipio6)
            for nome in colunas:
                copia[nome] = _texto(copia[nome])
                if chave.municipio6 and nome in municipais:
                    copia[nome] = copia[nome].str[:6]
            destino = Path(pasta) / f"{lado}.csv"
            copia.to_csv(destino, index=False, encoding="utf-8")
            resultado[lado]["linhas_alteradas_na_harmonizacao"] = comparar(caminho, destino)["linhas_entraram"]
    return resultado


def _auditar_municipios(resultado, a, b, chave, ha, hb, cruas_a, cruas_b, casa) -> None:
    """Código, nome, UF e cobertura territorial dos registros que casaram."""
    coluna_a, coluna_b = chave.primeiro[0], chave.segundo[0]
    codigos_a, codigos_b = _texto(a[coluna_a]), _texto(b[coluna_b])
    pares = pd.DataFrame({"chave": ha, "linha": range(len(a)), "a": codigos_a})[casa].merge(
        pd.DataFrame({"chave": hb, "linha_b": range(len(b)), "b": codigos_b}), on="chave")
    diferentes = pares[pares.a != pares.b][["a", "b"]].drop_duplicates()
    resultado["codigos_escritos_diferente"] = len(diferentes)
    resultado["exemplos_codigos_diferentes"] = [f"{x} = {y}" for x, y in
                                                diferentes.head(_EXEMPLOS).values.tolist()]

    for lado, codigos, outros in (("primeiro", codigos_a, codigos_b),
                                  ("segundo", codigos_b, codigos_a)):
        meus = {c[:6] for c in codigos if _valido(c)}
        sem_par = sorted(meus - {c[:6] for c in outros if _valido(c)})
        resultado[lado]["municipios_sem_correspondencia"] = len(sem_par)
        resultado[lado]["exemplos_sem_correspondencia"] = sem_par[:_EXEMPLOS]

    nome = r"(municipality_name|nome_?mun\w*|mun\w*_?nome|munic[ií]pio|noMunicipio\w*)"
    nome_a, nome_b = _coluna(a, nome), _coluna(b, nome)
    resultado["nomes_comparados"] = bool(nome_a and nome_b)
    if nome_a and nome_b:
        juntos = pd.DataFrame({"codigo": pares.a.str[:6], "a": a[nome_a].iloc[pares.linha].to_numpy(),
                               "b": b[nome_b].iloc[pares.linha_b].to_numpy()}).drop_duplicates()
        grafia = juntos[juntos.a != juntos.b]
        outro = grafia[[_nome_simples(x) != _nome_simples(y) for x, y in zip(grafia.a, grafia.b)]]
        resultado["nomes_com_grafia_diferente"] = int(grafia.codigo.nunique())
        resultado["nomes_divergentes"] = int(outro.codigo.nunique())
        resultado["exemplos_nomes_divergentes"] = [
            f"{r.codigo}: {r.a} x {r.b}" for r in outro.head(_EXEMPLOS).itertuples()]

    padrao_uf = r"(uf|sgUf|sigla_uf|estado)"
    for lado, tabela, codigos in (("primeiro", a, codigos_a), ("segundo", b, codigos_b)):
        coluna = _coluna(tabela, padrao_uf)
        if coluna:
            informada = _texto(tabela[coluna]).str.upper()
            esperada = codigos.map(lambda c: _UF_SIGLA[int(c[:2])] if _valido(c) else "")
            resultado[lado]["uf_diferente_do_codigo"] = int(
                ((informada != "") & (esperada != "") & (informada != esperada)).sum())

    todos = {c[:6] for c in codigos_a if _valido(c)}
    casados = {c[:6] for c in codigos_a[casa] if _valido(c)}
    resultado["cobertura"] = {
        _UF_SIGLA[int(uf)]: [len({c for c in casados if c[:2] == uf}),
                             len({c for c in todos if c[:2] == uf})]
        for uf in sorted({c[:2] for c in todos})}


def checagens_da_juncao(r: dict) -> list[list[str]]:
    def linha(ruim: bool, texto: str, nivel: str = "AVISO") -> list[str]:
        return [nivel if ruim else "PASSOU", texto]

    return [
        linha(bool(r["motivos"]), "A junção pode ser feita sem multiplicar linhas.", "FALHOU"),
        linha(r["linhas_harmonizadas"] == 0, "Há pelo menos uma correspondência.", "FALHOU"),
        linha(r["linhas_sem_correspondencia"] > 0, "Toda linha do primeiro tem par."),
        linha(r["linhas_ambiguas"] > 0, "Nenhuma linha com mais de um par.", "FALHOU"),
        linha(r["deixam_de_casar"] > 0, "A harmonização não desfaz correspondências."),
        linha(bool(r["anos_so_no_primeiro"] or r["anos_so_no_segundo"]), "Os períodos coincidem."),
    ]


def relatorio_da_auditoria(r: dict) -> str:
    def anos(lista):
        return ", ".join(lista) or "nenhum"

    linhas = ["AUDITORIA DE INTEGRAÇÃO", "", f"Chave: {r['chave']}.",
              f"Conclusão da junção: {r['veredito']}."]
    linhas += [f"- Por quê: {m}." for m in r["motivos"]] + [f"- Atenção: {a}." for a in r["avisos"]]
    linhas += ["", "CHECAGENS", *[f"- {nivel}: {texto}" for nivel, texto in checagens_da_juncao(r)]]
    for lado in ("primeiro", "segundo"):
        d = r[lado]
        linhas += ["", f"{lado.upper()} ARQUIVO: {d['arquivo']}", f"SHA-256: {d['sha256']}",
                   f"Registros: {d['registros']}.",
                   f"Chaves vazias: {d['chaves_vazias']}. Chaves repetidas: {d['chaves_repetidas']}.",
                   f"Anos: {anos(d['periodo'])}.",
                   "Linhas com a chave alterada pela harmonização: "
                   f"{d['linhas_alteradas_na_harmonizacao']}."]
        if "coluna_municipio" in d:
            linhas += [
                f"Coluna do município: {d['coluna_municipio']} (dígitos: {', '.join(map(str, d['digitos'])) or 'nenhum'}).",
                f"Municípios identificados: {d['municipios']}.",
                f"Códigos ausentes: {d['codigos_ausentes']}. Códigos inválidos: {d['codigos_invalidos']}"
                + (f" ({', '.join(d['exemplos_invalidos'])})." if d["exemplos_invalidos"] else "."),
                f"Municípios sem correspondência no outro: {d['municipios_sem_correspondencia']}"
                + (f" ({', '.join(d['exemplos_sem_correspondencia'])})." if d["exemplos_sem_correspondencia"] else "."),
                f"Granularidade: {d['granularidade']}."]
        if "uf_diferente_do_codigo" in d:
            linhas.append(f"Linhas com UF diferente da UF do código: {d['uf_diferente_do_codigo']}.")
    linhas += [
        "", "CORRESPONDÊNCIAS (linhas do primeiro arquivo)",
        f"Exatas, sem ajuste: {r['linhas_exatas']}.",
        f"Depois da harmonização (um único par): {r['linhas_harmonizadas']}.",
        f"Passam a casar: {r['passam_a_casar']}. Deixam de casar: {r['deixam_de_casar']}.",
        f"Ambíguas (mais de um par no segundo): {r['linhas_ambiguas']}.",
        f"Sem correspondência: {r['linhas_sem_correspondencia']}.",
        f"Anos só no primeiro: {anos(r['anos_so_no_primeiro'])}. Só no segundo: {anos(r['anos_so_no_segundo'])}."]
    if r["municipal"]:
        linhas += ["", "DIVERGÊNCIAS",
                   f"Códigos escritos de forma diferente: {r['codigos_escritos_diferente']}."]
        linhas += [f"- {x}" for x in r["exemplos_codigos_diferentes"]]
        if r["nomes_comparados"]:
            linhas += [f"Municípios com o nome grafado diferente: {r['nomes_com_grafia_diferente']}.",
                       "Diferentes mesmo sem acento, caixa e sigla do estado: "
                       f"{r['nomes_divergentes']}."]
            linhas += [f"- {x}" for x in r["exemplos_nomes_divergentes"]]
        else:
            linhas.append("Nomes: não comparados (um dos arquivos não tem coluna de nome).")
        linhas += ["", "COBERTURA TERRITORIAL (municípios do primeiro que casaram, por estado)"]
        linhas += [f"- {uf}: {casados} de {total}." for uf, (casados, total) in r["cobertura"].items()]
    linhas += ["", "REGRAS", *[f"- {x}" for x in r["regras"]], "",
               f"Parâmetros: {r['parametros']}", "Os arquivos originais não foram alterados."]
    return "\n".join(linhas) + "\n"


def salvar_auditoria(primeiro: str | Path, segundo: str | Path, chave: Chave) -> dict:
    """Grava <primeiro>.auditoria.txt sem sobrescrever e registra no histórico."""
    resultado = auditar(primeiro, segundo, chave)
    arquivo = Path(primeiro).expanduser()
    destino = arquivo.with_name(f"{arquivo.stem}.auditoria.txt")
    numero = 2
    while destino.exists():
        destino = arquivo.with_name(f"{arquivo.stem}.auditoria-{numero}.txt")
        numero += 1
    with destino.open("x", encoding="utf-8", newline="\n") as saida:
        saida.write(relatorio_da_auditoria(resultado))
    record("auditoria", inputs=[primeiro, segundo], outputs=[destino],
           parameters=resultado["parametros"])
    return {"relatorio": str(destino.resolve()), "resultado": resultado}


# ---------------------------------------------------------------- grade município x ano

_ANO_DA_GRADE = r"reference_year|ano|year"
_CODIGO_DA_GRADE = r"municipality_code|codigo_municipio|cod_mun\w*|codigo_ibge|id_municipio"
_NOME_DA_GRADE = r"(municipality_name|nome_?mun\w*|mun\w*_?nome|munic[ií]pio|noMunicipio\w*)"
_DF = "530010"

REGRAS_DA_GRADE = (
    "A grade tem uma linha por município da tabela oficial do IBGE e por ano pedido.",
    "Código de 7 dígitos: precisa estar na tabela. Código de 6: ligado ao de 7 pela tabela. "
    "Nenhum dígito verificador é calculado nem inventado.",
    "Distrito Federal: código de 6 ou 7 dígitos começando por 53 é o município 5300108 "
    "(harmonização contada no relatório).",
    "Chave município + ano repetida dentro de uma fonte é erro: nada é somado.",
    "Ausência fica vazia; nunca vira zero.",
    "Linha sem município ou fora dos anos não entra na grade e é gravada no arquivo "
    ".sem-municipio.csv, com o motivo.",
    "Nome parecido não liga registros. Cobertura não diz que o valor está certo.",
)


def _tabela_oficial(caminho: str | Path) -> pd.DataFrame:
    tabela = ler_como_texto(caminho)
    tabela.columns = tabela.columns.map(str)
    faltam = {"municipality_code", "municipality_name", "uf"} - set(tabela.columns)
    codigos = _texto(tabela["municipality_code"]) if not faltam else pd.Series(dtype=str)
    if faltam or not len(codigos) or not codigos.str.fullmatch(r"\d{7}").all() \
            or codigos.duplicated().any() or codigos.str[:6].duplicated().any():
        raise DataValidationError(
            "A tabela de municípios precisa das colunas municipality_code (7 dígitos, sem "
            "repetir), municipality_name e uf. Use: indicia baixar municipios.")
    return tabela[["municipality_code", "municipality_name", "uf"]].assign(
        municipality_code=codigos)


def _ligar(codigos: pd.Series, oficial: pd.DataFrame) -> tuple[pd.Series, dict, pd.Series]:
    """Código de 7 dígitos de cada linha, contagem por regra e motivo das que ficaram de fora."""
    de_sete = set(oficial.municipality_code)
    de_seis = {c[:6]: c for c in de_sete}
    df = de_seis.get(_DF)
    ligado, motivo = [], []
    contagem = {"codigos_exatos": 0, "de_6_para_7": 0, "distrito_federal": 0,
                "codigos_ausentes": 0, "codigos_invalidos": 0, "sem_correspondencia": 0}
    for codigo in codigos:
        destino, por_que = "", ""
        if codigo == "":
            contagem["codigos_ausentes"] += 1
            por_que = "sem código"
        elif not _valido(codigo):
            contagem["codigos_invalidos"] += 1
            por_que = "código inválido"
        elif codigo in de_sete:
            destino = codigo
            contagem["codigos_exatos"] += 1
        elif len(codigo) == 6 and codigo in de_seis and not (codigo == _DF):
            destino = de_seis[codigo]
            contagem["de_6_para_7"] += 1
        elif codigo.startswith("53") and df:
            destino = df
            contagem["distrito_federal"] += 1
        else:
            contagem["sem_correspondencia"] += 1
            por_que = "código fora da tabela do IBGE"
        ligado.append(destino)
        motivo.append(por_que)
    return (pd.Series(ligado, index=codigos.index), contagem,
            pd.Series(motivo, index=codigos.index))


def _abrir_colunas(tabela: pd.DataFrame, chaves: list[str], separar: str) -> pd.DataFrame:
    """Cada categoria vira uma coluna por valor; repetição dentro da categoria é erro."""
    nome = f"{separar}_codigo" if f"{separar}_codigo" in tabela.columns else separar
    ignorar = {nome, f"{separar}_nome", *chaves}
    valores = [c for c in tabela.columns if c not in ignorar
               and not re.fullmatch(_NOME_DA_GRADE + "|uf", c, re.IGNORECASE)]
    if tabela.duplicated([*chaves, nome]).any():
        raise DataValidationError(f"A chave município + ano + {nome} se repete.")
    aberta = tabela.pivot(index=chaves, columns=nome, values=valores)
    aberta.columns = [f"{v}_{c}" for v, c in aberta.columns]
    # linhas sem código não entram no pivot com nome: a fonte fica registrada no relatório
    extras = [c for c in tabela.columns if re.fullmatch(_NOME_DA_GRADE + "|uf", c, re.IGNORECASE)]
    aberta = aberta.reset_index()
    if extras:
        aberta = aberta.merge(tabela[[*chaves, *extras]].drop_duplicates(chaves), on=chaves,
                              how="left")
    return aberta.astype("string").fillna("")


def montar_grade(municipios: str | Path, fontes: list[str | Path], anos: list[int],
                 saida: str | Path, *, separar: str | None = None) -> dict:
    """Junta várias fontes numa grade município x ano, com auditoria e nada escondido."""
    destino = Path(saida).expanduser()
    if destino.suffix.lower() != ".csv":
        raise DataValidationError("O arquivo de saída deve terminar em .csv.")
    relatorio = destino.with_name(f"{destino.stem}.auditoria.txt")
    fora_csv = destino.with_name(f"{destino.stem}.sem-municipio.csv")
    for arquivo in (destino, relatorio, fora_csv):
        if arquivo.exists():
            raise DataValidationError(f"O arquivo de saída já existe: {arquivo}")
    if not fontes or not anos:
        raise DataValidationError("Informe os arquivos e os anos.")
    oficial = _tabela_oficial(municipios)
    anos_texto = [str(a) for a in sorted(set(anos))]
    grade = oficial.merge(pd.DataFrame({"reference_year": anos_texto}), how="cross")
    chave = ["municipality_code", "reference_year"]
    resumos, fora, usados = [], [], set(grade.columns)
    colunas_da_fonte: list[dict[str, str]] = []
    for caminho in fontes:
        nome_arquivo = Path(caminho).name
        tabela = ler_como_texto(caminho)
        tabela.columns = tabela.columns.map(str)
        codigo = _coluna(tabela, _CODIGO_DA_GRADE)
        if codigo is None:
            raise DataValidationError(f"{nome_arquivo}: não há coluna com o código do município.")
        ano = _coluna(tabela, _ANO_DA_GRADE)
        nome = _coluna(tabela, _NOME_DA_GRADE)
        sigla = _coluna(tabela, "uf")
        originais = len(tabela)
        ligado, contagem, motivo = _ligar(_texto(tabela[codigo]), oficial)
        if ano:
            fora_do_periodo = (motivo == "") & ~_texto(tabela[ano]).isin(anos_texto)
            motivo = motivo.mask(fora_do_periodo, "ano fora da grade")
        entra = motivo == ""
        if (~entra).any():
            fora.append(tabela[~entra].assign(_arquivo=nome_arquivo, _motivo=motivo[~entra]))
        dentro = tabela[entra].copy()
        dentro["_codigo"] = ligado[entra]
        resumo = {"arquivo": nome_arquivo, "sha256": identify(caminho).sha256,
                  "registros": originais, "entraram": int(entra.sum()),
                  "ficaram_de_fora": int((~entra).sum()), **contagem,
                  "fora_do_periodo": int((motivo == "ano fora da grade").sum()),
                  "municipios": int(dentro["_codigo"].nunique()),
                  "anos": sorted(set(_texto(dentro[ano]))) if ano else [],
                  "granularidade": "município e ano" if ano else "município (vale para todos os anos)"}
        nomes_oficiais = oficial.set_index("municipality_code")
        if nome:
            esperado = dentro["_codigo"].map(nomes_oficiais.municipality_name)
            informado = _texto(dentro[nome])
            diferente = pd.Series([_nome_simples(a) != _nome_simples(b)
                                   for a, b in zip(informado, esperado)], index=dentro.index,
                                  dtype=bool)
            resumo["nomes_divergentes"] = int(dentro["_codigo"][diferente].nunique())
            resumo["exemplos_nomes"] = list(dict.fromkeys(
                f"{c}: {a} x {b}" for c, a, b in zip(dentro["_codigo"][diferente],
                                                     informado[diferente], esperado[diferente])
            ))[:_EXEMPLOS]
        if sigla:
            informada = _texto(dentro[sigla]).str.upper()
            esperada = dentro["_codigo"].map(nomes_oficiais.uf)
            resumo["uf_divergente"] = int(((informada != "") & (informada != esperada)).sum())
        dentro = dentro.drop(columns=[c for c in (codigo, ano, nome, sigla) if c])
        dentro = dentro.rename(columns={"_codigo": "municipality_code"})
        chaves = ["municipality_code"]
        if ano:
            dentro["reference_year"] = _texto(tabela.loc[dentro.index, ano])
            chaves = chave
        abrir = next((n for n in (separar or "").split(",") if n.strip() and (
            n.strip() in dentro.columns or f"{n.strip()}_codigo" in dentro.columns)), None)
        if abrir:
            dentro = _abrir_colunas(dentro, chaves, abrir.strip())
        repetidas = dentro.duplicated(chaves)
        if repetidas.any():
            exemplo = " ".join(dentro.loc[repetidas, chaves].iloc[0])
            raise DataValidationError(
                f"{nome_arquivo}: a chave {' + '.join(chaves)} se repete (ex.: {exemplo}). "
                "Deixe uma linha por chave, ou use --separar na coluna que distingue as linhas.")
        nomes = {}
        for coluna in dentro.columns:
            if coluna in chaves:
                continue
            novo, numero = coluna, 2
            while novo in usados:
                novo, numero = f"{coluna}_{numero}", numero + 1
            usados.add(novo)
            nomes[coluna] = novo
        grade, _ = merge_explicit(grade, dentro.rename(columns=nomes), on=chaves, how="left",
                                  validate="many_to_one", require_all_matches=False)
        casados = set(dentro["municipality_code"])
        resumo["cobertura"] = {
            sigla_uf: [int(grupo.isin(casados).sum()), int(len(grupo))]
            for sigla_uf, grupo in oficial.groupby("uf").municipality_code}
        resumo["municipios_sem_correspondencia"] = int(
            (~oficial.municipality_code.isin(casados)).sum())
        colunas_da_fonte.append(nomes)
        resumos.append(resumo)

    grade = grade.sort_values(chave).reset_index(drop=True)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("x", encoding="utf-8", newline="") as arquivo:
        grade.to_csv(arquivo, index=False)
    saidas = [destino]
    if fora:
        with fora_csv.open("x", encoding="utf-8", newline="") as arquivo:
            pd.concat(fora, ignore_index=True).to_csv(arquivo, index=False)
        saidas.append(fora_csv)

    checagens = _checar_grade(grade, ler_como_texto(destino), resumos, len(oficial), anos_texto)
    resultado = {"saida": str(destino.resolve()), "linhas": int(len(grade)),
                 "municipios_oficiais": int(len(oficial)), "anos": anos_texto,
                 "fontes": resumos, "checagens": checagens,
                 "situacao": _situacao(checagens),
                 "sha256": identify(destino).sha256,
                 "tabela_oficial": {"arquivo": Path(municipios).name,
                                    "sha256": identify(municipios).sha256},
                 "parametros": {"anos": anos_texto, "separar": separar,
                                "arquivos": [Path(f).name for f in fontes]},
                 "sem_municipio": str(fora_csv.resolve()) if fora else ""}
    with relatorio.open("x", encoding="utf-8", newline="\n") as arquivo:
        arquivo.write(relatorio_da_grade(resultado))
    saidas.append(relatorio)
    resultado["relatorio"] = str(relatorio.resolve())
    record("grade", inputs=[municipios, *fontes], outputs=saidas,
           parameters={**resultado["parametros"], "situacao": resultado["situacao"]})
    return resultado


def _checar_grade(grade, relida, resumos, municipios, anos) -> list[list[str]]:
    """Cada linha: [PASSOU | AVISO | FALHOU, o que foi conferido]."""
    def linha(ruim: bool, texto: str, nivel: str = "FALHOU") -> list[str]:
        return [nivel if ruim else "PASSOU", texto]

    texto = grade.astype("string").fillna("").reset_index(drop=True)
    relida = relida.astype("string").fillna("")
    igual = list(texto.columns) == list(map(str, relida.columns)) and texto.shape == relida.shape \
        and bool((texto.to_numpy() == relida.to_numpy()).all())
    checagens = [
        linha(not igual, "O CSV gravado, relido, é igual à tabela montada."),
        linha(len(grade) != municipios * len(anos),
              f"A grade tem {municipios} municípios x {len(anos)} anos, sem multiplicar linhas."),
        linha(bool(grade.duplicated(["municipality_code", "reference_year"]).any()),
              "Nenhuma chave município + ano repetida."),
    ]
    for r in resumos:
        a = r["arquivo"]
        checagens.append(linha(r["entraram"] == 0, f"{a}: pelo menos uma linha entrou na grade."))
        checagens.append(linha(r["entraram"] + r["ficaram_de_fora"] != r["registros"],
                               f"{a}: toda linha entrou ou foi gravada com o motivo."))
        checagens.append(linha(r["ficaram_de_fora"] > 0,
                               f"{a}: {r['ficaram_de_fora']} linhas fora da grade.", "AVISO"))
        checagens.append(linha(r["municipios_sem_correspondencia"] > 0,
                               f"{a}: {r['municipios_sem_correspondencia']} municípios oficiais "
                               "sem dado.", "AVISO"))
        uf, nomes = r.get("uf_divergente", 0), r.get("nomes_divergentes", 0)
        checagens.append(linha(bool(uf), f"{a}: {uf} linhas com UF diferente da do código."
                               if uf else f"{a}: UF informada igual à do código.", "AVISO"))
        checagens.append(linha(bool(nomes), f"{a}: {nomes} municípios com nome diferente do oficial."
                               if nomes else f"{a}: nomes iguais aos oficiais.", "AVISO"))
        if r["anos"]:
            faltam = [x for x in anos if x not in r["anos"]]
            checagens.append(linha(bool(faltam), f"{a}: todos os anos pedidos "
                                   f"(faltam: {', '.join(faltam) or 'nenhum'}).", "AVISO"))
    return checagens


def _situacao(checagens: list[list[str]]) -> str:
    niveis = {n for n, _ in checagens}
    return "FALHOU" if "FALHOU" in niveis else "AVISO" if "AVISO" in niveis else "PASSOU"


def relatorio_da_grade(r: dict) -> str:
    linhas = ["AUDITORIA DE INTEGRAÇÃO — grade município x ano", "",
              f"Situação geral: {r['situacao']}.",
              f"Grade: {r['linhas']} linhas ({r['municipios_oficiais']} municípios, anos "
              f"{', '.join(r['anos'])}).",
              f"SHA-256 da grade: {r['sha256']}",
              f"Tabela oficial: {r['tabela_oficial']['arquivo']} "
              f"(SHA-256 {r['tabela_oficial']['sha256']})",
              "", "CHECAGENS", *[f"- {nivel}: {texto}" for nivel, texto in r["checagens"]]]
    for f in r["fontes"]:
        linhas += [
            "", f"FONTE: {f['arquivo']}", f"SHA-256: {f['sha256']}",
            f"Registros: {f['registros']}. Entraram: {f['entraram']}. Ficaram de fora: "
            f"{f['ficaram_de_fora']}.",
            f"Municípios identificados: {f['municipios']}. Granularidade: {f['granularidade']}.",
            f"Anos: {', '.join(f['anos']) or 'sem coluna de ano'}.",
            f"Correspondências exatas: {f['codigos_exatos']}. Após harmonização: de 6 para 7 "
            f"dígitos {f['de_6_para_7']}, Distrito Federal {f['distrito_federal']}.",
            f"Códigos ausentes: {f['codigos_ausentes']}. Inválidos: {f['codigos_invalidos']}. "
            f"Sem correspondência: {f['sem_correspondencia']}. Fora do período: "
            f"{f['fora_do_periodo']}."]
        if "uf_divergente" in f:
            linhas.append(f"Linhas com UF diferente da do código: {f['uf_divergente']}.")
        if "nomes_divergentes" in f:
            linhas.append(f"Municípios com nome diferente do oficial: {f['nomes_divergentes']}.")
            linhas += [f"- {x}" for x in f["exemplos_nomes"]]
        linhas.append("Cobertura por estado (municípios com dado / oficiais): " + "; ".join(
            f"{uf} {a}/{b}" for uf, (a, b) in f["cobertura"].items()) + ".")
    if r["sem_municipio"]:
        linhas += ["", f"Linhas fora da grade: {Path(r['sem_municipio']).name}"]
    linhas += ["", "REGRAS", *[f"- {x}" for x in REGRAS_DA_GRADE], "",
               f"Parâmetros: {r['parametros']}", "Os arquivos originais não foram alterados."]
    return "\n".join(linhas) + "\n"


def nome_de_saida(primeiro: str | Path) -> Path:
    arquivo = Path(primeiro).expanduser()
    destino = arquivo.with_name(f"{arquivo.stem}.junto.csv")
    numero = 2
    while destino.exists():
        destino = arquivo.with_name(f"{arquivo.stem}.junto-{numero}.csv")
        numero += 1
    return destino


__all__ = ["Chave", "montar_grade", "relatorio_da_grade", "auditar", "salvar_auditoria", "chaves_candidatas", "diagnosticar", "juntar", "nome_de_saida", "sugerir",
           "telas_da_juncao"]
