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
- Assistente interativo em terminal e funções de apoio a notebook/Colab. No Colab, a escolha entre Downloads do computador e somente nuvem é solicitada antes do download; caminhos internos da nuvem não são exibidos e a saída de progresso do PySUS é suprimida. O uso real do fluxo no Colab ainda está em teste, não validado.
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
- python -m pytest -q;
- instalação/importação de PySUS 2.12.4 com o extra [test,datasus] e testes DATASUS;
- smoke tests reais dos quatro pedidos institucionais registrados abaixo.

Na execução atual da candidata (CI run 420, commit 031f46aa9b3ca8ebe9cf51c130faba6628893afb), os dez jobs terminaram com sucesso. Os oito jobs da matriz aprovaram 435 testes cada e Ruff passou em todos. O job opcional instalou e importou PySUS 2.12.4 e aprovou 23 testes DATASUS, com um aviso.

### Smoke tests institucionais

O job de smoke test consultou fontes reais e confirmou a publicação de quatro CSVs e quatro sidecars .origem.json:
- SIDRA tabela 4709, variável 93, período 2022: 5.570 linhas;
- SGS 4390, 01/01/2020 a 31/12/2024: 60 linhas;
- Ipeadata PRECOS12_IPCA12: 564 linhas;
- Ipeadata PRECOS12_IPCAG12: 563 linhas.

Esses resultados validam somente os pedidos exatos acima; não validam outros códigos, séries, períodos ou parâmetros. O README registra ainda execuções manuais do assistente para SIM AC/2013 e SINASC AC/2021. As fichas de referência do catálogo continuam não testadas para seus parâmetros AC/2022. A CI não afirma que todas as consultas DATASUS ou todas as combinações de UF/ano foram testadas.

A CI comprova instalação do núcleo em oito ambientes, instalação/importação da dependência opcional em Ubuntu/Python 3.12 e os testes DATASUS baseados em fixtures. Não comprova uso real do notebook/Colab nem disponibilidade futura das instituições externas.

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
13. Uso real e repetido do fluxo no notebook/Colab ainda está em teste; a CI não valida o comportamento do navegador, a entrega ao computador ou a experiência real de uso.
14. Uma execução intermediária do smoke test recebeu HTTP 403 do IBGE; a execução atual (run 420) concluiu os quatro pedidos institucionais. O teste externo permanece não bloqueante porque depende da disponibilidade e das políticas de acesso da instituição.

## Regras para o fechamento da 0.2.0

- Não adicionar conectores, módulos de análise, GUI, serviços remotos ou sistema de plugins.
- Não fazer refatoração estrutural sem falha bloqueadora reproduzível.
- Corrigir somente defeitos que quebrem fluxo principal, integridade de dados/proveniência, instalação/CLI, consistência de versão ou CI.
- Manter docs/PLANO_DO_RIO.md como histórico das oito fases; não reescrevê-lo como especificação arquitetural.
- Não tratar teste com fixture como validação ao vivo.
- Não declarar release pronta até que os critérios de instalação, CLI, testes e evidência da CI da candidata estejam verificados.
