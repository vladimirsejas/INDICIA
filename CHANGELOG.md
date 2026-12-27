# Mudanças

## Não lançado — pedir a cidade sem confundir

- `retrato` explica que todos os assuntos vêm juntos e confere cidade e estado antes de anos e downloads.
- Em todas as perguntas de cidade: assunto ("escolas") é explicado e perguntado de novo; nome errado vira lista numerada de parecidas.

## Não lançado — retrato e cidades parecidas (27/12/2026)

- Bases novas por município: óbitos, óbitos infantis e por causas externas, nascidos vivos, dengue, emprego e empresas (CEMPRE), Bolsa Família (Ipeadata), receita (SICONFI), IDEB, área, vizinhos e localização (IBGE).
- `--municipio` baixa só as cidades pedidas nas bases TabNet.
- Novos comandos `retrato` e `parecidas`; telas no assistente para retrato, parecidas, grade e pacote.
- Nenhuma dependência nova.
- Cidades sem leito ou sem estabelecimento deixaram de sumir: o TabNet esconde linhas zeradas; agora são pedidas, e o "-" da fonte conta como zero nas comparações e no retrato.

## Não lançado — dados por município (27/12/2026)

- Baixar: bases TabNet descritas por fichas (SIA, população total e por idade, estabelecimentos, leitos, leitos de UTI, equipamentos, médicos, Região de Saúde, planos da ANS); habilitações do CNES com o município de cada unidade; Atenção Primária (e-Gestor, séries `ab` e `aps` separadas); gasto municipal por função (SICONFI); tabela de municípios do IBGE e Regiões de Saúde. Mesmo cache, `.origem.json` e histórico.
- Baixar com cuidado: a tabela só entra no cache se vier inteira (linha Total e soma que confere); os pedidos são espaçados e o HTTP 429 é respeitado. O transporte passou a aceitar POST e o SIDRA, vários períodos.
- Entender: dicionários das bases novas, só com o que foi lido na fonte, com as quebras de série vistas.
- Juntar: a junção de dois arquivos não mudou e agora grava uma auditoria com PASSOU, AVISO ou FALHOU. Novo comando `grade`, município x ano pela tabela do IBGE.
- Reproduzir: novo comando `pacote`, que não gera nada se houver FALHOU.
- Assistente: a palavra `cidades` abre as fontes por município; os números do menu não mudaram.
- Exemplo em `examples/upa/`, com referências.
- Publicação: metadados e `publish.yml` (Trusted Publishing) preparados; nada foi publicado.

## 0.2.0 — 25/12/2026

### Aquisição e descoberta
- Catálogo curado com busca por tema e palavras em português.
- Conectores institucionais para IBGE SIDRA, Banco Central SGS, Ipeadata OData v4 e DATASUS SIM/SINASC via PySUS opcional.
- Download HTTP(S) genérico com limites, timeout, retries transitórios, SHA-256 e publicação sem sobrescrita por padrão.
- Cache local com manifesto, hash, modo offline e bloqueios para concorrência.
- Proveniência de origem em sidecar e normalização versionada dos metadados.

### Assistente (25/12/2026)
- Escolha entre o Brasil inteiro e uma cidade pelo nome, antes do download; só a cidade escolhida é baixada no IBGE.
- Escolha de um ano ou período no PIB municipal, na Selic e em mortes e nascimentos.
- Mortes e nascimentos de vários anos, com opção de uma cidade, reunidos em um arquivo com a coluna `ano_do_arquivo`.
- Link do Colab em destaque no topo do README.

### Inspeção, preparação e rastreabilidade
- Inspeção e perfil de CSV, TSV, Parquet, JSON, XLSX e ZIP com um arquivo de dados suportado.
- Dicionários locais versionados e vinculados ao identificador do conjunto de dados.
- Conversão explícita CSV/Parquet.
- Junção com diagnóstico de chaves e cardinalidade, sem multiplicação silenciosa.
- Comparação de versões com relatório de entradas, saídas e alterações.
- Histórico por arquivo com hashes, parâmetros e operações registradas.
- Estudo exploratório reproduzível de população e PIB por pessoa.

### Interfaces
- CLI em português e assistente interativo em terminal.
- API Python importável e suporte a fluxos de notebook/Colab.
- Relatórios de perfil sem exposição de valores individuais e proteção para arquivos com possível cabeçalho ausente.

### Validação da versão
- CI em Windows e Ubuntu, Python 3.10–3.13: 435 testes aprovados por ambiente e Ruff aprovado (contagem da CI após a integração dos PRs #37 e #39).
- Instalação e importação do PySUS 2.12.4 com 23 testes DATASUS aprovados (um aviso).
- Smoke tests reais: SIDRA 4709/93/2022 (5.570 linhas), SGS 4390/2020–2024 (60), IPEA PRECOS12_IPCA12 (564) e PRECOS12_IPCAG12 (563), com quatro CSVs e quatro sidecars de proveniência.

### Limitações conhecidas
- O estudo pronto é específico para população e PIB por pessoa.
- O catálogo é curado manualmente; não há registry dinâmico de plugins.
- O histórico é distribuído por arquivo e não registra comparações.
- Os conectores dependem diretamente de DataStore; partes SIDRA continuam em sources.py.
- Leitura local carrega arquivos em memória; não há streaming.
- O download genérico não retoma transferências nem extrai ZIP.
- A validação ao vivo é restrita aos pedidos explicitamente registrados; outras séries e recortes não estão implicitamente validados.
- Respostas inválidas ou inesperadas do IBGE, Banco Central e Ipeadata são validadas antes de entrar no cache; páginas de manutenção, JSON quebrado ou respostas vazias não ficam guardados. Uma entrada antiga inválida é descartada para que a consulta tente baixar novamente.
- No Google Colab, o assistente pergunta antes do download se o arquivo deve ir para a pasta Downloads do computador ou ficar somente na nuvem. Não exibe caminhos internos da nuvem e suprime a barra de progresso do PySUS.
- No Colab real foram conferidos em 25/12/2026: cidades com guarda na nuvem; população e PIB do Brasil inteiro (5.570 linhas); PIB de Limeira de 2002 a 2023; Selic de 2008 a 2024; mortes e nascimentos de Rio Branco em dois anos. Outros estados, anos e séries não estão implicitamente validados.
- O smoke test externo pode receber HTTP 403 ocasional do IBGE; duas execuções anteriores passaram. Esse teste é informativo e não bloqueia a suíte determinística.

