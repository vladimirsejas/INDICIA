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


def relatorio_da_auditoria(r: dict) -> str:
    def anos(lista):
        return ", ".join(lista) or "nenhum"

    linhas = ["AUDITORIA DE INTEGRAÇÃO", "", f"Chave: {r['chave']}.",
              f"Conclusão da junção: {r['veredito']}."]
    linhas += [f"- Por quê: {m}." for m in r["motivos"]] + [f"- Atenção: {a}." for a in r["avisos"]]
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


def nome_de_saida(primeiro: str | Path) -> Path:
    arquivo = Path(primeiro).expanduser()
    destino = arquivo.with_name(f"{arquivo.stem}.junto.csv")
    numero = 2
    while destino.exists():
        destino = arquivo.with_name(f"{arquivo.stem}.junto-{numero}.csv")
        numero += 1
    return destino


__all__ = ["Chave", "auditar", "salvar_auditoria", "chaves_candidatas", "diagnosticar", "juntar", "nome_de_saida", "sugerir",
           "telas_da_juncao"]
