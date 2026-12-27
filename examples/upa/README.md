# Exemplo: registro de pronto atendimento por cidade (2017–2024)

O roteiro usa só os comandos do INDICIA. É um exemplo: troque códigos, anos e estados para
estudar outra coisa.

```
python examples/upa/roteiro.py --pasta dados_upa --uf SP
```

Sem `--uf`, baixa o Brasil inteiro (uma consulta por estado e por procedimento; leva horas).

| Pasta | O que é |
|---|---|
| `habilitacoes` | UPAs qualificadas (8201–8203, 8256–8260, 8266–8270) e habilitadas (8204–8206, 8241–8243, 8263, 8264) |
| `atendimentos` | SIA: todos os procedimentos 030106xxxx, separados, por município de atendimento e ano |
| `populacao`, `populacao_por_idade` | Estimativas do DATASUS |
| `pib` | SIDRA 5938 (até 2023) |
| `hospitais`, `prontos_socorros`, `unidades_basicas` | CNES, competência de dezembro |
| `juncao_N.csv` | Junções em sequência por município + ano |

## O que os números não dizem

- O SIA aqui é o **total do município por local de atendimento**, não a produção de cada UPA.
  Outros serviços da cidade também registram esses procedimentos.
- A lista de habilitações é a situação **na data da consulta**. As competências não são data de
  inauguração, então ela não diz quando cada UPA começou a funcionar.
- Registro não é atendimento: mudança no número pode vir de mudança no registro.
- "-" na fonte fica vazio no valor e aparece na coluna `_fonte`.
- O programa não aponta causa de nada.

Estudos relacionados: [REFERENCIAS.md](REFERENCIAS.md).
