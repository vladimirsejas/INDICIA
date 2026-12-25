# INDICIA — auditoria arquitetural de consolidação

**Escopo:** branch `refactor/rio-unico`, PR #21.  
**Data da revisão:** 25/12/2026.

## Resumo

A direção de monólito modular é adequada ao tamanho e ao objetivo atual do INDICIA. A criação de `fluxo.py` reduziu o acoplamento entre CLI e assistente e estabeleceu um caso de uso compartilhado para aquisição institucional.

A arquitetura ainda não possui camadas totalmente independentes. Os conectores usam diretamente `DataStore`; `sources.py` combina cache genérico com funções específicas do SIDRA; `data.py` reúne leitura, validação e preparação; e a proveniência é montada em diferentes pontos do sistema.

## Achados e correções

### A1 — Identidade do cache não incluía a URL do endpoint

**Risco:** duas consultas com o mesmo identificador e parâmetros, mas URLs diferentes, poderiam compartilhar a mesma chave e devolver silenciosamente dados armazenados para outro endpoint.

**Correção:** a chave considera identificador, parâmetros e URL. Entradas legadas só são reutilizadas quando o manifesto confirma que URL e parâmetros correspondem ao pedido.

**Teste:** consultas equivalentes em dois endpoints produzem entradas distintas e preservam os dois conteúdos.

### A2 — Sufixo de cache não era validado

**Risco:** `DataStore.get()` validava `source_id`, mas aceitava um `suffix` sem restringir separadores de caminho.

**Correção:** o sufixo deve ser uma extensão simples, sem separadores de diretório.

**Teste:** rejeição de sufixos com travessia, caminho absoluto, barra invertida ou valor vazio.

### A3 — Publicação de CSV e comprovante

**Risco:** a publicação exclusivamente por hard link falhava em sistemas de arquivos que não oferecem esse recurso, como FAT/exFAT e alguns volumes virtuais.

**Correção:** publicação por hard link quando disponível e fallback para cópia em destino criado com `O_CREAT | O_EXCL`. O fallback não substitui arquivos existentes e remove o destino incompleto se a cópia falhar. O CSV é revertido se a publicação do sidecar falhar.

**Testes:** falha de `os.link` com `OSError` permite concluir a publicação dos dois arquivos; colisão de destino preserva o arquivo de terceiros; falha do sidecar remove o CSV recém-publicado.

### A4 — Documentação arquitetural

**Risco:** documentos duplicados descreviam o sistema de formas divergentes e misturavam capacidades implementadas com uma arquitetura futura.

**Correção:** manter somente `docs/ARCHITECTURE.md`, descrevendo interfaces, módulos, fluxos e limites observados no código. `docs/ARQUITETURA.md` é removido após a consolidação.

## Dívida arquitetural mantida

1. Separar o cache genérico das funções SIDRA em `sources.py`.
2. Definir um contrato de armazenamento para reduzir a dependência direta dos conectores em `DataStore`.
3. Separar leitores, validação e preparação hoje reunidos em `data.py`.
4. Definir um contrato tipado e versionado de proveniência.
5. Serializar operações concorrentes de cache por chave, não apenas a escrita do manifesto.
6. Avaliar uma abstração comum entre downloader genérico e aquisição institucional somente se reduzir duplicação sem esconder diferenças reais.
7. Considerar leitura streaming para arquivos locais grandes.

Esses itens permanecem como dívida técnica; não foram implementados nem apresentados como existentes nesta revisão.

## Limites da validação

Os testes automatizados usam respostas simuladas. A aprovação do CI não equivale a validação ao vivo de todas as instituições ou de todos os endpoints.
