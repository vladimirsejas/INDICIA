# INDICIA — roadmap

Este roadmap acompanha a implementação da branch `refactor/rio-unico`. Não confundir funcionalidades planejadas com recursos já disponíveis.

## Capacidades existentes

### Biblioteca científica
- Execução e comparação de cenários.
- Regras de decisão top-k e por limiar.
- Estabilidade de decisões, sobreposição e concordância de rankings.
- Varreduras exploratórias, relatórios e apoio à preparação de manuscritos.
- Manifestos e fingerprints de metadados de execução.

### Descoberta e aquisição de dados
- Catálogo curado e busca local por tema e palavras.
- Conectores para IBGE SIDRA, Banco Central SGS, Ipeadata e DATASUS SIM/SINASC via PySUS opcional.
- Serviço compartilhado de aquisição usado pela CLI e pelo assistente.
- Cache local, modo offline, hashes e manifesto.
- Download HTTP(S) genérico, explícito e limitado por tamanho.
- CSV/Parquet/JSON/XLSX/ZIP para leitura e inspeção local; TSV também é aceito pelo leitor.
- Validação de esquema e códigos municipais, auditoria de chaves e junções explícitas.
- Conversão explícita CSV/Parquet e registro de proveniência.

A validação ao vivo continua restrita às consultas, códigos e períodos registrados no README. A existência de um conector não significa que todas as consultas possíveis daquela instituição foram testadas.

## Próximas prioridades de consolidação

1. Separar o cache genérico das funções específicas do SIDRA atualmente em `sources.py`.
2. Definir uma interface de armazenamento para que conectores não dependam diretamente da implementação `DataStore`.
3. Separar leitura de arquivos, validação e preparação hoje reunidas em `data.py`.
4. Definir um contrato tipado e versionado de proveniência compartilhado pelos fluxos de aquisição, inspeção, conversão e análise.
5. Serializar operações concorrentes de leitura/atualização por chave de cache.
6. Avaliar leitura streaming para arquivos locais grandes.
7. Rever os estados de validação ao vivo do catálogo para que correspondam exatamente às evidências documentadas.

Essas mudanças devem ser incrementais, preservar a API pública e vir acompanhadas de testes de regressão.

## Evolução do produto — somente após estabilizar os contratos

- Interface gráfica local para busca, seleção de parâmetros, confirmação e inspeção.
- Descoberta institucional remota por adaptadores específicos, sem scraping indiscriminado.
- Mais fontes e formatos quando houver demanda demonstrável.
- Retomada de downloads e políticas de extração segura quando casos de uso reais justificarem.

## Princípios de decisão

- Manter um monólito modular enquanto ele atender ao uso local e à biblioteca.
- Não introduzir microsserviços, filas ou backend remoto sem necessidade operacional comprovada.
- Não tornar a interface gráfica dependência obrigatória da biblioteca.
- Não iniciar downloads sem ação explícita da pessoa usuária.
- Preservar arquivos brutos e registrar transformações de forma verificável.
- Não apresentar testes simulados como validação institucional ao vivo.
- Não confundir associação, robustez, incerteza, validação e causalidade.
