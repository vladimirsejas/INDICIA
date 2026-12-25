# Mudanças

## Ainda sem lançamento (versão 0.2.0 em desenvolvimento)

- Download de dados do IBGE SIDRA, do Banco Central (SGS) e do Ipeadata, com cache e registro de origem.
- Mortes (SIM) e nascimentos (SINASC) do DATASUS por estado e ano, com a dependência opcional PySUS.
- Assistente em português, com temas e opções numeradas em linguagem comum.
- Comandos para inspecionar arquivos e converter CSV e Parquet.
- Notebook para usar no Google Colab, ainda não testado no Colab.
- `indicia perfil` e a opção "arquivo" do assistente: resumo de CSV, TSV, Parquet, JSON, XLSX ou ZIP (linhas, colunas, vazios, colunas constantes, linhas repetidas, colunas que parecem município, ano ou data), com detalhes em `.perfil.txt`. Os arquivos baixados pelo assistente ganham o mesmo resumo.
- Dicionários versionados com fonte, data e grau de verificação (SIM, SINASC e as séries do catálogo do IBGE, Banco Central e IPEA), mostrados no `.perfil.txt` dos arquivos baixados.
- Histórico de cada arquivo em `.historico.json` (downloads, conversões, junções, perfil e estudos) e o comando `indicia historico`.
- Duas execuções da mesma consulta não baixam duas vezes nem corrompem o cache.
- `indicia juntar` e a opção "juntar" do assistente: diagnóstico antes, explicação de quando não juntar e junção só com o sim.
- `indicia comparar` e a opção "comparar": linhas e colunas que entraram ou saíram e mudanças de tipo.
- Ficha de cada base (responsável, periodicidade, período, território, verificação), `indicia catalogo --ficha`, e busca por dengue, câncer, população e inflação.
- `indicia estudar` e a palavra "investigar": estudo da tabela de população e PIB a partir do arquivo preparado; o pacote de reprodução leva origem e histórico.
