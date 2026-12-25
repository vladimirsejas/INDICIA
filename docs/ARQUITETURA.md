# INDICIA: auditoria arquitetural

Base: `main`, commit `71708621642b1e2b7421192a76a276d48b1ec3fe`. Somente leitura do programa: este documento é a única mudança. Data: 25/12/2026.

A frase que orienta o desenho: **da pergunta ao número, com comprovante**.

## 1. Arquitetura atual

Três áreas em um pacote plano: aquisição, preparação e análise. 219 testes passam e o `ruff --select F` não aponta erros. Os testes rodam sem rede, portanto **não** validam as instituições reais.

    AQUISIÇÃO    assistente -> cli -> connectors -> sources (DataStore) -> acquisition (rede)
                                  \-> acquisition (DownloadManager, só no comando `download`)
    PREPARAÇÃO   data (ler, validar, juntar)      usada por cli (inspecionar/converter) e demo
    ANÁLISE      demo -> study -> research, discovery, scan -> package -> manuscript, reporting
    BASE         models, scenarios, comparison, decisions, validation, provenance

A preparação e a análise só se encontram em `demo.py`, escrito para população e PIB per capita.

## 2. Mapa de dependências

```mermaid
graph TD
  assistente --> catalog
  assistente --> cli
  assistente --> datasus[connectors.datasus]
  cli -. importação tardia .-> assistente
  cli --> connectors
  cli --> datasus
  cli --> data
  cli --> acquisition
  cli --> sources
  connectors --> sources
  datasus --> sources
  sources --> acquisition
  sources --> data
  sources --> provenance
  demo --> study
  demo --> data
  demo --> sources
  demo --> sidra
  study --> research
  study --> discovery
  study --> scan
  study --> package
  research --> provenance
  research --> reporting
  package --> manuscript
  package --> reporting
  discovery --> scenarios
  discovery --> comparison
  discovery --> decisions
  discovery --> validation
  scenarios --> models
  comparison --> models
  validation --> models
```

O único ciclo é `assistente` ↔ `cli`. O grafo de chamadas por função está no apêndice.

## 3. Fluxos de informação

```mermaid
sequenceDiagram
  participant P as Pessoa
  participant A as assistente
  participant C as cli
  participant F as conector
  participant S as DataStore
  participant R as fonte
  P->>A: pergunta
  A->>C: main([...]) como se fosse o terminal
  C->>F: fetch(...)
  F->>S: get(chave, fetcher)
  S->>R: só se não houver cache
  R-->>S: bytes, SHA-256 e manifesto
  S-->>F: arquivo
  F-->>C: ConnectorResult
  C-->>A: CSV, .origem.json e um JSON impresso na tela
  A-->>P: caminho do arquivo
```

| Conector | Entrada | Caminho | Saída |
|---|---|---|---|
| IBGE SIDRA | tabela, variável, período, nível, território | `fetch_sidra` + `parse_sidra_payload`; conta o que descartou | código, nome, valor, ano |
| Banco Central | código, início, fim | JSON do SGS; datas entram no endereço sem validação | `date`, `value` |
| Ipeadata | código da série (validado) | metadados e valores paginados, link restrito ao domínio oficial | `date`, `value`, território |
| DATASUS SIM/SINASC | UF, ano | PySUS; recusa arquivo de outra UF ou ano; guarda Parquet | microdados originais |

**Armazenamento e proveniência.** `DataStore` grava `raw/<fonte>/<chave>.<ext>` e `manifest.json` com SHA-256; recusa arquivo alterado. `cli._save_connector_result` grava o CSV e o `.origem.json`. `DownloadManager` transmite em blocos com limite de tamanho e devolve um recibo, sem manifesto. Os dois usam a mesma política de repetição, mas têm contratos diferentes.

**Preparação.** `read_dataset` detecta formato, separador e codificação; `validate_schema`, `audit_frame`, `normalize_municipality_codes` e `merge_explicit` registram cada transformação. O assistente não usa nenhuma delas.

**Ciência.** `run_study` exige `population` e `gdp_per_capita_brl`: roda OLS, procura casos fora do padrão em três especificações, opcionalmente varre associações e gera relatório, texto e ZIP.

## 4. Contratos por camada

| Camada | Recebe | Entrega | Situação |
|---|---|---|---|
| Catálogo | palavra | `DatasetRecord` | parâmetros escondidos em `download_command` (texto) |
| Conector | parâmetros | `ConnectorResult` | bom; nomes de colunas variam por fonte |
| Armazenamento | chave + função de busca | `CachedFile` | sem validação da chave, trava ou validade |
| Preparação | DataFrame | DataFrame + `Transformation` | bom e pouco usado |
| Análise | DataFrame + metadados | relatório | presa a duas colunas |
| Interface | texto | arquivos | uma interface chama a outra |

## 5. Riscos, por prioridade

Os itens marcados como **reproduzido** foram executados nesta auditoria.

| Prioridade | Risco | Evidência |
|---|---|---|
| Alta | O pacote de reprodução perde arquivos de mesmo nome: entra só o último, mas o relatório registra o hash dos dois | reproduzido (`package.py`, a verificação de duplicados nunca dispara) |
| Alta | Nada garante que a tabela analisada veio dos arquivos cujo hash foi registrado | reproduzido: 60 linhas analisadas, arquivos com uma letra, sem erro |
| Alta | `run_study` deixa de fora do pacote, sem avisar, arquivos com 50 MB ou mais | leitura de `study.py` |
| Alta | Gravações simultâneas no mesmo cache perdem registros | reproduzido: de 12 gravações, 11 sumiram do manifesto em cada uma de 5 rodadas; o que some é baixado de novo |
| Média | A chave do cache aceita `..` e grava fora da pasta | reproduzido pela API `DataStore`; pela linha de comando depende do que a própria pessoa digita em `--tabela` |
| Média | O cache nunca vence: dado atualizado na fonte não chega | reproduzido |
| Média | Memória: arquivo de 41 MB (tabela de 54 MB) chegou a 610 MB na leitura | reproduzido com `tracemalloc` |
| Média | Conectores leem a resposta inteira, sem limite de tamanho | leitura de `fetch_url_bytes` |
| Média | A consulta ao Banco Central pede revalidação antes de 15/01/2027 | anotação no código; a mudança na fonte não foi verificada |
| Média | Análise e downloads não se conectam (`populacao`/`pib` contra `population`/`gdp_per_capita_brl`) | reproduzido |
| Baixa | Importar o assistente carrega o `statsmodels` (1,3 s neste ambiente) | reproduzido; `__init__.py` importa tudo |
| Baixa | Documentos e catálogo desatualizados; versões 0.2.0 e 0.3 convivem | leitura |

## 6. Arquitetura de destino

Monólito modular, com poucas pastas. Doze áreas em doze pastas seria excesso para cerca de 3.500 linhas.

    indicia/
      contratos.py      nomes de colunas, ConnectorResult, recibo
      catalogo/         registros com parâmetros em campos
      fontes/           conectores
      armazenamento/    rede, cache, manifesto, gravação de arquivos
      preparo/          ler, validar, juntar
      estudo/           cenários, estabilidade, análises, relatório, pacote
      fluxo.py          casos de uso: procurar, adquirir, juntar, responder
      interfaces/       linha de comando, assistente (Colab usa o assistente)

Regra: interfaces -> fluxo -> (catálogo, fontes, preparo, estudo) -> armazenamento -> contratos. Fontes não conhecem interfaces; o estudo não conhece linha de comando nem assistente. Os módulos antigos continuam existindo como atalhos, e a API exportada em `indicia` não muda.

O motor genérico (cenários, comparação, decisões) fica separado da análise específica de PIB, que passa a ser um estudo entre outros.

## 7. Migração em etapas

Cada etapa é um Pull Request próprio, revertível.

0. **Consertar a integridade** (antes de mover qualquer arquivo): nomes repetidos no ZIP, aviso de arquivo omitido, validação da chave e trava do manifesto.
1. **`fluxo.py`**: assistente e linha de comando passam a usar o mesmo caminho; acaba o ciclo.
2. **Catálogo com campos.**
3. **Nomes comuns de colunas e a primeira junção**: taxa de mortes ou nascimentos por mil habitantes, com aviso sobre Censo 2022 e idade da população.
4. **Dividir o assistente** em entender a frase e conduzir a conversa.
5. **Mover o estudo**, ligar a análise às tabelas do fluxo e amarrar a proveniência (hash do próprio DataFrame).
6. **Desempenho e validade do cache**, documentos e versão.

## 8. Testes de regressão

| Antes da etapa | Teste que precisa existir |
|---|---|
| 0 | um teste que falha hoje para cada item consertado |
| 1 | mesmos arquivos e mesmo `.origem.json` (fora data e caminho) pelo assistente e pela linha de comando |
| 2 | cada registro do catálogo produz a mesma consulta de hoje |
| 3 | junção com código faltando ou repetido; conta da taxa conferida à mão |
| 4 | as conversas completas de `test_assistente_personas.py` |
| 5 | relatório numérico idêntico em dados sintéticos fixos; importações antigas continuam valendo |
| todas | os 219 atuais, `ruff`, e um download real por fonte antes de qualquer versão |

## Apêndice: grafo de chamadas entre funções do pacote

Só chamadas diretas por nome; chamadas por atributo (`objeto.metodo()`) não aparecem.

```
## __init__ (41 linhas) -> ['acquisition', 'catalog', 'comparison', 'connectors', 'data', 'decisions', 'discovery', 'manuscript', 'models', 'package', 'reporting', 'research', 'scan', 'scenarios', 'sources', 'study', 'validation']
## acquisition (313 linhas) -> []
  _http_status_error: AcquisitionError
  _validate_request: AcquisitionError
  fetch_url_bytes: AcquisitionError, _http_status_error, _is_timeout_reason, _retry_failure_message, _retryable_status
  DownloadManager.download: AcquisitionError, DownloadIntegrityError, DownloadReceipt, _RetryableHTTPStatus, _http_status_error, _is_timeout_reason, _retry_failure_message, _retryable_status, _validate_request
## assistente (581 linhas) -> ['catalog', 'cli', 'connectors.datasus']
  _sigla_do_estado: _sem_acento
  _consulta_cidade: _sem_acento
  _comando: _sem_acento
  _numero: _comando
  _procurar: _sem_acento, catalog:search_catalog
  _baixar: cli:main
  _contar_na_cidade: _baixar, _comando, _consulta_cidade
  _consultar_cidades: _comando, _consulta_cidade
  _confirmar: _comando
  _pedir_parametros_datasus: _ano_da_resposta, _comando, _sigla_do_estado, connectors.datasus:validate_request
  assistente: _baixar, _comando, _confirmar, _consultar_cidades, _contar_na_cidade, _exibir_resultados, _listar_opcoes, _numero, _pedir_parametros_datasus, _procurar, _selecionar_resultado, _sem_acento, catalog:default_catalog, catalog:group_catalog_by_theme
  _selecionar_resultado: _comando, _numero
## catalog (203 linhas) -> []
  search_catalog: _normalize_search
  default_catalog: DatasetRecord
  write_catalog: default_catalog
## cli (274 linhas) -> ['acquisition', 'assistente', 'catalog', 'connectors', 'connectors.datasus', 'data', 'sources']
  _inspect: data:audit_frame, data:read_dataset_with_metadata
  _convert: data:read_dataset_with_metadata
  _main: _confirm, _convert, _inspect, _parser, _save_connector_result, acquisition:AcquisitionError, acquisition:DownloadManager, acquisition:DownloadRequest, assistente:assistente, catalog:default_catalog, catalog:group_catalog_by_theme, catalog:search_catalog, connectors.datasus:validate_request, connectors:BcbSgsConnector, connectors:IpeadataConnector, connectors:SidraConnector, sources:DataStore
  main: _main
## comparison (72 linhas) -> ['models']
  compare_scenarios: _validate_result
## connectors.__init__ (6 linhas) -> ['base', 'bcb', 'ipea', 'sidra']
## connectors.base (16 linhas) -> []
## connectors.bcb (36 linhas) -> ['base', 'data', 'sources']
  BcbSgsConnector.fetch: base:ConnectorResult, data:DataValidationError
## connectors.datasus (185 linhas) -> ['base', 'data', 'sources']
  validate_request: data:DataValidationError
  PySUSDatasusConnector._load_pysus: data:DataValidationError
  PySUSDatasusConnector._fetch_frame: data:DataValidationError
  PySUSDatasusConnector.fetch: base:ConnectorResult, expected_file_name, validate_request
## connectors.ipea (100 linhas) -> ['base', 'data', 'sources']
  IpeadataConnector._odata_value: data:DataValidationError
  IpeadataConnector._download_all_values: data:DataValidationError
  IpeadataConnector.fetch: base:ConnectorResult, data:DataValidationError
## connectors.sidra (21 linhas) -> ['base', 'sources']
  SidraConnector.fetch: base:ConnectorResult, sources:SidraQuery, sources:fetch_sidra
## data (340 linhas) -> []
  _csv_rows: DataValidationError
  _detect_delimiter: DataValidationError, _csv_rows
  _parse_csv: DataValidationError, _detect_delimiter, _numeric_column
  _read_bytes: DataValidationError, _parse_csv, _read_bytes
  read_dataset_with_metadata: DataValidationError, _read_bytes
  read_dataset: read_dataset_with_metadata
  validate_schema: DataValidationError
  normalize_municipality_codes: DataValidationError, Transformation
  audit_frame: DataValidationError
  merge_explicit: DataValidationError, Transformation
## decisions (145 linhas) -> []
  TopKRule.select: _validate
  ThresholdRule.select: _validate
  _spearman: _average_ranks
  evaluate_decision_stability: _spearman, _validate
## demo (108 linhas) -> ['catalog', 'data', 'manuscript', 'research', 'sidra', 'sources', 'study']
  run_demo: catalog:default_catalog, catalog:write_catalog, data:DataValidationError, data:Transformation, data:audit_frame, data:merge_explicit, data:normalize_municipality_codes, data:read_dataset, data:transformations_to_dict, data:validate_schema, manuscript:render_manuscript_support, research:run_ols_scenarios, sources:DataStore, sources:SidraQuery, sources:fetch_sidra, study:run_study
  main: run_demo
## discovery (95 linhas) -> ['comparison', 'decisions', 'models', 'scenarios', 'validation']
  residual_scenarios: _prepare, models:AnalysisScenario
  robust_outliers: comparison:compare_scenarios, decisions:TopKRule, decisions:evaluate_decision_stability, residual_scenarios, scenarios:run_scenarios, validation:audit_results
## manuscript (85 linhas) -> []
  results_paragraph: _fmt
  render_manuscript_support: data_availability_statement, limitations_paragraph, methods_paragraph, readiness_checks, results_paragraph
## models (23 linhas) -> []
## package (65 linhas) -> ['manuscript', 'reporting']
  build_reproducibility_package: _readme, _sha, manuscript:readiness_checks, manuscript:render_manuscript_support, reporting:report_to_json
## provenance (56 linhas) -> ['indicia']
  _validate_json_value: _validate_json_value
  canonical_json: _validate_json_value
  content_fingerprint: canonical_json
  create_manifest: content_fingerprint
## reporting (65 linhas) -> []
  _json_safe: _json_safe
  report_to_json: _json_safe
## research (188 linhas) -> ['provenance', 'reporting']
  build_research_report: file_sha256, provenance:create_manifest
  save_report: render_research_markdown, reporting:report_to_json
## scan (93 linhas) -> []
  association_scan: _rho, benjamini_hochberg
## scenarios (41 linhas) -> ['models']
  run_scenario: ScenarioExecutionError, models:ScenarioResult
  run_scenarios: run_scenario
## sidra (12 linhas) -> []
## sources (241 linhas) -> ['acquisition', 'data', 'provenance']
  DataStore._write_manifest: _atomic_write
  DataStore.cache_key: _sha256, provenance:canonical_json
  DataStore.get: CacheIntegrityError, CachedFile, OfflineCacheMiss, _atomic_write, _sha256, data:DataValidationError
  parse_sidra_payload: data:DataValidationError
  _http_get: acquisition:fetch_url_bytes
  fetch_sidra: parse_sidra_payload
  read_local_source: data:DataValidationError, data:read_dataset
## study (37 linhas) -> ['discovery', 'package', 'research', 'scan']
  run_study: discovery:robust_outliers, package:build_reproducibility_package, research:build_research_report, research:run_ols_scenarios, research:save_report, scan:association_scan
## validation (16 linhas) -> ['models']
```
