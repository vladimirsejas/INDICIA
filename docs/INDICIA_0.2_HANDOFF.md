# INDICIA 0.2 — Implementação funcional de dados e investigação

## Estado inicial
A implementação foi iniciada sobre feature/scientific-engine-foundation (commit 521d1f54d2aea21f2e22f8f09e57a85611ec9544). A branch main não foi alterada. O PR #1 da fundação 0.1 foi preservado.

## Entregas desta branch
- Catálogo inicial com metadados explícitos para duas tabelas IBGE SIDRA, DATASUS e IPEAData.
- Cliente de download opt-in para duas extrações municipais do IBGE SIDRA (população Censo 2022 e PIB municipal 2022).
- Leitura CSV/Parquet via pandas.
- Validação de esquema, auditoria de ausências e duplicidades.
- Validação estrita de códigos municipais IBGE de sete dígitos; nenhum preenchimento automático de zeros.
- Junções explícitas, cardinalidade declarada e relatório de chaves não correspondentes.
- Transformação derivada documentada: PIB municipal (mil reais) × 1.000 / população.
- Regressão OLS log-log com covariância robusta HC3, em dois cenários: todos os municípios válidos e exclusão do 1% mais populoso.
- Relatório Markdown e JSON com fontes, pergunta, critérios, transformações, estimativas calculadas, comparação de cenários, limitações e SHA-256 dos arquivos de entrada.

## Demonstração
Executar:
    python -m pip install -e ".[test]"
    python -m indicia.demo --output artifacts/indicia-demo

A demonstração consulta a API pública SIDRA do IBGE em tempo de execução. Requer conexão à internet. Não há dados sintéticos no fluxo de demonstração; os dados sintéticos usados em testes estão identificados apenas nos testes.

## Decisões e limites científicos
- A regressão é exploratória, ecológica e transversal. Não identifica efeitos causais.
- PIB a preços correntes não representa renda domiciliar nem bem-estar.
- HC3 não corrige confundimento, erro de mensuração ou dependência espacial.
- A comparação do coeficiente descreve sensibilidade à exclusão dos municípios acima do percentil 99 de população; não é intervalo de confiança entre métodos.
- Registros ausentes e símbolos não numéricos retornados pelo SIDRA são excluídos da extração e precisam ser considerados na interpretação.
- A chave territorial é validada estritamente como código municipal IBGE de sete dígitos.
- O catálogo DATASUS/IPEA registra fontes institucionais; não implementa coleta automática indiscriminada dessas bases.
- DuckDB não foi introduzido: pandas é suficiente para a demonstração local.

## Dependências
pandas, pyarrow e statsmodels; pytest para testes. CSV e Parquet são aceitos pelo leitor.

## Validação
Os testes desta branch devem ser considerados pendentes até a conclusão do GitHub Actions. Nenhum resultado de teste local é alegado neste documento.

## Transferência para Claude Code
Revisar a implementação em modo técnico: contrato SIDRA e valores retornados; consistência de códigos; cardinalidade e cobertura das junções; cálculo de PIB per capita; especificação OLS e interpretação HC3; reprodutibilidade do manifesto; execução com e sem rede. Não modificar main, não fazer merge e não substituir a fundação 0.1.
