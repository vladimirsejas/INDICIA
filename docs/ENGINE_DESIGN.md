# INDICIA — desenho do motor de dados e evidências

Este documento descreve o que existe e o que ainda não está implementado nesta linha. Um recurso só é tratado como implementado quando há teste automatizado; testes com respostas simuladas não equivalem a validação ao vivo na instituição.

## Objetivo

INDICIA é uma biblioteca Python e uma ferramenta local para consultar fontes públicas, armazenar respostas em cache, salvar arquivos com proveniência e apoiar inspeção e análise de robustez. A aquisição pela CLI exige confirmação explícita.

## Componentes existentes

- **Catálogo** (`catalog.py`): catálogo curado inicial de fontes, com instituição, endereço, cobertura, unidade de observação e limitações.
- **Cache e fontes** (`sources.py`): `DataStore` armazena resposta bruta, URL, parâmetros, data de aquisição e SHA-256. `offline=True` impede novas consultas e recusa arquivos alterados. `SidraQuery` e `fetch_sidra` validam respostas do SIDRA.
- **Conectores** (`connectors/`): contrato comum `Connector` e retorno `ConnectorResult`. `SidraConnector` consulta tabelas, variáveis, períodos e recortes do IBGE SIDRA; `BcbSgsConnector` consulta séries do SGS; `IpeadataConnector` consulta metadados e valores numéricos pela API OData v4 do Ipeadata e segue links de paginação do mesmo serviço. Os testes usam payloads locais falsos.
- **Aquisição de arquivos** (`acquisition.py`): download HTTP(S) explícito, com limite de tamanho, hash, publicação atômica e proteção contra sobrescrita. Não implementa retomada de transferência nem extração ZIP.
- **CLI** (`cli.py`): `indicia baixar ibge`, `indicia baixar bcb` e `indicia baixar ipea` solicitam confirmação, gravam CSV na pasta escolhida e criam um arquivo `.origem.json` com endereço, parâmetros, data e hashes. `indicia catalog list` lista o catálogo e `indicia inspect` inspeciona CSV/Parquet. O comando genérico `download` também é mantido.
- **Inspeção e validação** (`data.py`, `validation.py`): leitura e auditoria de tabelas locais, validação de esquemas, chaves e junções declaradas.
- **Proveniência** (`provenance.py`): serialização canônica, impressões digitais de conteúdo e manifesto de execução.
- **Evidência e robustez** (`discovery.py`, `scan.py`, `comparison.py`, `decisions.py`, `study.py`, `reporting.py`): análise de estabilidade, comparação de cenários, varredura exploratória e relatórios. Associação não é causalidade.

## Endereços oficiais dos conectores

- **IBGE SIDRA:** API de consulta em `https://apisidra.ibge.gov.br/values/`; documentação institucional em [serviços e APIs do IBGE](https://servicodados.ibge.gov.br/api/docs/).
- **Banco Central SGS:** rota JSON usada pelo conector em `https://api.bcb.gov.br/dados/serie/`; documentação institucional do serviço em [SGS — API OData](https://www3.bcb.gov.br/sgspub/rest/odata-docs). A rota JSON usada pelo conector ainda precisa de revalidação ao vivo.
- **IPEA / Ipeadata:** API OData v4 documentada em [ipeadata.gov.br/api](https://www.ipeadata.gov.br/api/), com raiz documentada `http://www.ipeadata.gov.br/api/odata4/` e entidades `Metadados` e `Valores`. O conector consulta séries numéricas, combina metadados e observações e segue paginação dentro do domínio oficial. Não testado ao vivo.

## Exemplos de aquisição

Os comandos solicitam confirmação antes de consultar a fonte e gravar os arquivos:

```text
indicia baixar ibge --tabela 4709 --variavel 93 --periodo 2022 --coluna populacao --pasta ./dados
indicia baixar bcb --codigo 4390 --inicio 01/01/2020 --fim 31/12/2024 --pasta ./dados
indicia baixar ipea --serie PRECOS12_IPCA12 --pasta ./dados
```

Cada aquisição cria um CSV e um arquivo JSON `.origem.json` com endereço, parâmetros, data de aquisição, hash SHA-256 do arquivo bruto e hash SHA-256 do CSV. O cache bruto fica em `.indicia-cache/` dentro da pasta escolhida. Arquivos de saída existentes não são sobrescritos.

## Limites declarados

- IPEA: séries numéricas; séries alfanuméricas não são suportadas. Paginação OData implementada com limite de 1.000 páginas. Consulta ao vivo não testada.
- DATASUS/PySUS e INEP ainda não têm conectores nesta versão.
- Os testes de conectores e CLI usam respostas falsas locais; não dependem de chamadas às instituições.
- A implementação atual não declara suporte a retomada de downloads ou descompactação ZIP segura.
- A interface gráfica Tkinter não está implementada.
- A inspeção local cobre CSV e Parquet; XLSX, JSON e ZIP ainda não estão suportados.

## Integração com outros projetos

Arquivos produzidos por outras ferramentas podem ser lidos com `read_local_source`, que registra o hash sem copiar o arquivo. INDICIA não recalcula automaticamente resultados específicos de outros projetos.

## Limites científicos

Associação não é causalidade. Um resíduo elevado não define, por si só, uma prioridade. Frequências de seleção descrevem apenas os cenários fornecidos. Textos gerados são rascunhos técnicos e devem ser revisados pelo pesquisador.
