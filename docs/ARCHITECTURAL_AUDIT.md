# INDICIA — auditoria arquitetural de consolidação

**Escopo:** branch `refactor/rio-unico`, PR #21.  
**Data da auditoria:** 25/12/2026.  
**Limite:** auditoria do estado desta branch; não representa uma revisão da `main`.

## Resumo executivo

A direção de monólito modular é adequada ao tamanho e ao objetivo atual do INDICIA. A criação de `fluxo.py` reduziu o acoplamento entre CLI e assistente e estabeleceu um caso de uso compartilhado para aquisição institucional.

A arquitetura, porém, ainda não possui camadas totalmente independentes. Os conectores usam diretamente `DataStore`; `sources.py` combina cache genérico com funções específicas do SIDRA; `data.py` reúne leitura, validação e preparação; e a proveniência é montada em diferentes pontos do sistema.

A auditoria priorizou corrigir riscos de integridade e alinhar a documentação, sem iniciar uma reorganização ampla que aumentaria o risco de regressão.

## Achados e correções

### A1 — Identidade do cache não incluía a URL do endpoint

**Risco:** duas consultas com o mesmo identificador e parâmetros, mas URLs diferentes, poderiam compartilhar a mesma chave e devolver silenciosamente dados armazenados para outro endpoint.

**Correção:** a chave nova considera identificador, parâmetros e URL. Entradas legadas continuam utilizáveis quando o manifesto confirma que URL e parâmetros correspondem ao pedido. Uma URL diferente cria uma entrada distinta.

**Teste:** consulta idêntica em dois endpoints deve produzir duas entradas e preservar os dois conteúdos.

### A2 — Sufixo de cache não era validado

**Risco:** `DataStore.get()` validava `source_id`, mas aceitava um `suffix` fornecido pelo chamador sem restringir separadores de caminho.

**Correção:** o sufixo agora deve ser uma extensão simples, sem separadores de diretório.

**Teste:** rejeição de sufixos com travessia, caminho absoluto, barra invertida ou valor vazio.

### A3 — Publicação de CSV e comprovante podia deixar saída incompleta

**Risco:** os nomes temporários eram determinísticos e a publicação sequencial podia deixar o CSV no destino se a gravação do sidecar falhasse. A verificação prévia de existência também não protegia contra uma corrida entre processos.

**Correção:** arquivos temporários únicos no mesmo diretório; publicação por hard link, que não substitui destinos existentes; rollback do CSV se a publicação do sidecar falhar; limpeza dos temporários.

**Limite:** não existe transação atômica multi-arquivo resistente a encerramento abrupto do processo entre as duas publicações. O código documenta esse limite em vez de prometer atomicidade que o sistema de arquivos não oferece.

**Testes:** falha simulada na publicação do sidecar deve remover o CSV recém-publicado; conflito criado por outro processo não deve ser sobrescrito nem removido.

### A4 — Documentação arquitetural descrevia componentes futuros como se fossem atuais

**Risco:** `ARCHITECTURE.md` descrevia uma aplicação desktop, camadas independentes e etapas de implementação que não correspondiam ao código da branch. `ENGINE_DESIGN.md` também afirmava que DATASUS e formatos como JSON, XLSX e ZIP não estavam implementados, embora existissem código e testes correspondentes.

**Correção:** os dois documentos foram reescritos para descrever interfaces, módulos, fluxos, conectores, formatos, dependências reais e limitações atuais.

## Arquitetura observada

- **Catálogo:** registros curados tipados e busca local; não há descoberta institucional remota genérica.
- **Conectores:** adaptadores por fonte, com validação e parsing, retornando `ConnectorResult`; dependem diretamente de `DataStore`.
- **Aquisição institucional:** `fluxo.py` coordena conectores e publicação de CSV + sidecar.
- **Download genérico:** `DownloadManager` é um fluxo separado, usado pelo comando `download`.
- **Armazenamento/cache:** `DataStore` e manifesto ficam em `sources.py`.
- **Inspeção/preparação:** leitura, validação, auditoria e junções ficam em `data.py`.
- **Proveniência:** conectores e fluxo montam metadados; `provenance.py` oferece JSON canônico, fingerprints e manifestos de execução.
- **Interfaces:** CLI e assistente de terminal; não há GUI desktop nem aplicação web.
- **Análise científica:** módulos de cenários e robustez são capacidades posteriores à aquisição, não dependências do fluxo de download.

## Dívida arquitetural mantida explicitamente

1. Separar o cache genérico das funções SIDRA atualmente em `sources.py`.
2. Definir uma porta/contrato de armazenamento para reduzir a dependência direta dos conectores em `DataStore`.
3. Separar leitores de arquivos, validação e operações de preparação hoje reunidos em `data.py`.
4. Definir um contrato tipado e versionado de proveniência para aquisição, inspeção, conversão e análise.
5. Serializar operações concorrentes de leitura/atualização por chave de cache, não apenas a escrita do manifesto.
6. Avaliar uma abstração comum entre o downloader genérico e a aquisição institucional somente quando isso reduzir duplicação sem esconder diferenças legítimas.
7. Considerar leitura streaming para arquivos locais muito grandes.

Esses itens não foram implementados nesta consolidação porque exigem decisões de compatibilidade e testes próprios. Não foram criados módulos vazios nem abstrações especulativas para aparentar separação.

## Fora do escopo

- reescrever conectores;
- alterar contratos públicos ou nomes de colunas;
- introduzir GUI, API web, banco de dados ou microsserviços;
- adicionar novas fontes;
- alterar a versão do pacote;
- fazer merge ou release.

## Verificação

Os testes novos cobrem identidade de cache por endpoint, compatibilidade com cache legado, validação de sufixo e falhas/conflitos na publicação dos arquivos.

A aprovação final depende da execução do CI após os commits desta auditoria. Testes automatizados com respostas simuladas não devem ser apresentados como validação ao vivo das instituições.
