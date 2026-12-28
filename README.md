# INDICIA

## ▶ [CLIQUE AQUI PARA USAR O INDICIA](https://colab.research.google.com/github/vladimirsejas/INDICIA/blob/main/notebooks/INDICIA.ipynb)

[![Abrir no Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/vladimirsejas/INDICIA/blob/main/notebooks/INDICIA.ipynb)

**Não precisa baixar nem instalar nada.** Abre no seu navegador; só é preciso ter uma conta Google.

1. Clique no link acima.
2. Aperte o ▶ do **Passo 1** e espere aparecer "Pronto!". Se o Google avisar que o notebook não é dele, escolha **Executar assim mesmo**.
3. Aperte o ▶ do **Passo 2** e responda às perguntas.
## Dados públicos do Brasil, sem complicação

Precisa de dados do IBGE, do Banco Central, do Ipea ou do DATASUS e não sabe por onde começar? O INDICIA pergunta o que você quer, baixa o arquivo e guarda um comprovante de onde ele veio.

É para estudantes, pesquisadores e qualquer pessoa curiosa. Por exemplo: escolha **Saúde**, depois **Mortes**, informe o estado e o ano, e receba uma tabela `.csv`.

INDICIA é uma ferramenta local e uma biblioteca Python para consultar fontes públicas, baixar dados sob demanda, guardar respostas em cache e registrar a origem dos arquivos. A aquisição pela CLI exige confirmação antes de consultar a instituição.

## Como o assistente guarda os arquivos no Colab

No Colab, antes de iniciar o download, o assistente pergunta onde guardar o arquivo: na pasta **Downloads do computador** ou somente na **nuvem do Google**. A tela não mostra caminhos internos da nuvem. O progresso interno do PySUS é suprimido para não ocupar a tela enquanto o assistente conversa. Em 25/12/2026 foram vistos no Colab real a escolha de cidade, a guarda na nuvem do Google e a entrega à pasta Downloads; os casos conferidos estão na seção de validação.

## Conectores com fluxo de aquisição

- **IBGE SIDRA:** consulta de tabela, variável, período e recorte territorial.
- **Banco Central SGS:** consulta de série por código e intervalo de datas.
- **IPEA Ipeadata:** consulta de metadados e valores de séries numéricas pela API OData v4, incluindo paginação.
- **DATASUS SIM:** microdados de óbitos por UF e ano, por meio da dependência opcional PySUS.
- **DATASUS SINASC:** microdados de nascidos vivos por UF e ano, por meio da dependência opcional PySUS.

A validação automatizada usa payloads falsos locais e bloqueia conexões externas durante a suíte. Além disso, em 24/12/2026, Vladimir executou no Google Colab, contra as fontes institucionais reais, as três consultas anteriores (no commit `f77a9fa`) e a consulta adicional da série `PRECOS12_IPCAG12`. Os quatro downloads foram concluídos com sucesso:

| Fonte / consulta real | Registros obtidos | Validação ao vivo |
|---|---:|---|
| IBGE SIDRA — tabela 4709, variável 93, período 2022 | 5.570 | Testado ao vivo em 24/12/2026 |
| Banco Central SGS — série 4390, 2020–2024 | 60 | Testado ao vivo em 24/12/2026 |
| IPEA Ipeadata — `PRECOS12_IPCA12` | 564 | Testado ao vivo em 24/12/2026 |
| IPEA Ipeadata — `PRECOS12_IPCAG12` | 563 | Testado ao vivo em 24/12/2026 |

Em 24 e 25/12/2026, Vladimir também baixou pelo assistente, em Windows, os microdados do DATASUS para o Acre: óbitos (SIM) de 2013, com 3.318 linhas, e nascidos vivos (SINASC) de 2021, com 15.699 linhas.

Em 25/12/2026, na versão atual e no Google Colab, também foram concluídos:

| Consulta real | Resultado |
|---|---|
| População e PIB 2022 só de Limeira (SP) | 1 linha |
| População e PIB 2022 só de Porto Ferreira (SP) | 1 linha |
| Mortes (SIM) de moradores de Rio Branco (AC), 2012 e 2013, entregues em Downloads | 3.371 linhas (1.682 em 2012 e 1.689 em 2013) |
| População e PIB 2022 do Brasil inteiro, entregues em Downloads | 5.570 linhas; população total 203.080.756; nenhum município sem par e nenhum vazio |
| PIB de Limeira (SP), 2002 a 2023, entregue em Downloads | 22 linhas, uma por ano, sem ano faltando |
| Selic acumulada no mês (SGS 4390), 2008 a 2024, entregue em Downloads | 204 linhas, uma por mês, sem repetição nem vazio |
| Nascimentos (SINASC) de moradores de Rio Branco (AC), 2020 e 2021, entregues em Downloads | 11.411 linhas (5.745 em 2020 e 5.666 em 2021) |

No arquivo de Rio Branco foi conferido que todas as linhas têm o código da cidade em `CODMUNRES`, que o ano do óbito bate com o ano do arquivo, que não faltou ano e que o SHA-256 do CSV é o registrado no comprovante.

Essas marcações se aplicam somente às consultas, códigos e períodos listados acima; não significam que todas as séries, tabelas, parâmetros ou endpoints dessas instituições tenham sido testados.

## Instalação

A versão 0.2.0 requer Python 3.10 ou superior. No diretório do repositório, instale o pacote localmente:

    python -m pip install .

Para desenvolvimento e execução dos testes:

    python -m pip install -e ".[test]"
    python -m pytest

Para habilitar os conectores DATASUS SIM e SINASC, use Python 3.11, 3.12, 3.13 ou 3.14 (PySUS 2.12.4 requer Python >=3.11 e <3.15) e instale a dependência opcional:

    python -m pip install ".[datasus]"

O PySUS é distribuído sob a licença GNU GPL versão 3 (GPL-3.0). Ele não é incorporado nem redistribuído pelo INDICIA: é uma dependência opcional instalada separadamente pelo usuário. O núcleo e o código próprio do INDICIA permanecem sob MIT; não há relicenciamento automático do projeto por essa integração. Se uma distribuição futura empacotar ou combinar o PySUS junto com o INDICIA, será necessário revisar as obrigações da GPL-3.0 para esse conjunto.

## Baixar dados pela linha de comando

O INDICIA pede confirmação antes de fazer a consulta. Os arquivos são gravados na pasta indicada: um CSV e um arquivo JSON `.origem.json` com instituição, URL, parâmetros, data, hash SHA-256 da resposta bruta e hash SHA-256 do CSV. O cache bruto fica em `.indicia-cache/` dentro da mesma pasta. Arquivos existentes não são sobrescritos. Para IBGE SIDRA, Banco Central SGS e Ipeadata, a resposta é conferida antes de ser guardada: página de manutenção, JSON quebrado, resposta vazia ou conteúdo fora do formato esperado não entra no cache. Se uma entrada antiga do cache não passar na validação, a consulta tenta baixar novamente.

**IBGE SIDRA — população municipal, tabela 4709, variável 93, ano 2022:**

    indicia baixar ibge --tabela 4709 --variavel 93 --periodo 2022 --coluna populacao --pasta ./dados

**Banco Central — série SGS 4390:**

    indicia baixar bcb --codigo 4390 --inicio 01/01/2020 --fim 31/12/2024 --pasta ./dados

**IPEA — série numérica:**

    indicia baixar ipea --serie PRECOS12_IPCA12 --pasta ./dados

**DATASUS SIM — microdados de óbitos por UF e ano (requer `indicia[datasus]`):**

    indicia baixar datasus sim --uf AC --ano 2022 --pasta ./dados

**DATASUS SINASC — microdados de nascidos vivos por UF e ano (requer `indicia[datasus]`):**

    indicia baixar datasus sinasc --uf AC --ano 2022 --pasta ./dados

Os dois conectores consultam `pysus.ftp.sim` e `pysus.ftp.sinasc` sem o argumento `source`. No PySUS 2.12.4, o padrão é `source="catalog"`: a consulta usa o catálogo PySUS DuckLake e seu espelho em nuvem S3, filtrado para a origem FTP do DATASUS. Portanto, o INDICIA não baixa diretamente do servidor FTP do DATASUS. O FTP é a origem institucional dos dados espelhados; o caminho efetivo de entrega é o catálogo S3 do PySUS. A documentação dessa arquitetura está em https://github.com/AlertaDengue/PySUS/blob/main/docs/source/guides/ducklake.rst.

Antes de ler o conteúdo, o INDICIA confere o arquivo entregue: SIM aceita somente `DO{UF}{ANO}.parquet` (por exemplo, `DOAC2022.parquet`) e SINASC somente `DN{UF}{ANO}.parquet` (por exemplo, `DNAC2022.parquet`). Se o PySUS retornar outro nome ou mais de um arquivo, a consulta é recusada sem gerar CSV ou proveniência.

Os códigos, nomes, unidades e períodos devem ser conferidos nos catálogos oficiais antes de interpretar os resultados. As séries Ipeadata podem ser macroeconômicas, regionais ou sociais; o conector preserva as colunas territoriais quando presentes.

## Dados por município, ano a ano

    indicia baixar municipios --pasta ./dados                            # tabela oficial do IBGE
    indicia baixar sia --anos 2017-2024 --procedimento 030106 --pasta ./dados   # --uf SP para um estado
    indicia baixar populacao --anos 2017-2024 --pasta ./dados            # --por "Faixa Etária 1" para idade
    indicia baixar cnes --anos 2017-2024 --pasta ./dados                 # estabelecimentos por tipo
    indicia baixar leitos --anos 2019 --pasta ./dados                    # leitos-uti, equipamentos, medicos
    indicia baixar gasto --anos 2023 --uf SP --funcao 10 --pasta ./dados # gasto com Saúde (SICONFI)
    indicia baixar regioes --pasta ./dados                               # Regiões de Saúde
    indicia baixar habilitacoes --codigos 8201,8202 --pasta ./dados
    indicia baixar aps --serie aps --anos 2023 --pasta ./dados           # ab = metodologia antiga
    indicia baixar planos --anos 2023 --pasta ./dados                    # ANS
    indicia baixar tabnet --def sia/cnv/qa{uf}.def --uf SP --anos 2023 --pasta ./dados   # qualquer tabulação
    indicia baixar ibge --tabela 5938 --variavel 37 --periodo 2017-2023 --coluna pib --pasta ./dados

Cada base TabNet é uma ficha em `src/indicia/data/fichas_tabnet.json`: incluir outra é escrever mais uma. No assistente, escreva `cidades`.

Mortes, nascimentos, dengue, emprego, programas, contas, escolas e território:

    indicia baixar obitos --anos 2019-2023 --municipio 3543907 --pasta ./dados   # obitos-violentos, obitos-infantis, nascidos
    indicia baixar dengue --anos 2023 --mensal --pasta ./dados                   # sem --mensal, por ano
    indicia baixar emprego --anos 2019-2024 --pasta ./dados                      # CEMPRE (IBGE)
    indicia baixar bolsa-familia --anos 2019-2024 --pasta ./dados                # dezembro de cada ano
    indicia baixar receita --anos 2023 --uf SP --pasta ./dados                   # SICONFI
    indicia baixar ideb --etapa anos_finais --pasta ./dados                      # planilha do INEP
    indicia baixar area --pasta ./dados                                          # vizinhos, localizacao

Com `--municipio`, as bases por cidade trazem só as cidades pedidas.

### Retrato da cidade e cidades parecidas

    indicia retrato "Rio Claro" SP --anos 2019-2023
    indicia parecidas "Rio Claro" SP --criterios populacao,pib_por_pessoa --mesma regiao --comparar dengue,leitos

O `retrato` entrega uma tabela (indicador por ano, com a fonte) e um resumo em português; o que não veio fica vazio e é dito. O `parecidas` mostra os critérios e os pesos, que podem ser trocados. No assistente (e no botão do Colab), escreva `retrato`, `parecidas`, `grade` ou `pacote`.

Para juntar várias fontes numa tabela com uma linha por município e ano:

    indicia grade a.csv b.csv --municipios ibge_municipios.csv --anos 2017-2024 --saida painel.csv
    indicia pacote painel.csv --saida .

A `grade` liga códigos de 6 dígitos aos de 7 pela tabela do IBGE, trata o Distrito Federal, deixa vazio o que falta, recusa chave repetida (ou abre em colunas com `--separar`), grava à parte as linhas sem município e escreve a auditoria. O `pacote` junta grade, fontes, origens, auditoria, somas e citação.

Exemplo completo, com o caso das UPAs antes, durante e depois da COVID: [examples/upa/](examples/upa/README.md).

Testado ao vivo em 27/12/2026:

| Consulta | Resultado |
|---|---|
| SIA, 0301060096, Rio Claro (SP), 2017 a 2024 | 194.033; 195.624; 208.281; 146.939; 159.862; 364.691; 331.416; 342.569 |
| Habilitações de UPA (21 códigos) | 729 estabelecimentos (407 qualificados, 322 só habilitados) em 497 municípios |
| Municípios, Regiões de Saúde, leitos, UTI, equipamentos, médicos, estabelecimentos, população, planos, gasto, Atenção Primária | baixados e conferidos por amostra |

Atenção ao último ano do SIA: o atendimento de um ano pode ser processado no seguinte, e o INDICIA soma esses arquivos. Por isso o valor de um ano recente pode ser maior que o de uma tabela feita antes.

Limites: o SIA é o total do município por local de atendimento; competência de habilitação não é data de inauguração; `ab` e `aps` não são a mesma série; gasto é em reais correntes; tabelas TabNet com subtotais nas linhas são recusadas; nada disso mostra causa.

A ideia das fichas, da conferência da linha Total e da auditoria por checagem se inspirou no [brmunipanel](https://github.com/lucasguesse/brmunipanel) (licença MIT); nenhum código foi copiado.

## Catálogo organizado por tema

Os registros do catálogo são classificados em três temas estruturais: **Saúde**, **População** e **Economia**. Saúde contém dois itens DATASUS: microdados de óbitos (SIM) e de nascidos vivos (SINASC) por UF e ano. Os dois foram testados ao vivo em alguns estados e anos, registrados acima; isso não valida todas as combinações de UF e ano. População e Economia mantêm seus itens existentes.

A listagem textual é agrupada por tema, e a saída JSON de `indicia catalog list --json` mantém o campo `theme` em cada registro. A busca também considera o tema do item.

## Assistente interativo

O assistente começa apresentando somente os temas que possuem itens no catálogo. Na pergunta inicial, a pessoa pode escolher um tema pelo número ou digitar diretamente uma palavra (por exemplo, `selic`) para pesquisar no catálogo inteiro. Os números continuam selecionando temas; uma palavra inicia a busca global. Os resultados são apresentados em uma lista numerada e a pessoa escolhe o item pelo número antes de confirmar o download. Se nada for encontrado, o assistente avisa e solicita outra palavra. Para SIM e SINASC, o assistente pergunta UF e ano, valida cada resposta e permite `voltar` ou `sair`; antes da confirmação, mostra o sistema, a UF, o ano e o destino. Nas confirmações de todas as fontes, aceita `s`/`sim`, `n`/`não`/`nao`, além de `voltar` e `sair`. O arquivo CSV e seu registro de proveniência são salvos na pasta indicada (por padrão, `./dados`).

    indicia assistente

No Google Colab ou em um notebook:

    from indicia.assistente import assistente
    assistente()

No Colab, a escolha entre **Downloads do computador** e **somente nuvem** é feita antes do download. O assistente não mostra caminhos internos da nuvem e esconde a saída de progresso do PySUS. Em 25/12/2026 foram vistos no Colab real a escolha de cidade, a guarda na nuvem do Google e a entrega à pasta Downloads; os casos conferidos estão na seção de validação.

Para usar outra pasta fora do fluxo automático do Colab, a função também aceita `assistente(pasta="./meus_dados")`.

### Nota de privacidade sobre os microdados do SIM e do SINASC

SIM e SINASC contêm microdados. O INDICIA grava as colunas retornadas pelo PySUS em CSV sem decodificar, renomear, recodificar, filtrar ou transformar variáveis. Não tente identificar pessoas, reidentificar registros ou cruzar informações com essa finalidade. Os testes ao vivo cobrem só os estados e anos registrados acima; não validam todas as combinações de UF e ano.

## Entenda seus dados — SIM

Depois de baixar microdados do SIM pelo assistente, você pode pedir uma explicação da planilha. O INDICIA lê o CSV sem alterá-lo e grava um relatório de texto simples ao lado do arquivo, com dimensões, significado das colunas documentadas, valores vazios, códigos não reconhecidos e os campos de origem que já constam no arquivo `.origem.json`. O dicionário fica dentro do pacote e funciona sem internet.

As definições já cadastradas apontam para o Dicionário de Dados do SIM, versão 06/2025. LOCOCOR e CODMUNOCOR foram lidos no PDF oficial. Em IDADE, anos, meses e mais de 100 anos estão explicados; para menos de 1 mês os documentos consultados divergem, e o verbete avisa. Os demais verbetes vêm do esquema do PySUS; códigos só são validados quando há uma lista explícita no dicionário local. O CSV original não é recodificado nem copiado. No Colab, o relatório é incluído no ZIP de entrega.

## Entender, juntar, comparar e investigar

    indicia perfil arquivo.csv          # linhas, colunas, vazios, repetições; detalhes em .perfil.txt
    indicia juntar a.csv b.csv          # diagnóstico primeiro; só junta com o seu "s"
    indicia comparar antigo.csv novo.csv  # o que entrou, saiu ou mudou de tipo
    indicia historico arquivo.csv       # o que já foi feito com o arquivo
    indicia estudar ibge_sidra_population_gdp_2022.csv   # estudo exploratório com pacote de reprodução
    indicia catalogo --buscar dengue --ficha

No assistente, as palavras são `arquivo`, `juntar`, `comparar`, `investigar` e `cidades`.

Limites: o perfil lê CSV, TSV, Parquet, JSON, XLSX e ZIP com um único arquivo de dados; "parece município, ano ou data" é palpite pelo nome e formato. A junção mantém todas as linhas do primeiro arquivo e exige uma linha por código no segundo. A comparação não sabe qual linha virou qual: uma alteração aparece como uma saída e uma entrada. O estudo pronto é só o de população e PIB por pessoa, descreve associação e não mostra causa. O significado das colunas só aparece quando foi lido em fonte, e o resto fica "sem definição".

## Censo 2022: rendimento e aluguel por cidade

Para quem já tem os microdados da amostra (acesso controlado) baixados e com o ZIP extraído:

```
indicia censo
```

O programa pergunta a pasta, os estados e as cidades (ou todas) e grava um CSV que abre no Excel,
com média e mediana do rendimento do trabalho (geral, formal, informal e por setor), intervalo de
95% aproximado, número de entrevistas e proporção de domicílios alugados. Grupos com menos de 50
entrevistas não são divulgados. O Censo 2022 não informa o **valor** do aluguel.

Tudo é calculado no seu computador. A internet é usada só para buscar os nomes das cidades na API do
IBGE (vai apenas o número do estado). Os microdados não podem ser publicados nem enviados a terceiros.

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

Quatro consultas pela linha de comando foram testadas ao vivo em 24/12/2026 (as do assistente estão na seção anterior):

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

- Os testes reais cobrem somente as consultas, estados e períodos registrados neste README; outras tabelas, séries, intervalos e recortes não estão implicitamente validados.
- IPEA: somente séries numéricas.
- Os conectores DATASUS estão limitados ao SIM e ao SINASC, por UF e ano; outros sistemas do DATASUS não estão implementados.
- A interface gráfica Tkinter ainda não existe.
- O downloader genérico não implementa retomada de transferência nem extração ZIP; ZIP é suportado apenas para inspeção local, sem extração.

## Ciência e evidência

Os módulos de comparação de cenários, descoberta robusta, estabilidade de decisões e reprodutibilidade continuam disponíveis. Associação não é causalidade; a interpretação dos resultados permanece sob responsabilidade do pesquisador.

## Licença

INDICIA é distribuído sob a licença MIT (consulte `LICENSE`).
INDICIA is open source under the MIT License (see `LICENSE`). It is a standalone library: it can be used together with other projects and repositories, but it does not depend on any of them.

## Conferir um arquivo baixado

`indicia conferir dados_indicia.zip` diz se cada tabela continua igual ao que o comprovante registrou. No Colab, há um quadro opcional para isso. A conferência percebe alterações na tabela; não protege contra quem altere a tabela e o comprovante juntos.
