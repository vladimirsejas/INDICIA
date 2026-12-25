# Mudanças

## 0.2.0 — 25/12/2026

### Aquisição e descoberta
- Catálogo curado com busca por tema e palavras em português.
- Conectores institucionais para IBGE SIDRA, Banco Central SGS, Ipeadata OData v4 e DATASUS SIM/SINASC via PySUS opcional.
- Download HTTP(S) genérico com limites, timeout, retries transitórios, SHA-256 e publicação sem sobrescrita por padrão.
- Cache local com manifesto, hash, modo offline e bloqueios para concorrência.
- Proveniência de origem em sidecar e normalização versionada dos metadados.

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
- CI em Windows e Ubuntu, Python 3.10–3.13: 428 testes aprovados por ambiente e Ruff aprovado.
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
- O uso real do notebook/Colab não foi validado nesta etapa.
- O smoke test externo pode receber HTTP 403 ocasional do IBGE; duas execuções anteriores passaram. Esse teste é informativo e não bloqueia a suíte determinística.

