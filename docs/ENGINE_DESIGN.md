# INDICIA — arquitetura implementada na versão 0.2.0

Este documento descreve a implementação observada no código da branch de estabilização. O código é a fonte de verdade: a presença de um módulo não prova que todo fluxo possível esteja integrado, e testes com fixtures não equivalem a validação ao vivo em uma instituição.

## 1. Produto e limites

INDICIA é uma biblioteca Python e uma ferramenta local para descobrir fontes públicas em um catálogo curado, adquirir conjuntos de dados, inspecionar arquivos, preparar tabelas e executar alguns estudos exploratórios.

Interfaces disponíveis:
- CLI indicia;
- assistente interativo em terminal, também utilizável em notebook/Colab. No Colab, a escolha do destino (Downloads do computador ou somente nuvem) ocorre antes do download, sem exibir caminhos internos da nuvem; a saída de progresso do PySUS é suprimida. O uso real no Colab ainda está em teste e não é considerado validado;
- API Python importável.

A versão do pacote está declarada como 0.2.0 em pyproject.toml, indicia.__version__ e CITATION.cff; o identificador HTTP User-Agent também foi alinhado para INDICIA/0.2.0. A versão 0.2.0 não oferece GUI desktop, aplicação web, serviço remoto, banco de dados remoto ou registry dinâmico de plugins. A arquitetura é um monólito modular local.

## 2. Fluxos principais

### 2.1 Descoberta e aquisição institucional

A CLI e o assistente consultam o catálogo curado em catalog.py. A busca é local; os registros descrevem fontes e parâmetros conhecidos, mas não são descobertos automaticamente a partir dos conectores.

A aquisição institucional passa por fluxo.acquire_dataset(provider, folder, **parameters). O serviço faz despacho explícito para os conectores disponíveis:
- IBGE SIDRA — SidraConnector;
- Banco Central SGS — BcbSgsConnector;
- Ipeadata OData v4 — IpeadataConnector;
- DATASUS SIM e SINASC — conectores PySUS opcionais.

Os conectores implementam o protocolo Connector, declaram Capabilities e retornam ConnectorResult. Todos dependem diretamente de DataStore; Capabilities descreve capacidades, mas não constitui um registry de plugins nem controla o despacho.

O serviço salva a tabela em CSV e um sidecar .origem.json. A publicação prepara arquivos temporários e evita sobrescrever destinos existentes. Se a publicação do sidecar falhar depois da publicação do CSV, o CSV recém-publicado é removido. Isso reduz saídas incompletas, mas não constitui transação multi-arquivo resistente a encerramento abrupto entre as duas publicações.

### 2.2 Cache e transporte

sources.py contém DataStore, responsável pelo cache de respostas brutas, manifesto, hashes e modo offline. A chave considera identificador da fonte, parâmetros e URL. O conteúdo armazenado é verificado contra o SHA-256 registrado antes de ser reutilizado. Nos conectores SIDRA, SGS e Ipeadata, validadores de formato/conteúdo também rodam antes da publicação no cache: respostas vazias, JSON inválido ou payload que não corresponde aos dados esperados são recusados e não ficam armazenados. Se uma entrada legada do cache reprovar na validação, a consulta tenta obtê-la novamente; no modo offline, uma entrada inválida não é aceita como cache utilizável.

O acesso concorrente é serializado por consulta e durante a leitura/atualização do manifesto, com mecanismos para threads e processos em Windows e POSIX. Arquivos de lock permanecem no diretório de cache.

O mesmo módulo ainda contém SidraQuery, montagem de URL, interpretação do payload e fetch_sidra(), usados pelo conector SIDRA. Portanto, cache genérico e partes específicas do SIDRA ainda compartilham um módulo.

acquisition.py implementa o caminho separado de download HTTP(S) genérico por DownloadManager, DownloadRequest e DownloadReceipt. O download usa streaming em blocos, timeout, limite de bytes, repetição de falhas transitórias, SHA-256 e publicação sem sobrescrever por padrão. Não há retomada de transferência nem extração genérica de ZIP.

Os dois caminhos compartilham fetch_url_bytes() como helper de transporte, mas não compartilham um serviço único de cache/publicação tabular.

### 2.3 DATASUS

Os conectores SIM e SINASC dependem da instalação opcional do PySUS. No PySUS 2.12.4, a consulta padrão utiliza o catálogo DuckLake do PySUS e o espelho S3. O FTP do DATASUS é registrado como origem institucional dos dados espelhados, não como o transporte direto executado pelo INDICIA.

O conector valida UF, ano e nome exato do arquivo retornado. A saída de progresso do PySUS é redirecionada durante a aquisição para não ocupar a tela do assistente. Os dados são entregues em CSV sem recodificação das variáveis pelo INDICIA. A dependência PySUS é opcional e sua instalação é limitada pela especificação de Python do pacote.

### 2.4 Arquivos locais: inspeção, perfil e preparação

data.py fornece leitura geral, inspeção, validação de esquema, auditoria de chaves, normalização de códigos municipais e junções explícitas. perfil.py implementa um perfil separado, lendo os dados como texto para preservar zeros à esquerda. O perfil cobre CSV, TSV, Parquet, JSON, XLSX e ZIP com exatamente um membro de dados suportado.

O perfil descreve dimensões, ausências, colunas constantes, repetições e candidatos a códigos/anos/datas. Essas identificações são heurísticas, não validação semântica. O relatório evita apresentar valores das linhas. Quando os nomes do cabeçalho parecem conter CPF, CNPJ ou e-mail, o relatório substitui os nomes por rótulos genéricos e alerta sobre possível ausência de cabeçalho.

dictionaries.py resolve definições locais a partir do dataset_id conhecido no sidecar .origem.json. A presença de uma coluna com determinado nome, isoladamente, não basta para atribuir seu significado. O grau de verificação varia por verbete e deve ser lido junto à documentação de cada dicionário.

### 2.5 Histórico e proveniência

Há três mecanismos relacionados, mas com responsabilidades diferentes:

1. **Sidecar de origem (.origem.json)** — registra a fonte e os parâmetros de aquisição ou transformação, mantendo os campos legados usados pelos fluxos existentes.
2. **Histórico por arquivo (history.py)** — define DatasetIdentity e Operation, com SCHEMA_VERSION = 1. O sidecar .historico.json guarda hashes, nomes de arquivo, parâmetros, data UTC e versão do INDICIA. Os tipos registrados são download, conversao, juncao, perfil e estudo. Não guarda valores das tabelas nem caminhos completos. É um histórico distribuído por arquivo, não um grafo global de linhagem.
3. **Manifestos científicos (provenance.py)** — canonical_json(), content_fingerprint() e create_manifest() produzem fingerprints e manifestos de metadados de cenários/execuções. O fingerprint cobre os metadados JSON fornecidos; hashes de arquivos de entrada precisam ser fornecidos pelo chamador.

connectors/base.py define PROVENANCE_SCHEMA = 1 e standard_provenance(), usado para normalizar metadados de conectores e downloads genéricos. Esse formato padronizado não substitui nem migra automaticamente o sidecar .origem.json legado. A normalização é usada, entre outros pontos, ao registrar parâmetros de operação no histórico.

Falha ao registrar histórico não desfaz a operação principal. O histórico também não registra a operação comparar nesta versão.

### 2.6 Junção, comparação e estudo

- juncao.py diagnostica chaves e cardinalidade antes de juntar. A junção mantém as linhas do primeiro arquivo e exige unicidade da chave no segundo; não agrega automaticamente. Casos sem correspondência, com duplicidade impeditiva ou incompatibilidade de período são recusados. Códigos de seis e sete dígitos podem ser comparados pelos seis primeiros, com aviso, sem reescrever os valores originais.
- mudancas.py compara duas versões, ignorando a ordem de linhas/colunas e identificando entradas, saídas, alterações de tipo e colunas. Sem chave declarada, uma linha alterada pode aparecer como saída e entrada. O relatório não apresenta valores individuais. A comparação ainda não integra os tipos registrados em history.py.
- study.py oferece um estudo pronto específico para população e PIB por pessoa. study_from_file() exige arquivo preparado e sidecar de origem; o resultado inclui relatório e pacote de reprodução com metadados de origem/histórico. O estudo é exploratório e não permite inferir causalidade.

## 3. Direção das dependências

    CLI ───────────────┐
                       ├──> catálogo / fluxo de aquisição
    Assistente ────────┘              │
                                      v
                             despacho explícito
                                      │
                        ┌─────────────┼─────────────┐
                        v             v             v
                      SIDRA          BCB/IPEA      DATASUS
                        │             │             │
                        └─────────────┴─────────────┘
                                      v
                                  DataStore
                                      │
                                      v
                             cache bruto + manifesto
                                      │
                                      v
                         ConnectorResult / fluxo.py
                                      │
                             CSV + .origem.json
                                      │
                        histórico .historico.json

    CLI download ──> DownloadManager ──> arquivo + recibo/histórico

    CLI inspect/profile/convert/join/compare/study
           └──> módulos locais de leitura, preparação e análise

O diagrama representa os principais caminhos, não um objeto central que governa todas as operações. Os módulos científicos de cenários, robustez, decisões, relatórios e apoio a manuscritos continuam disponíveis pela biblioteca; não são todos etapas obrigatórias do fluxo de aquisição.

## 4. Integrações existentes e limites comprovados

- O catálogo é curado manualmente; Capabilities dos conectores não alimenta o catálogo automaticamente.
- O despacho de acquire_dataset() é explícito e limitado aos providers implementados.
- Conectores dependem diretamente de DataStore; não existe contrato substituível de armazenamento.
- sources.py mantém funções específicas do SIDRA junto ao cache.
- data.py combina leitura, validação, auditoria e preparação.
- mudancas.py gera relatório de comparação, mas não registra esse tipo de operação em history.py.
- O estudo pronto cobre população e PIB por pessoa, não tabelas arbitrárias.
- O leitor de arquivos trabalha em memória; não há promessa de inspeção streaming de arquivos grandes.
- O download genérico não retoma transferências interrompidas nem extrai ZIP.
- O histórico é distribuído por sidecars, não um grafo global.
- A publicação de CSV e .origem.json não é uma transação multi-arquivo resistente a interrupção abrupta.

Esses pontos descrevem limites atuais. Não são, por si sós, defeitos bloqueadores ou autorização para refatoração nesta versão.

## 5. Validação e evidência

A CI configurada em .github/workflows/ci.yml executa Ruff (regras F) e pytest em Ubuntu e Windows, com Python 3.10, 3.11, 3.12 e 3.13. Também possui um job separado para instalar/importar o PySUS opcional e executar os testes DATASUS, além de um job de smoke tests que consulta fontes institucionais reais.

Na execução atual da candidata (CI run 420, commit 031f46aa9b3ca8ebe9cf51c130faba6628893afb), os dez jobs terminaram com sucesso:
- oito combinações de Windows/Ubuntu e Python 3.10–3.13; cada job aprovou 435 testes e a verificação Ruff terminou com “All checks passed”;
- instalação do extra [test,datasus], PySUS 2.12.4 instalado e importável, com 23 testes DATASUS aprovados e um aviso;
- quatro consultas reais concluídas: SIDRA 4709/93/2022 (5.570 linhas), SGS 4390/2020–2024 (60), Ipeadata PRECOS12_IPCA12 (564) e PRECOS12_IPCAG12 (563). O job confirmou quatro CSVs e quatro sidecars .origem.json.

A suíte usa fixtures e respostas locais controladas para manter a maior parte dos testes determinística. Os smoke tests reais são separados e cobrem somente as consultas listadas; não validam todas as séries, períodos ou parâmetros. O README também registra execuções manuais do assistente para SIM AC/2013 e SINASC AC/2021, que não equivalem a uma validação geral de todas as combinações DATASUS. Uma execução intermediária anterior recebeu HTTP 403 do IBGE; a execução atual (run 420) concluiu os quatro pedidos. Por depender de disponibilidade e políticas externas, o smoke test é informativo e não transforma uma negativa intermitente da fonte em defeito do código.

## 6. Segurança, privacidade e limites científicos

O perfil não apresenta valores individuais. O histórico registra nomes de arquivos, hashes e parâmetros, não valores das tabelas nem caminhos completos. SIM e SINASC são microdados; o INDICIA não deve ser usado para identificar ou reidentificar pessoas.

Associação não é causalidade. Um resíduo elevado não define, por si só, uma prioridade. Frequências de seleção descrevem apenas os cenários fornecidos. Textos gerados são apoio técnico e devem ser revisados pelo pesquisador.
