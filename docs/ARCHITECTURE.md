# INDICIA — arquitetura implementada

## Definição

INDICIA é um pacote Python local para consultar um catálogo curado de dados públicos, adquirir dados por conectores institucionais, baixar arquivos HTTP(S), inspecionar arquivos locais e preparar tabelas para análise. O pacote também contém módulos de análise e documentação científica.

O sistema é um monólito modular. Não há microsserviços, filas, banco de dados servidor, API web ou interface gráfica desktop implementados.

## Interfaces existentes

- **CLI:** comandos de catálogo, aquisição, download genérico, inspeção e conversão.
- **Assistente interativo de terminal:** busca no catálogo e conduz aquisições; usa o mesmo serviço de aplicação da CLI para os conectores institucionais.
- **API Python:** módulos e funções do pacote podem ser importados por scripts e notebooks.

## Fluxos implementados

### Aquisição institucional

Seleção no catálogo ou parâmetros informados pela CLI/assistente → confirmação explícita → `fluxo.acquire_dataset()` → conector da instituição → `DataStore` e cache local → publicação de CSV e arquivo `.origem.json`.

O serviço compartilhado em `fluxo.py` suporta IBGE/SIDRA, Banco Central SGS, Ipeadata, TabNet, habilitações do CNES, cobertura da Atenção Primária (e-Gestor) e, opcionalmente, DATASUS SIM/SINASC por meio de PySUS. Os conectores retornam um `ConnectorResult` com DataFrame e metadados.

As fontes por município seguem o mesmo caminho. `connectors/tabnet.py` é genérico e cada base é uma ficha em `data/fichas_tabnet.json`, de onde saem o comando, o registro do catálogo e o nome no assistente. O conector lê as opções do formulário, envia por POST pelo transporte comum, desfaz as entidades HTML antes de separar e só deixa a resposta entrar no `DataStore` se ela vier com a linha Total e a soma conferir. `connectors/territorio.py` traz a tabela de municípios do IBGE e as Regiões de Saúde; `connectors/siconfi.py`, o gasto por função, um município e um ano por pedido. `sources.com_ritmo` espaça os pedidos reais. Quando uma consulta vira várias (um estado e um filtro por vez), o `.origem.json` lista o SHA-256 de cada resposta. O travessão "-" não é preenchido.

### Download genérico

Comando explícito `indicia download` → `DownloadManager` → transferência HTTP(S) em blocos para arquivo temporário → validação de tamanho e, quando fornecido, SHA-256 → publicação do arquivo e `DownloadReceipt`.

Esse fluxo é separado da aquisição institucional. Ambos reutilizam a função de transporte/repetição HTTP, mas possuem contratos distintos.

### Inspeção e preparação local

Caminho local → leitores em `data.py` → detecção e leitura dos formatos suportados → validações ou operações solicitadas → resumo ou arquivo convertido.

Os leitores implementados cobrem CSV/TSV, Parquet, JSON, XLSX e ZIP. A inspeção de ZIP lê um membro suportado em memória; não extrai automaticamente o arquivo. As operações disponíveis incluem validação de esquema, auditoria de chaves, normalização de códigos municipais e junções explícitas. Arquivos locais não são enviados para serviço remoto por esse fluxo.

### Análise

Os módulos científicos implementam cenários, comparação, avaliação de decisões, varredura de associações, pesquisa, validação, relatórios, manuscritos e pacotes de reprodutibilidade. Essas capacidades são posteriores à aquisição e não são necessárias para baixar ou inspecionar dados.

## Módulos e responsabilidades atuais

| Área | Implementação existente | Limite atual |
|---|---|---|
| Catálogo | `catalog.py`: registros tipados, catálogo curado, agrupamento por tema e busca local | Não é um mecanismo genérico de descoberta remota de instituições. |
| Descoberta | `discovery.py` e busca do catálogo | Busca local e descoberta/comparação de cenários científicos são funções diferentes. |
| Conectores | `connectors/`: SIDRA, SGS/BCB, Ipeadata, TabNet, CNES (habilitações), e-Gestor, SICONFI, território e adaptadores opcionais SIM/SINASC | Os conectores dependem diretamente de `DataStore`. |
| Serviço de aquisição | `fluxo.py`: `acquire_dataset` e `save_connector_result` | Orquestra os conectores e publica CSV mais comprovante de proveniência. |
| Transporte genérico | `acquisition.py`: `DownloadManager`, tipos de pedido/recibo e `fetch_url_bytes` | Não implementa retomada de downloads nem extração automática de arquivos. |
| Cache e armazenamento | `sources.py`: `DataStore`, arquivos brutos e manifesto | O mesmo módulo ainda contém construção de consultas e parsing específicos do SIDRA. |
| Inspeção e preparação | `data.py`: leitores, validação, auditoria, códigos municipais e junções | Leitura, validação e transformação ainda compartilham um módulo. |
| Proveniência | `provenance.py`, conectores e `fluxo.py` | Há JSON canônico, fingerprints e manifestos de execução; os metadados de aquisição também são montados pelos conectores/fluxo. |
| Análise científica | `models.py`, `scenarios.py`, `comparison.py`, `decisions.py`, `discovery.py`, `scan.py`, `study.py`, `research.py`, `validation.py`, `reporting.py`, `manuscript.py` e `package.py` | Não constitui um serviço separado nem uma aplicação hospedada. |

### Retrato e cidades parecidas

`retrato.py` não busca nada por conta própria: cada bloco é um `acquire_dataset` comum, recortado para as cidades, reduzido a uma linha por cidade e ano (com `.origem.json` apontando o arquivo de origem) e juntado por `montar_grade`. A cidade só é aceita pelo nome oficial da tabela do IBGE. Uma fonte que falha vira falta escrita no resumo. `parecidas.py` usa a mesma tabela e as mesmas fontes para um ano do país inteiro e mede a distância nos critérios escolhidos (logaritmo, desvios-padrão, pesos). As demais fontes novas são fichas TabNet ou conectores no mesmo formato (`cempre.py` sobre o SIDRA, `inep.py`, `ipea.py`, `siconfi.py`, `territorio.py`).

### Junção, grade e pacote

`juncao.py` mantém todas as linhas do primeiro arquivo e exige uma linha por chave no segundo; a chave pode ser município ou município + ano. Grava a auditoria com as checagens PASSOU, AVISO ou FALHOU; o antes e depois da harmonização usa o comparador de `mudancas.py`. `montar_grade`, no mesmo módulo, junta várias fontes sobre a grade município x ano da tabela do IBGE, com as mesmas regras, e grava à parte o que ficou de fora. `package.build_integration_package` só gera o zip se não houver FALHOU e se os SHA-256 ainda conferirem. Os arquivos originais não mudam.

## Direção real das dependências

```text
CLI ───────────────┐
                  ├──> fluxo.acquire_dataset()
Assistente ───────┘             |
                                v
                       conector institucional
                                |
                                v
                         DataStore / cache
                                |
                                v
                       CSV + .origem.json

CLI download ───────> DownloadManager
CLI inspect/convert -> data.py
Módulos científicos -> tabelas, metadados e proveniência
```

O assistente não chama `cli.main`, não captura a saída do terminal e não interpreta JSON impresso. CLI e assistente usam o serviço compartilhado para aquisição institucional.

## Integridade e proveniência

- A identidade de cache considera identificador da fonte, parâmetros e URL do endpoint; entradas legadas só são reutilizadas quando URL e parâmetros conferem.
- Identificadores e sufixos usados na construção de caminhos são validados.
- O download genérico é transmitido em blocos, respeita limites e valida SHA-256 quando solicitado.
- A publicação de CSV e `.origem.json` prepara os dois arquivos em temporários no diretório de destino e não substitui saídas existentes. Usa hard link quando suportado; se o sistema de arquivos não oferecer hard links, usa criação exclusiva (`O_EXCL`) e cópia. Se a publicação do comprovante falhar, o CSV recém-publicado é removido.
- A publicação dos dois arquivos não é uma transação resistente a encerramento abrupto entre as operações.
- O sidecar registra fonte, parâmetros, metadados de aquisição e SHA-256 do CSV.

## Limites e dívida técnica observados

1. `sources.py` combina o armazenamento/cache genérico com funções específicas do SIDRA.
2. Os conectores dependem diretamente de `DataStore`; ainda não existe uma porta de armazenamento independente.
3. `data.py` reúne leitores, validação, auditoria e operações de preparação.
4. A proveniência ainda usa dicionários e sidecars compatíveis, não um contrato tipado e versionado único para todas as operações.
5. As operações de busca e gravação do cache não são serializadas integralmente por chave entre processos concorrentes.
6. Download genérico e aquisição institucional continuam sendo fluxos distintos.
7. A leitura de arquivos locais grandes ainda pode carregar o conteúdo em memória.
8. Não há GUI desktop, aplicação web, serviço remoto ou mecanismo institucional genérico de crawling.

Esses itens descrevem limites do código atual; não são funcionalidades prometidas nem componentes que já existam.
