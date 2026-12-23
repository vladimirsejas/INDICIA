# Dicionário de dados

## Anúncios (arquivo do usuário)
municipality_code (7 dígitos IBGE), period (AAAA-MM), price_brl (>0), area_m2 (>0); opcionais: bedrooms,
property_type, operation (sale ou rent). Derivadas: ppm2_brl, price_real_brl, ppm2_real_brl.

## Séries mensais
- IPCA número-índice: IBGE SIDRA, tabela 1737, variável 2266.
- Selic acumulada no mês: BCB SGS 4390 (conferir o código ao rodar pela primeira vez).
- Saldo de crédito imobiliário (PF, total): BCB SGS 20612, milhões de reais.
- Concessões de crédito imobiliário (PF, total): BCB SGS 20704, milhões de reais.
- Índice de preço residencial: arquivo do usuário (period, value).
Valor real = valor nominal × IPCA da data-base ÷ IPCA do período; a data-base fica registrada.
