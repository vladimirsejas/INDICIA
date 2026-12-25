# Plano do rio

Descobrir, baixar, entender, preparar, juntar, investigar e reproduzir com a mesma origem e o mesmo histórico.
Se o trabalho parar no meio, continue por este arquivo. Um branch e um PR em rascunho por fase, empilhados.

| Fase | Assunto | Situação |
|---|---|---|
| 1 | Entender qualquer arquivo | feita (`feature/rio-1-perfil`) |
| 2 | Dicionários versionados | feita (`feature/rio-2-dicionarios`) |
| 3 | Identidade e histórico | falta |
| 4 | Aquisição coerente | falta |
| 5 | Juntar com segurança | falta |
| 6 | O que mudou | falta |
| 7 | Catálogo como porta de entrada | falta |
| 8 | Investigar e reproduzir | falta |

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
