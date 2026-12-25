# INDICIA — desenho do motor de dados e evidências

Este documento descreve a implementação existente nesta branch. Um recurso só é tratado como implementado quando existe código correspondente; testes com respostas simuladas não equivalem a validação ao vivo na instituição.

## Objetivo e interfaces atuais

INDICIA é uma biblioteca Python e uma ferramenta local para descobrir itens de um catálogo curado, adquirir dados públicos, inspecionar arquivos locais e preparar tabelas para análise.

As interfaces implementadas são:
- CLI;
- assistente interativo em terminal;
- API Python importável.

Não existe ainda interface gráfica desktop nem aplicação web.

## Fluxos implementados

### Aquisição institucional

O CLI e o assistente usam `fluxo.acquire_dataset()`. O serviço escolhe o conector institucional, que consulta a fonte e usa `DataStore` para cachear a resposta bruta. Depois, `save_connector_result()` publica um CSV e seu arquivo `.origem.json`.

O assistente não chama `cli.main()`, não redireciona stdout/stderr e não interpreta JSON impresso pelo CLI.

### Download genérico

O comando `indicia download` usa diretamente `DownloadManager`, em `acquisition.py`. O downloader transfere HTTP(S) em blocos, aplica timeout e limite de tamanho, verifica SHA-256 esperado quando fornecido e publica um único arquivo por operação atômica. Não oferece retomada de transferência nem extração de arquivos compactados.

Esse caminho é separado do fluxo de conectores institucionais. Os dois compartilham o helper de transporte `fetch_url_bytes()`, mas os conectores usam `DataStore` e o serviço `fluxo.py` para cache e publicação tabular.

### Inspeção e preparação local

O CLI usa funções de `data.py` para ler arquivos, inspecionar colunas e ausências, auditar chaves e converter CSV/Parquet. O leitor aceita CSV, TSV, Parquet, JSON, XLSX e ZIP com exatamente um membro de dados suportado. O ZIP é lido sem extração para o disco.

## Componentes existentes

- **Catálogo** (`catalog.py`): `DatasetRecord` tipado, registros curados, temas e busca textual local. Os campos `source` e `parameters` são estruturados; `download_command` é gerado como campo de compatibilidade. Não há descoberta remota genérica.
- **Conectores** (`connectors/`): contrato `Connector` e retorno `ConnectorResult`. Existem adaptadores para IBGE SIDRA, Banco Central SGS, Ipeadata OData v4 e DATASUS SIM/SINASC via dependência opcional PySUS. Cada conector valida e interpreta a resposta da instituição e atualmente depende diretamente de `DataStore`.
- **Serviço de aquisição** (`fluxo.py`): `acquire_dataset()` coordena os conectores suportados; `save_connector_result()` escreve CSV e comprovante de proveniência para o destino escolhido.
- **Transporte genérico** (`acquisition.py`): `DownloadManager`, `DownloadRequest`, `DownloadReceipt` e `fetch_url_bytes()`. O downloader genérico não substitui o cache dos conectores.
- **Cache e fontes** (`sources.py`): `DataStore` guarda bytes brutos em `raw/<fonte>/`, mantém `manifest.json`, suporta `offline=True` e confere SHA-256. O mesmo módulo ainda contém `SidraQuery`, montagem de URL, leitura do payload e funções SIDRA legadas.
- **Inspeção e preparação** (`data.py`): leitura de formatos, validação de esquema, validação de códigos municipais IBGE, auditoria de ausências/duplicidades e junções explícitas com cardinalidade declarada. Essas responsabilidades ainda compartilham um módulo.
- **Proveniência** (`provenance.py`): serialização JSON canônica, impressão digital de metadados e manifesto de execução. A proveniência de aquisição também é montada pelos conectores e consolidada no sidecar por `fluxo.py`; ainda não existe um serviço tipado único para todas as operações.
- **Evidência e robustez** (`discovery.py`, `scan.py`, `comparison.py`, `decisions.py`, `study.py`, `reporting.py`, `research.py`, `manuscript.py`, `validation.py`): comparação de cenários, estabilidade de decisões, varreduras exploratórias e relatórios. Associação não é causalidade.

## Direção real das dependências

```text
CLI ───────────────┐
                   ├──> fluxo.acquire_dataset()
Assistente ────────┘             │
                                 v
                         conector institucional
                                 │
                                 v
                         DataStore (sources.py)
                                 │
                                 v
                         cache bruto + manifesto

fluxo.save_connector_result()
          ├──> CSV no destino escolhido
          └──> arquivo .origem.json

CLI download ──────> DownloadManager (acquisition.py)
CLI inspect/convert ──> data.py
Módulos científicos > tabelas e metadados
```

A arquitetura atual é um monólito modular. Não há microsserviços, filas, backend remoto ou servidor de banco de dados.

## Particularidades por fonte

- **IBGE SIDRA:** `SidraConnector` delega montagem da consulta, cache e interpretação do payload às funções SIDRA em `sources.py`.
- **Banco Central:** `BcbSgsConnector` usa atualmente a rota JSON do SGS. Testes ao vivo documentados no README se aplicam apenas às séries e períodos explicitamente listados; não validam toda a API ou todas as séries.
- **IPEA:** `IpeadataConnector` consulta a API OData v4, combina metadados e observações numéricas e segue paginação apenas dentro do host oficial. Séries alfanuméricas não são suportadas.
- **DATASUS:** SIM e SINASC usam PySUS opcional. A entrega efetiva é pelo catálogo PySUS DuckLake e espelho S3; o endereço FTP é registrado como origem institucional, não como caminho direto de transporte do INDICIA.

## Integridade e proveniência

- A chave do cache considera identificador, parâmetros e URL do endpoint. Entradas legadas só são reutilizadas quando URL e parâmetros registrados correspondem ao pedido atual.
- O sufixo usado para formar o caminho de cache é validado e não aceita separadores de diretório.
- O cache confere o hash do conteúdo com o manifesto antes de devolver uma resposta armazenada.
- O sidecar `.origem.json` registra instituição, endereço, parâmetros, metadados de aquisição e SHA-256 do CSV publicado.
- A publicação do CSV e do sidecar usa arquivos temporários e não substitui destinos existentes. Se a publicação do sidecar falhar depois da criação do CSV, o CSV é removido. Isso não é uma transação multi-arquivo resistente a encerramento abrupto do processo.
- `provenance.py` gera fingerprints de JSON e manifestos de execução. Não calcula automaticamente hashes de quaisquer arquivos de entrada nem congela dependências.

## Limitações e dívida arquitetural conhecida

1. `sources.py` mistura armazenamento/cache genérico com consultas e parsing específicos do SIDRA.
2. Conectores dependem diretamente de `DataStore`; cache e transporte ainda não são abstrações substituíveis por contrato independente.
3. `data.py` combina leitura de arquivos, validação, auditoria e operações de preparação.
4. A proveniência é representada por dicionários e sidecars compatíveis, mas não por um contrato tipado e versionado comum a todos os fluxos.
5. O acesso ao cache e a publicação do manifesto não estão serializados por chave de dataset durante toda a operação de busca/gravação; concorrência simultânea para a mesma chave ainda merece endurecimento.
6. O downloader genérico e a aquisição por conectores são caminhos separados.
7. O assistente é uma interface de terminal; GUI desktop permanece futura.
8. O leitor carrega arquivos em memória; não é adequado afirmar suporte a inspeção streaming de arquivos muito grandes.

## Validação

A suíte automatizada usa respostas locais controladas para a maior parte dos conectores e não depende de disponibilidade de rede. O README registra consultas específicas que foram testadas ao vivo; essas evidências não devem ser generalizadas para outros códigos, períodos, parâmetros ou endpoints.

## Integração com outros projetos

Arquivos produzidos por outras ferramentas podem ser lidos com `read_local_source`, que registra o hash sem copiar o arquivo. INDICIA não recalcula automaticamente resultados específicos de outros projetos.

## Limites científicos

Associação não é causalidade. Um resíduo elevado não define, por si só, uma prioridade. Frequências de seleção descrevem apenas os cenários fornecidos. Textos gerados são rascunhos técnicos e devem ser revisados pelo pesquisador.
