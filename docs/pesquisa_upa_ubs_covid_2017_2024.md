# Pesquisa nacional UPA × UBS — COVID-19 (2017–2024)

## Estado da execução em 26/12/2026

Foi criada a ramificação `pesquisa-upa-ubs-covid-2017-2024`, derivada de `main`, sem merge.

Foi adicionado o notebook `notebooks/pesquisa_UPA_UBS_COVID_2017_2024.ipynb`, com:
- tentativa de aquisição dos arquivos SIA/PA por UF e ano via PySUS;
- log de falhas e inventário SHA-256;
- esquema de harmonização municipal e cálculo de taxas por mil habitantes;
- auditoria de meses ausentes, zeros e saltos;
- classificação por cortes de 5%, 10% e 15%;
- estrutura para comparar UPA e UBS e agregar por Região de Saúde.

**A pesquisa nacional ainda não foi calculada.** Nesta execução não foi possível baixar, inspecionar e harmonizar os microdados nacionais SIA, SISAB, CNES e população do IBGE. Portanto, não há lista municipal, contagens de exclusão, classificação de Rio Claro ou resultados de cruzamento que possam ser apresentados honestamente. O notebook é o instrumento reproduzível para completar essa etapa; não contém resultados simulados.

## Decisões metodológicas que não podem ser flexibilizadas

1. **SIA não equivale automaticamente a número de atendimentos.** É produção ambulatorial. O código 03.01.06.009-6 é ponto de partida, não prova de cobertura completa de UPA.
2. **UPA deve ser identificada por CNES e competência.** Cadastro atual não identifica corretamente aberturas, fechamentos ou mudança de tipo ao longo de 2017–2024.
3. **Códigos SIGTAP adicionais ainda não foram validados.** Só devem entrar após checagem da descrição, vigência por competência e uso por estabelecimentos CNES classificados como UPA.
4. **SISAB precisa de definição operacional congelada.** “Atendimento individual” deve ser separado de consultas odontológicas, visitas domiciliares e outros registros. Mudanças de instrumento, validação, envio retroativo e cobertura precisam ser auditadas antes da comparação temporal.
5. **Denominadores:** usar estimativas anuais oficiais e identificar explicitamente o Censo 2022. Não misturar a contagem censitária com estimativas sem uma análise de sensibilidade documentada.
6. **Município de atendimento não é município de residência.** A análise por Região de Saúde é necessária para reduzir a leitura equivocada dos fluxos intermunicipais; se a fonte não permitir atribuição por residência, isso será declarado.
7. **Nenhuma exclusão apaga o município.** Cada regra gera uma categoria e motivo em tabela de auditoria. Municípios pequenos, séries incompletas, zeros, saltos e mudanças estruturais devem permanecer identificáveis.
8. **2025 é separado.** Só entra se houver 12 competências válidas e completas em cada fonte.

## Fontes para a pesquisa

- SIA/SUS: https://datasus.saude.gov.br/acesso-a-informacao/producao-ambulatorial-sia-sus/
- Dados Abertos SUS: https://dadosabertos.saude.gov.br/
- SISAB: https://sisab.saude.gov.br/
- CNES: https://cnes.datasus.gov.br/
- SIGTAP: http://sigtap.datasus.gov.br/
- IBGE/SIDRA: https://sidra.ibge.gov.br/
- ANS: https://www.gov.br/ans/pt-br/acesso-a-informacao/perfil-do-setor/dados-gerais
- Novo CAGED: https://pdet.mte.gov.br/novo-caged
- SIOPS: https://www.gov.br/saude/pt-br/acesso-a-informacao/siops

## Estudos próximos — não equivalentes à pergunta

- Medeiros, Costa e Cardoso (2021), [O efeito das UPAs na taxa de internações por condições sensíveis à atenção primária](https://doi.org/10.1590/1980-53575142rjl). Estudo municipal no Rio de Janeiro, 2000–2017, com diferenças-em-diferenças e internações por município de residência. Não é uma série nacional de utilização das UPAs após a pandemia.
- Bhalotra, Nunes e Rocha (2026), [Emergency care centers, hospital performance and population health](https://doi.org/10.1016/j.jpubeco.2026.105573). Avalia implantação de UPAs e efeitos sobre atividade hospitalar e saúde; o desenho e o desfecho diferem da descrição de trajetórias municipais UPA/UBS em 2017–2024.
- Lamonato, Sarti e Almeida (2024), [Effect of primary health care on the association between multimorbidity and emergency service utilization](https://doi.org/10.1590/1980-549720240062). Análise transversal da PNS 2019, útil para contexto da relação entre APS e utilização de emergência, mas não mede trajetórias municipais.

## Como executar

Abra o notebook no Colab:
https://colab.research.google.com/github/vladimirsejas/INDICIA/blob/pesquisa-upa-ubs-covid-2017-2024/notebooks/pesquisa_UPA_UBS_COVID_2017_2024.ipynb

O notebook gera logs e inventários. A etapa SISAB e as harmonizações CNES/IBGE ainda exigem exportações oficiais e validação dos esquemas antes de produzir as tabelas finais. Não interpretar arquivo ausente como zero nem apresentar resultados parciais como cobertura nacional.
