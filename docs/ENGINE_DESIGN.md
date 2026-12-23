# INDICIA como motor de evidência — desenho 0.3

Este documento descreve o que existe nesta branch (`engine-0.3`) e para onde o motor vai. Só está
descrito como "existe" o que tem teste automatizado.

## Ideia central
Uma pergunta de pesquisa entra; o motor busca os dados, junta com auditoria, roda as análises em
mais de uma especificação, diz quais achados resistem, e entrega texto de métodos e pacote de
reprodução. Nada é baixado em silêncio, nada é decidido pelo motor: o autor escolhe a pergunta e o rumo.

## O que existe (testado)
- **Fontes com cache** (`sources.py`): `DataStore` guarda cada arquivo bruto com URL, parâmetros, data e
  SHA-256; `offline=True` usa só o cache; arquivo alterado depois do registro é recusado.
  `SidraQuery` e `fetch_sidra` consultam qualquer tabela/variável/período do SIDRA, validam o cabeçalho
  e contam o que foi descartado. `read_local_source` usa arquivos que o usuário já tem (saídas do
  EXPVIDA, mosaico-sus, PySUS) sem copiá-los, só registrando o hash.
- **Descoberta com robustez** (`discovery.py`): `robust_outliers` roda três especificações (OLS, OLS sem
  o 1% mais populoso, regressão robusta de Huber) e usa a estabilidade de decisão da camada 0.1 para
  dizer quais unidades ficam fora da curva em *todas*. Primeira ponte entre as camadas 0.1 e 0.2.
- **Texto de apoio** (`manuscript.py`): métodos, resultados, limitações e disponibilidade de dados
  gerados só do relatório, com conferência objetiva do que falta (`readiness_checks`).
- **Varredura de hipóteses** (`scan.py`): `association_scan` testa todos os pares numéricos, conta os testes, corrige por múltiplos testes (Benjamini-Hochberg) e só chama de robusto o que sobrevive a aparar extremos, metades aleatórias e bootstrap. Ligada ao `run_study(scan=True)`.
- **Estudo de ponta a ponta** (`study.py`, `package.py`): `run_study` recebe os dados integrados e entrega regressão, descoberta robusta, relatório, texto de apoio e um `.zip` de reprodução (relatório, conferência, SHA256SUMS, LEIAME, dados), pronto para depositar no Zenodo.
- **Correções da auditoria**: cardinalidade da junção, infinito/booleano no esquema, código IBGE com
  prefixo de UF, exclusões contadas, hashes sem colisão, impressão digital independente da versão do
  Python, e a elasticidade do PIB total, que separa o efeito mecânico do PIB per capita.
- **Demonstração offline**: `python -m indicia.demo --offline --output <pasta>` reexecuta a análise
  só com o cache.

- **Módulo imobiliário e financeiro** (`real_estate/`): validação de anúncios, deflação pelo IPCA, indicadores, painel, preço hedônico, cenários e sensibilidade, e o piloto de juros, crédito e preços com séries do IBGE e do Banco Central. Contrato em `docs/real_estate/`.

## Como os outros projetos entram (adaptadores, sem copiar código)
- **mosaico-sus / EXPVIDA**: entram por `read_local_source` com as tabelas já produzidas. O INDICIA não
  recalcula tábua de vida; ele testa a robustez e produz a ficha de proveniência.
- **PySUS**: futuro adaptador opcional para SIM, SIH e população do DATASUS, gravando no mesmo
  `DataStore` (mesmo manifesto, mesmo hash).
- **territorio-sus / mosaico-territorial**: consomem o relatório de robustez para anexar a cada
  indicador o laudo de estabilidade.
- **Evidentia**: a ideia é a mesma (robustez, incerteza e validação). Fica como parte do INDICIA, sem
  repositório separado.

## Próximos passos (não existem ainda)
1. Adaptador DATASUS/PySUS com cache e hash.
2. Outras especificações no `discovery`: modelos com covariáveis declaradas e bootstrap por unidade.
3. Conferência por tipo de estudo (STROBE, RECORD) dentro do pacote.
4. Lista de conferência por tipo de estudo (STROBE, RECORD) preenchida a partir do relatório.
5. Teste de compatibilidade nas versões 3.10 a 3.13 e dependências fixadas no CI.

## Limites
Associação não é causa; resíduo alto não é prioridade verdadeira; frequência de seleção descreve só os
cenários fornecidos; o texto gerado é rascunho técnico e o autor o revisa.
