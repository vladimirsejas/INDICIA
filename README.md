# INDICIA
## Descoberta, aquisição e preparação de dados públicos

INDICIA é uma ferramenta local e uma biblioteca Python para consultar fontes públicas, baixar dados sob demanda, guardar respostas em cache e registrar a origem dos arquivos. A aquisição pela CLI exige confirmação antes de consultar a instituição.

## Conectores com fluxo de aquisição

- **IBGE SIDRA:** consulta de tabela, variável, período e recorte territorial.
- **Banco Central SGS:** consulta de série por código e intervalo de datas.
- **IPEA Ipeadata:** consulta de metadados e valores de séries numéricas pela API OData v4, incluindo paginação.

Os testes automatizados usam payloads falsos locais; não precisam acessar a internet. As consultas institucionais reais estão marcadas como **não testado ao vivo** até que sejam verificadas separadamente.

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

## Outros comandos

    indicia catalog list
    indicia inspect ./dados/arquivo.csv --key codigo

O download HTTP(S) genérico da biblioteca continua disponível por `DownloadManager` e `DownloadRequest`.

## Documentação oficial

- IBGE: [documentação das APIs](https://servicodados.ibge.gov.br/api/docs/) e [SIDRA](https://sidra.ibge.gov.br/).
- Banco Central: [documentação OData do SGS](https://www3.bcb.gov.br/sgspub/rest/odata-docs) e [API SGS](https://api.bcb.gov.br/).
- IPEA: [documentação oficial da API Ipeadata](https://www.ipeadata.gov.br/api/) e [portal Ipeadata](https://www.ipeadata.gov.br/).

## Limites desta versão

- IPEA: somente séries numéricas; a API e os endpoints ainda não foram testados ao vivo nesta entrega.
- Banco Central: a compatibilidade atual da rota JSON SGS ainda precisa ser revalidada ao vivo diante da documentação atual do serviço.
- DATASUS/PySUS e INEP não possuem conectores nesta versão.
- A CLI de aquisição está disponível para IBGE, Banco Central e IPEA; a interface gráfica Tkinter ainda não existe.
- O downloader genérico não implementa retomada de transferência nem extração ZIP segura.
- A inspeção local atual cobre CSV e Parquet; XLSX, JSON e ZIP não estão implementados.

## Ciência e evidência

Os módulos de comparação de cenários, descoberta robusta, estabilidade de decisões e reprodutibilidade continuam disponíveis. Associação não é causalidade; a interpretação dos resultados permanece sob responsabilidade do pesquisador.

## Licença

INDICIA é distribuído sob a licença MIT (consulte `LICENSE`).
