# INDICIA — estado e escopo da versão 0.2.0

Este documento registra o estado implementado observado no código da branch de estabilização. Não é uma lista de funcionalidades desejadas nem substitui o histórico de desenvolvimento em docs/PLANO_DO_RIO.md.

## Estado do produto

A versão de distribuição está alinhada em pyproject.toml, indicia.__version__, CITATION.cff e no identificador HTTP User-Agent: 0.2.0. A versão 0.2.0 reúne os seguintes grupos de capacidade:

### Descoberta e aquisição
- Catálogo curado, busca local por tema e palavras e fichas de fontes.
- Conectores para IBGE SIDRA, Banco Central SGS, Ipeadata OData v4 e DATASUS SIM/SINASC via PySUS opcional.
- Serviço fluxo.acquire_dataset() compartilhado pela CLI e pelo assistente.
- Cache local com manifesto, SHA-256, modo offline e bloqueios para concorrência.
- Download HTTP(S) genérico com timeout, limite de tamanho, retries transitórios, hash e publicação sem sobrescrita por padrão.

### Inspeção e preparação
- Leitura/inspeção de CSV, TSV, Parquet, JSON, XLSX e ZIP com um único arquivo de dados suportado.
- Perfil de arquivo em texto, com preservação de zeros à esquerda e relatório sem valores individuais.
- Dicionários locais associados ao identificador de conjunto registrado na proveniência.
- Validação de esquema e códigos municipais, auditoria de chaves e junções explícitas.
- Conversão explícita CSV/Parquet.
- Junção segura com diagnóstico de chaves e cardinalidade.
- Comparação de versões com relatório de alterações.

### Rastreabilidade e investigação
- Sidecar de origem .origem.json.
- Contrato padronizado de proveniência de versão 1 para normalização dos metadados.
- Identidade de conjunto e histórico por arquivo em .historico.json, versão 1.
- Fingerprints de metadados e manifestos de execução científica.
- Estudo pronto de população e PIB por pessoa, com pacote de reprodução.
- Biblioteca científica para cenários, robustez, estabilidade de decisões, relatórios e apoio à preparação de manuscritos.

### Interfaces
- CLI indicia.
- Assistente interativo em terminal e funções de apoio a notebook/Colab.
- API Python importável.

Não fazem parte da versão 0.2.0: GUI desktop, aplicação web, serviço remoto, banco de dados remoto ou registry dinâmico de plugins.

## Integração: o que está conectado e o que não está

| Área | Estado observado |
|---|---|
| CLI e assistente → aquisição institucional | Integrados pelo serviço fluxo.acquire_dataset(). |
| Conectores → cache | Integrados por dependência direta de DataStore. |
| Conectores → catálogo | Registros curados; não há geração automática a partir de Capabilities. |
| Conectores e download genérico → proveniência normalizada | Compartilham standard_provenance(); sidecar .origem.json legado é preservado. |
| Operações → histórico | Download, conversão, junção, perfil e estudo são registrados. |
| Comparação → histórico | Não integrado; comparar produz relatório, mas não é um tipo registrado em history.py. |
| Dicionários → arquivos | Resolução baseada no dataset_id da proveniência, não apenas no nome da coluna. |
| Estudo → proveniência/histórico | O estudo pronto exige arquivo de população/PIB com origem e inclui os registros no pacote. |
| Download institucional e download genérico | Caminhos separados; compartilham helper de transporte, não um serviço único de cache/publicação. |

As dependências diretas e os limites acima são escolhas/limitações observadas. Não devem ser convertidos automaticamente em tarefas de refatoração.

## Evidência de validação disponível

### CI no commit de referência

A configuração .github/workflows/ci.yml executa:
- Ubuntu e Windows;
- Python 3.10, 3.11, 3.12 e 3.13;
- instalação python -m pip install -e ".[test]";
- python -m ruff check --select F src tests;
- python -m pytest -q.

Na execução observada para o commit de referência 93f2bc18d9a44cdc5f9d1cabb19af3c4d91c05e1, os oito jobs terminaram com sucesso. Os logs consultados reportaram 428 testes aprovados por job, tanto em Ubuntu/Python 3.11 quanto em Windows/Python 3.13. A conclusão dos oito jobs foi sucesso.

### Smoke tests institucionais

O README registra quatro consultas efetivamente testadas ao vivo: SIDRA tabela 4709/variável 93/período 2022; SGS 4390 de 2020 a 2024; Ipeadata PRECOS12_IPCA12; e Ipeadata PRECOS12_IPCAG12. Essa evidência não valida outros códigos, séries, períodos ou parâmetros.

Os conectores SIM e SINASC permanecem identificados como não testados ao vivo pelo INDICIA. O fato de o PySUS ter sido usado em outras verificações não substitui um smoke test dos conectores do INDICIA.

A CI confirma instalação do núcleo e dependências de teste nos oito ambientes. Ela não comprova, por si só, instalação da dependência opcional [datasus], execução real de todos os fluxos do assistente/Colab ou disponibilidade das instituições externas.

## Limitações conhecidas — candidatas a avaliação na 0.3.0

Os itens abaixo não são blockers comprovados para o escopo atual e não autorizam alterações nesta estabilização:

1. sources.py reúne cache genérico e funções específicas do SIDRA.
2. Conectores dependem diretamente de DataStore; não há abstração substituível de armazenamento.
3. data.py reúne leitura, validação, auditoria e preparação.
4. Catálogo é curado manualmente e não é gerado pelas Capabilities dos conectores.
5. Despacho de providers em fluxo.acquire_dataset() é explícito; não há registry de plugins.
6. Comparações não entram no histórico por arquivo.
7. O histórico é distribuído por sidecars, não um grafo global de linhagem.
8. O estudo pronto é específico para população e PIB por pessoa.
9. Leitura e preparação de arquivos carregam dados em memória; não há streaming para arquivos grandes.
10. O downloader genérico não implementa retomada de transferência nem extração ZIP.
11. Parte dos verbetes SIM/SINASC e fichas de catálogo ainda tem verificação documental parcial ou não verificada, conforme o README e os próprios dicionários.
12. Validação ao vivo dos conectores continua restrita às consultas explicitamente registradas no README.
13. Uso real do notebook/Colab e avaliação com pessoas não programadoras ainda não estão demonstrados por evidência desta CI.

## Regras para o fechamento da 0.2.0

- Não adicionar conectores, módulos de análise, GUI, serviços remotos ou sistema de plugins.
- Não fazer refatoração estrutural sem falha bloqueadora reproduzível.
- Corrigir somente defeitos que quebrem fluxo principal, integridade de dados/proveniência, instalação/CLI, consistência de versão ou CI.
- Manter docs/PLANO_DO_RIO.md como histórico das oito fases; não reescrevê-lo como especificação arquitetural.
- Não tratar teste com fixture como validação ao vivo.
- Não declarar release pronta até que os critérios de instalação, CLI, testes e evidência da CI da candidata estejam verificados.
