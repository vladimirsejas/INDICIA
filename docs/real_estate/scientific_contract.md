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
