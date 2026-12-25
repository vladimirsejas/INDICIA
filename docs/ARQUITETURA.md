# INDICIA como um rio: auditoria e arquitetura

Auditoria feita em 25/12/2026 sobre a `main` (commit 7170862), lendo o código. Nada foi alterado no programa.

## A frase que manda

**Da pergunta ao número, com comprovante.** Todo módulo precisa levar água a esse rio. O que não leva fica em um afluente separado, depois da foz, para quem quiser ir além.

    PERGUNTA -> FONTE -> BUSCA -> COMPROVANTE -> JUNÇÃO -> RESPOSTA  -> (estudo, opcional)
    conversa    catálogo  conectores  proveniência   tabelas   número     análise e pacote

## O que já está bom

Os conectores (IBGE, Banco Central, Ipea, DATASUS) têm um formato comum de resultado. O cache guarda o SHA-256 e recusa arquivo alterado. A gravação é atômica e não sobrescreve. Os testes rodam sem internet. A direção de dependências descrita em `docs/ARCHITECTURE.md` é correta: o problema é que o código não a segue.

## As arestas, da mais grave para a menor

**1. O rio se parte antes da foz.** O assistente baixa a população na coluna `populacao` e o PIB na coluna `pib`. A análise (`research.py`, `discovery.py`) exige `population` e `gdp_per_capita_brl`. Testado: entregar à análise a tabela com os nomes do assistente dá erro. Cerca de 1.000 das 3.457 linhas do pacote (análise, decisão, texto e pacote) não têm comando nem pergunta no assistente; só quem programa chega a elas.

**2. A água corre para trás.** O assistente chama a linha de comando (`cli.main`), captura o texto impresso e procura um JSON dentro dele. A linha de comando, por sua vez, importa o assistente. É um círculo. Um aviso impresso a mais pode quebrar o assistente.

**3. O catálogo guarda comandos em forma de texto.** O assistente corta a frase `indicia baixar ibge --tabela ...` em pedaços para saber o que fazer. Os parâmetros deveriam ser campos.

**4. Não existe um vocabulário único.** Falta um contrato de nomes para as colunas: código da cidade, nome, UF, ano, valor, unidade. Sem ele, cada junção é um caso especial.

**5. O assistente faz coisas demais.** São cerca de 580 linhas: conversa, interpretação de texto, download, contagem por cidade.

**6. Repetições e nomes confusos.** O aviso de privacidade e a confirmação existem duas vezes. O SHA-256 é calculado de várias formas. Há `sidra.py` e `connectors/sidra.py`. `validation.py` só audita cenários. Há `baixar` e `download`. Mensagens misturam português e inglês. A versão é 0.2.0 e o identificador de rede diz 0.3.

**7. Informação desatualizada.** O catálogo marca SIM e SINASC como não testados ao vivo, mas houve downloads reais em 24 e 25/12/2026. A pasta `docs` tem anotações de passagem antigas.

**8. Prazo.** `connectors/bcb.py` diz que a fonte precisa ser revalidada antes de **15/01/2027**. Não verifiquei o que muda nessa data.

## O desenho

    conversa (assistente, Colab)     linha de comando
                  \                    /
                        fluxo.py            adquirir, juntar, responder
                  /           |          \
            catálogo     conectores     tabelas (colunas com nomes únicos)
                  \           |          /
              base: rede, cache, comprovante

    estudo/  (análise, robustez, texto, pacote) só lê o que o fluxo entrega

Regra única: a água só desce. Quem está em cima chama quem está embaixo, nunca o contrário. Nenhum módulo lê texto impresso por outro.

## A obra, em cinco etapas pequenas

Cada etapa é um Pull Request, com os testes passando, sem apagar o que os usuários já usam.

1. **Desentupir.** Criar `fluxo.py`, usado pelo assistente e pela linha de comando. Desfaz o círculo. Quem usa não nota diferença.
2. **Um catálogo de verdade.** Parâmetros em campos, sem comandos em texto.
3. **A mesma língua e a primeira ponte.** Nomes únicos de colunas e a primeira junção automática: mortes ou nascimentos por mil habitantes de uma cidade, comparados com o estado. Avisos obrigatórios: a população é a do Censo 2022, e cidade com mais idosos tem mais mortes, então a taxa não mede a qualidade do atendimento.
4. **Separar o assistente.** Uma parte entende a frase, outra conduz a conversa.
5. **A foz.** Mover a análise para `indicia/estudo/`, ligá-la às tabelas do fluxo, limpar repetições e documentos antigos. Só então versão 0.3.0 e Zenodo.

## Como saber que ficou coeso

Uma pessoa que não programa faz uma pergunta sobre a própria cidade, recebe um número, sabe de onde ele veio e consegue repetir. E um programador abre o repositório e entende o caminho lendo os nomes das pastas.
