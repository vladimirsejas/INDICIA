# INDICIA
## Descoberta, aquisição e preparação de dados públicos

INDICIA é uma ferramenta local e uma biblioteca Python para consultar fontes públicas, baixar dados sob demanda, guardar respostas em cache e registrar a origem dos arquivos. A aquisição pela CLI exige confirmação antes de consultar a instituição.

## Conectores com fluxo de aquisição

- **IBGE SIDRA:** consulta de tabela, variável, período e recorte territorial.
- **Banco Central SGS:** consulta de série por código e intervalo de datas.
- **IPEA Ipeadata:** consulta de metadados e valores de séries numéricas pela API OData v4, incluindo paginação.

A validação automatizada usa payloads falsos locais e bloqueia conexões externas durante a suíte. Além disso, em 24/12/2026, Vladimir executou no Google Colab, contra as fontes institucionais reais, as três consultas anteriores (no commit `f77a9fa`) e a consulta adicional da série `PRECOS12_IPCAG12`. Os quatro downloads foram concluídos com sucesso:

| Fonte / consulta real | Registros obtidos | Validação ao vivo |
|---|---:|---|
| IBGE SIDRA — tabela 4709, variável 93, período 2022 | 5.570 | Testado ao vivo em 24/12/2026 |
| Banco Central SGS — série 4390, 2020–2024 | 60 | Testado ao vivo em 24/12/2026 |
| IPEA Ipeadata — `PRECOS12_IPCA12` | 564 | Testado ao vivo em 24/12/2026 |
| IPEA Ipeadata — `PRECOS12_IPCAG12` | 563 | Testado ao vivo em 24/12/2026 |

Essas marcações se aplicam somente às consultas, códigos e períodos listados acima; não significam que todas as séries, tabelas, parâmetros ou endpoints dessas instituições tenham sido testados.

## Instalação

    python -m pip install -e ".[test]"
    python -m pytest

## Baixar dados pela linha de comando

O INDICIA pede confirmação antes de fazer a consulta. Os arquivos são gravados na pasta indicada: um CSV e um arquivo JSON `.origem.json` com instituição, URL, parâmetros, data, hash SHA-256 da resposta bruta e hash SHA-256 do CSV. O cache bruto fica em `.indicia-cache/` dentro da mesma pasta. Arquivos existentes não são sobrescritos.

**IBGE SIDRA — população municipal, tabela 4709, variável 93, ano 2022:**

    indicia baixar ibge --tabela 4709 --variavel 93 --periodo 2022 --coluna populacao --pasta ./dados

**Banco Central — série SGS 4390:**

    indicia baixar bcb --codigo 4390 --inicio 01/01/2020 --fim 31/12/2024 --pasta ./dados

**IPEA — série numérica:**

    indicia baixar ipea --serie PRECOS12_IPCA12 --pasta ./dados

Os códigos, nomes, unidades e períodos devem ser conferidos nos catálogos oficiais antes de interpretar os resultados. As séries Ipeadata podem ser macroeconômicas, regionais ou sociais; o conector preserva as colunas territoriais quando presentes.

## Catálogo organizado por tema

Os registros do catálogo são classificados em três temas estruturais: **Saúde**, **População** e **Economia**. A listagem apresenta somente temas que já possuem itens cadastrados. Neste momento, há itens em População e Economia; Saúde permanece reservado para futuras fontes, sem registros exibidos ou incluídos nesta versão. Fontes DATASUS ainda não fazem parte do catálogo.

A listagem textual é agrupada por tema, e a saída JSON de `indicia catalog list --json` mantém o campo `theme` em cada registro. A busca também considera o tema do item.

## Assistente interativo

O assistente começa apresentando somente os temas que possuem itens no catálogo. Na pergunta inicial, a pessoa pode escolher um tema pelo número ou digitar diretamente uma palavra (por exemplo, `selic`) para pesquisar no catálogo inteiro. Os números continuam selecionando temas; uma palavra inicia a busca global. Os resultados são apresentados em uma lista numerada e a pessoa escolhe o item pelo número antes de confirmar o download. Se nada for encontrado, o assistente avisa e solicita outra palavra. Dentro de um tema, também é possível pesquisar por termo. Digite `voltar` para retornar à escolha anterior ou `sair` para encerrar. O arquivo CSV e seu registro de proveniência são salvos na pasta indicada pelo item do catálogo (por padrão, `./dados`).

    indicia assistente

No Google Colab ou em um notebook:

    from indicia.assistente import assistente
    assistente()

Para usar outra pasta, a função também aceita `assistente(pasta="./meus_dados")`.

## Inspecionar arquivos locais

O comando `indicia inspecionar` (alias `indicia inspect`) lê CSV, Parquet, JSON, XLSX e ZIP sem extrair o conteúdo do arquivo compactado para o disco. Um ZIP deve conter exatamente um arquivo de dados suportado. A inspeção informa quantidade de linhas, colunas, tipos, valores ausentes, linhas duplicadas e codificação (quando aplicável). A opção `--chave` permite auditar duplicidade por uma ou mais colunas:

    indicia inspecionar ./dados/arquivo.csv --chave codigo
    indicia inspecionar ./dados/arquivo.zip

## Converter CSV e Parquet

A conversão é explícita entre CSV e Parquet. O arquivo de destino e seu registro de proveniência nunca são sobrescritos. O arquivo `.origem.json` registra caminho, formato e SHA-256 da origem, formato e SHA-256 do resultado, dimensões e data UTC.

    indicia converter ./dados/arquivo.csv --para parquet
    indicia converter ./dados/arquivo.parquet --para csv
    indicia converter ./dados/arquivo.csv --para parquet --saida ./processados/arquivo.parquet

## Biblioteca Python

    from indicia import DataStore, SidraConnector

    ibge = SidraConnector(DataStore("./dados/cache"))
    resultado = ibge.fetch(
        table="4709",
        variable="93",
        period="2022",
        value_column="populacao",
    )
    print(resultado.frame.head())
    print(resultado.provenance)

Os conectores compartilham o contrato `Connector` e retornam `ConnectorResult`, com tabela, instituição, endereço, parâmetros e proveniência.

## Busca no catálogo

Pesquise por palavras em português ou sem acentos. A busca ignora maiúsculas/minúsculas e acentuação e mostra fonte, código, descrição, comando de aquisição e situação do teste ao vivo:

    indicia catalogo --buscar inflação
    indicia catalogo --buscar inflacao

O catálogo identifica separadamente os registros testados ao vivo e os itens apenas cadastrados com referência oficial. Um item marcado como **não testado ao vivo** não deve ser tratado como consulta validada; confira o link oficial antes de baixar e interpretar os dados.

As quatro consultas efetivamente testadas ao vivo em 24/12/2026 são:

| Fonte | Código e parâmetros testados | Registros | Comando |
|---|---|---:|---|
| IBGE SIDRA | tabela 4709, variável 93, período 2022 | 5.570 | `indicia baixar ibge --tabela 4709 --variavel 93 --periodo 2022 --coluna populacao --pasta ./dados` |
| Banco Central SGS | série 4390, 01/01/2020 a 31/12/2024 | 60 | `indicia baixar bcb --codigo 4390 --inicio 01/01/2020 --fim 31/12/2024 --pasta ./dados` |
| IPEA Ipeadata | `PRECOS12_IPCA12` | 564 | `indicia baixar ipea --serie PRECOS12_IPCA12 --pasta ./dados` |
| IPEA Ipeadata | `PRECOS12_IPCAG12` | 563 | `indicia baixar ipea --serie PRECOS12_IPCAG12 --pasta ./dados` |

A série `PRECOS12_IPCAG12` (taxa de variação mensal do IPCA) foi testada ao vivo em 24/12/2026 e retornou 563 linhas de dados. Não confundir o número-índice `PRECOS12_IPCA12` com a taxa percentual de inflação.

## Resiliência dos downloads

O downloader repete até três tentativas em falhas transitórias: timeout, HTTP 429 e HTTP 5xx. A espera cresce entre as tentativas (1 segundo e depois 2 segundos). Outros erros HTTP 4xx não são repetidos; confira o endereço, o código e os parâmetros informados. Se a fonte continuar indisponível, a mensagem indica a ação recomendada.

O conteúdo é gravado em arquivo temporário na pasta de destino. Só depois de concluir a transferência e validar tamanho e SHA-256 o arquivo final é publicado por operação atômica. Em falhas, o arquivo temporário é removido e o destino não fica com uma transferência incompleta.

## Outros comandos

    indicia assistente
    indicia catalog list
    indicia download --source-id exemplo --url https://exemplo.org/dados.csv --output ./dados.csv

## Documentação oficial

- IBGE: [documentação das APIs](https://servicodados.ibge.gov.br/api/docs/) e [SIDRA](https://sidra.ibge.gov.br/).
- Banco Central: [documentação OData do SGS](https://www3.bcb.gov.br/sgspub/rest/odata-docs) e [API SGS](https://api.bcb.gov.br/).
- IPEA: [documentação oficial da API Ipeadata](https://www.ipeadata.gov.br/api/) e [portal Ipeadata](https://www.ipeadata.gov.br/).

## Limites desta versão

- Os testes reais registrados cobrem somente as quatro consultas listadas na seção de validação ao vivo; outras tabelas, séries, intervalos e recortes não estão implicitamente validados.
- IPEA: somente séries numéricas.
- DATASUS/PySUS e INEP não possuem conectores nesta versão.
- A interface gráfica Tkinter ainda não existe.
- O downloader genérico não implementa retomada de transferência nem extração ZIP; ZIP é suportado apenas para inspeção local, sem extração.

## Ciência e evidência

Os módulos de comparação de cenários, descoberta robusta, estabilidade de decisões e reprodutibilidade continuam disponíveis. Associação não é causalidade; a interpretação dos resultados permanece sob responsabilidade do pesquisador.

## Licença

INDICIA é distribuído sob a licença MIT (consulte `LICENSE`).
INDICIA is open source under the MIT License (see `LICENSE`). It is a standalone library: it can be used together with other projects and repositories, but it does not depend on any of them.
