# Plano do rio

Descobrir, baixar, entender, preparar, juntar, investigar e reproduzir com a mesma origem e o mesmo histórico.
Se o trabalho parar no meio, continue por este arquivo. Um branch e um PR em rascunho por fase, empilhados.

| Fase | Assunto | Situação |
|---|---|---|
| 1 | Entender qualquer arquivo | feita (`feature/rio-1-perfil`) |
| 2 | Dicionários versionados | feita (`feature/rio-2-dicionarios`) |
| 3 | Identidade e histórico | feita (`feature/rio-3-historico`) |
| 4 | Aquisição coerente | feita (`feature/rio-4-aquisicao`) |
| 5 | Juntar com segurança | feita (`feature/rio-5-juntar`) |
| 6 | O que mudou | feita (`feature/rio-6-mudou`) |
| 7 | Catálogo como porta de entrada | feita (`feature/rio-7-catalogo`) |
| 8 | Investigar e reproduzir | feita (`feature/rio-8-investigar`) |

## Decisões

### Fase 1
- O perfil lê tudo como texto (`src/indicia/perfil.py`), para não perder zeros à esquerda em XLSX e JSON. `read_dataset` continua como estava.
- "Parece município/ano/data" exige nome **e** formato (só formato, apenas para datas com barras ou traços). É palpite e o relatório diz isso.
- No assistente, a porta é a palavra `arquivo` no primeiro menu: numerar uma quarta opção mudaria os números que as pessoas e os testes já usam.
- O perfil dos arquivos baixados é gravado no assistente, não na biblioteca nem em `indicia baixar`, para não mudar a saída dos comandos.
- Três testes antigos mudaram só na lista de arquivos entregues no Colab, que agora inclui o `.perfil.txt` pedido nesta fase.
- O relatório mostra nomes de colunas e contagens, nunca valores.
- Medida com 300 mil linhas e 10 colunas (CSV de 16 MB, Windows, Python 3.14): 8,7 s e pico de 526 MB de memória.

### Fase 2
- `src/indicia/dictionaries.py` é a porta única; o arquivo do SIM ficou no mesmo lugar (testes e usuários apontam para ele) e ganhou só `verification`, `version` e `consulted_on`.
- SIM: LOCOCOR e CODMUNOCOR lidos no PDF oficial, IDADE conferida em parte, os outros seis continuam vindos do esquema do PySUS, e isso aparece escrito.
- SINASC: lido no PDF oficial "Estrutura de 1996 a 2019". Campos posteriores ou não transcritos ficam sem definição.
- IBGE, Banco Central e IPEA: só as séries do catálogo, pelos metadados oficiais lidos em 25/12/2026.
- `pib_por_pessoa_reais` é cálculo do INDICIA e não tem verbete; a fórmula está no `.origem.json`.
- A definição depende do conjunto registrado no `.origem.json`. Arquivo sem origem não ganha significado pelo nome da coluna.

### Fase 3
- `src/indicia/history.py`: contrato tipado, `schema_version` 1, em `<arquivo com extensão>.historico.json`. O `.origem.json` não mudou.
- Registram: downloads (conectores e `indicia download`), conversão, junção de população e PIB, perfil e estudo. A junção genérica entra na Fase 5.
- Só nomes de arquivo, hashes e parâmetros; nunca pastas nem valores.
- Falha ao gravar o histórico não desfaz o download nem a conversão.
- `indicia historico ARQUIVO` mostra o histórico em frases e avisa se o arquivo mudou.
- O ZIP do Colab passa a levar o histórico; os três testes que listam o ZIP mudaram só nisso.

### Fase 4
- Conectores e download genérico continuam separados; ambos têm `.standard()`, com os mesmos campos, e é esse bloco que vai para o histórico. O `.origem.json` e a saída de `indicia download` não mudaram.
- Cada conector declara `capabilities` (parâmetros, colunas, dependência opcional, cache).
- O cache trava por consulta (threads e processos): a segunda execução espera e usa o que a primeira baixou. Os arquivos `.lock` ficam no cache.
- A leitura do manifesto também é travada: sem isso, o teste de concorrência falhava às vezes no Windows (defeito já presente na `main`).
- Não mudou: se duas execuções gravarem na mesma pasta, a segunda continua recusando sobrescrever a tabela.

### Fase 5
- Uma só junção: ficam todas as linhas do primeiro arquivo e o segundo precisa ter uma linha por código. Assim nada é multiplicado; nos outros casos a resposta é "não junte", com o motivo, e não há como forçar.
- "Não junte" também quando nenhum código casa ou quando os períodos não se cruzam. Datas de nascimento não contam como período.
- Códigos de 6 e 7 dígitos: comparam-se os 6 primeiros, com aviso. As colunas originais não são alteradas.
- Havendo mais de uma ligação possível (residência ou ocorrência, por exemplo), a pessoa escolhe; o programa não decide.
- Não resume o segundo arquivo (agregar) sozinho: isso mudaria o significado dos números.
- A detecção de município (Fase 1) passou a tolerar até 30% de códigos fora das UFs, como 999999.

### Fase 6
- `indicia comparar ANTIGO NOVO` e a palavra `comparar` no assistente. Ordem de linhas e colunas não conta; "7" e "7.0" são o mesmo número; "007" e "7" não.
- Linhas são comparadas pelas colunas que existem nas duas versões. Sem chave declarada, uma linha alterada aparece como uma saída e uma entrada, e a tela diz isso.
- Nenhum valor é mostrado, só contagens e nomes de colunas.

### Fase 7
- A ficha (`catalog.CONFIRMADO`) só tem o que foi lido em 25/12/2026 nos metadados do IBGE, na página de dados abertos do Banco Central e nos metadados do Ipeadata. SIM, SINASC, portal IPEAData e a tabela combinada aparecem como "não verificado".
- Os campos antigos de `DatasetRecord` não mudaram.
- Dengue e câncer levam às mortes (SIM), com o aviso de que ali não há casos.
- O atalho por palavra comum só vale quando a pergunta é sobre ela; "população e PIB" continua na busca normal. Um teste antigo mudou: "dengue" no primeiro menu agora leva à base em vez de só orientar.

### Fase 8
- `study_from_file` e `indicia estudar` recebem a tabela preparada de população e PIB, com as fontes lidas do `.origem.json`; sem esse registro não há estudo.
- O relatório ganha `history`, e o pacote leva `.origem.json` e `.historico.json`, mesmo quando a tabela fica de fora por ser grande.
- A análise em si (`research.py`) não mudou. Nenhuma frase de causa.
- Personas roteirizadas nas fases com tela nova (1, 5, 6, 7 e 8).

## Retrato e cidades parecidas (27/12/2026)

As telas de grade e pacote no assistente, que faltavam, entraram junto com o retrato e as cidades parecidas. Limites: PIB termina no último ano publicado pelo IBGE; o Bolsa Família é o retrato de dezembro; o IDEB sai a cada dois anos; a localização é o centro do território.

## Dados por município (27/12/2026)

Antes de escrever qualquer coisa, o rio foi lido e os 450 testes rodados. O que havia para o pedido:

- **Pronto:** junção sem multiplicar linhas (inclusive município + ano, quando o segundo arquivo repete o município em vários anos), cache com resposta bruta e hash, `.origem.json`, histórico, comparação de versões (`mudancas.py`), porta de dicionários.
- **Parcial:** o transporte aceitava um pedido pronto, mas não havia POST pelos conectores; o SIDRA recusava mais de um período; o diagnóstico da junção aparecia na tela e não era salvo.
- **Inexistente:** TabNet, habilitações do CNES, atenção primária, planos de saúde, população por ano e idade, auditoria de integração.

Decisões:

- Um só conector TabNet para todas as tabulações, uma ficha por base; o que é de UPA fica em `examples/upa/`.
- Várias fontes se juntam com `grade`, no mesmo módulo da junção; `pacote` fica em `package.py`.
- Há arquivo nacional por município para SIA, população e CNES; a Região de Saúde pelo TabNet só existe por estado.
- O assistente ganhou a palavra `cidades`, pelo mesmo motivo da Fase 1: um quarto número mudaria os já usados.
- O SIA é o total do município por local de atendimento; não separa unidade nem residência.
- Habilitações são a situação na data da consulta; competência não é data de inauguração.
- A auditoria mede cobertura, não correção; nome nunca liga registros.
- Conferido ao vivo em 27/12/2026: Rio Claro (354390), procedimento 0301060096, 2017–2024, e 729 UPAs (407 qualificadas, 322 só habilitadas) em 497 municípios.

O que não deu: o gasto de todo o país leva muitas horas e não foi rodado inteiro; a definição oficial das colunas do e-Gestor e da ANS não foi lida.

## Medidas com 300 mil linhas (CSV de 16 MB, Windows, Python 3.14)

| Operação | Tempo | Pico de memória |
|---|---|---|
| perfil | 8,7 s | 526 MB |
| juntar com 800 municípios | 21,2 s | 616 MB |
| comparar duas versões | 12,0 s | 569 MB |

## O que falta

- Testar no Google Colab de verdade (envio de arquivo e ZIP) e com pessoas leigas reais.
- SIM: seis verbetes ainda vêm do esquema do PySUS, sem conferência no PDF oficial.
- SINASC: nem todos os campos do documento foram transcritos; anos depois de 2019 podem ter campos novos.
- Fichas de SIM, SINASC e portal IPEAData: tudo "não verificado".
- Estudo pronto para outras tabelas além de população e PIB.
- `indicia baixar` pela linha de comando não grava o perfil sozinho (use `indicia perfil`).
