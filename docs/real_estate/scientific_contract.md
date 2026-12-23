# Contrato científico — módulo imobiliário e financeiro

## Pergunta do estudo piloto
As relações observadas entre juros, crédito imobiliário e preços residenciais permanecem estáveis quando
mudam a especificação, o indicador de preço (nominal ou real) e o período?

## Decisões fixadas antes de programar
1. **Preços:** o módulo não baixa índices de preço de fontes com licença própria (como o FipeZAP). O usuário
   fornece o arquivo (`period`, `value`) e o INDICIA registra o hash. A licença de cada índice deve ser conferida.
2. **Primeiro produto:** o piloto "juros, crédito e preços". Sem interface gráfica agora.
3. **Cobertura:** não se força igualdade entre bases; usa-se a interseção real dos meses, e lacunas internas são recusadas, não preenchidas.

## Conceitos que não se misturam
Preço anunciado não é preço de transação. Cotação de fundo imobiliário não é preço de imóvel físico. Valor nominal
e real ficam em colunas distintas. Sensibilidade não é incerteza; robustez não é validade.

## Regras que os testes garantem
Nominal e real não se confundem; séries mensais só se juntam por meses comuns; nada é preenchido em silêncio;
duplicidade de município-mês ou de mês é recusada; amostra com menos de 36 observações é pulada e registrada;
mudar a janela de tempo mostra o n e as datas de cada especificação; mesmos dados e parâmetros dão o mesmo resultado.

## Interpretação
Todas as especificações pré-declaradas (cenários A a D, defasagens 0, 1, 3 e 6, três janelas) são relatadas, sem escolher a mais
conveniente. Associação em diferenças mensais não demonstra que a Selic causou a variação dos preços.

## Identificação
Projeto: INDICIA Real Estate & Finance. Estudo: "Juros, crédito e preços imobiliários no Brasil: avaliação da robustez das
relações entre condições financeiras e mercado residencial". Período: de 2014-01 ao último mês comum disponível; se a
cobertura comparável começar depois de 2014, o relatório mostra isso (função `comparable_window`). Frequência mensal.
Natureza: pesquisa empírica observacional. Não é previsão de preços nem recomendação de investimento.

## Hipóteses (examinadas sem pressupor que sejam verdadeiras)
H1 preços reais associados a condições de crédito; H2 a relação juros-preços varia entre cidades (`run_h2_city_heterogeneity`);
H3 nominal ou real altera a interpretação (cenários A e C); H4 crédito-preços depende da especificação e do período (B e janelas);
H5 o IFIX não equivale ao preço de imóveis físicos (`run_h5_ifix`).

## Fontes e papéis
FipeZAP: preços anunciados (venda e locação). Banco Central: crédito e Selic. IBGE: IPCA para deflação. B3: IFIX, retorno total.
FGV IBRE: IVAR, complementar. O catálogo completo, com unidade, periodicidade, licença e limitações, está em
`real_estate_series_catalog()` e pode ser gravado em JSON por `write_series_catalog()`. Itens marcados "conferir"
(licenças, cobertura do FipeZAP, quebras metodológicas) não foram verificados pelo INDICIA e devem ser conferidos na fonte.

## Armazenamento
CSV/XLSX só como entrada; dados brutos imutáveis, com SHA-256 e data de extração; resultados em JSON; a análise já
armazenada se reproduz sem internet (`--offline`). Gravação de bases analíticas em Parquet fica para a próxima entrega.

## Critérios de conclusão
Fontes identificadas, dados originais preservados, transformações documentadas, registros excluídos contabilizados,
cenários reproduzíveis, comparações testadas, limitações explícitas, testes aprovados.
