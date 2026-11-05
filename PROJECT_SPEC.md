# TasteLoop — especificação v0.2

Estado: planta de engenharia concluída; fundação Python e catálogo sintético implementados na Fase 1, sem recomendações. Revisão de 4 de novembro de 2026.

**Propósito:** demonstrar a construção de um produto de IA que transforma uma intenção em recomendações válidas, registra feedback e mede o que melhora, com custo e permissões controlados.

**Mensagem do portfólio:** “Sei transformar um problema em um sistema de IA verificável: defino contratos, integro dados, comparo alternativas, uso agentes no desenvolvimento e justifico decisões com evidências.”

**Decisão:** construir TasteLoop primeiro. OrderOps permanece como alternativa posterior. A justificativa e os limites estão na [auditoria](docs/01-audit-decision.md).

## Recorte da v1

- Uma refeição para uma pessoa, em catálogo fictício, com preço do item e taxa de entrega conhecidos.
- Até três ofertas de restaurantes diferentes, respeitando orçamento total, disponibilidade, região de demonstração, preferência vegetariana conhecida e prazo estimado.
- Interface por formulário, disponível sem LLM, e interface conversacional com um agente e ferramentas limitadas.
- Personalização por atributos e perfil; comparação com popularidade sob os mesmos filtros.
- Feedback explícito e eventos de exposição, com atualização de perfil identificada como tal.
- Experimento offline separado, usando avaliações públicas históricas; sem misturar avaliações com pedidos reais.
- Demo identificada como demonstração; sem compras, pagamentos, integração comercial ou garantias alimentares.

## Decisões técnicas fechadas

Python 3.12, FastAPI, Pydantic, SQLite, SQLAlchemy, NumPy/scikit-learn, Jinja2 e JavaScript pequeno. OpenAI Python SDK com Responses API diretamente. Testes com pytest e Hypothesis; dependências resolvidas e travadas em `uv.lock` na primeira instalação.

Desenvolvimento no Codex desktop; Git local e GitHub quando a publicação for autorizada. Um agente na aplicação. Quatro papéis de subagentes no desenvolvimento, acionados por tarefas delimitadas. Configurações em `.codex/`.

Modelo inicial da aplicação: `gpt-6-luna`, esforço `low`, comparado a `gpt-6.1-sol` com esforço `medium`. Acesso à API e qualidade ainda precisam ser verificados na implementação. O modelo maior não será fallback automático.

## Documentos normativos

1. [Auditoria e escolha](docs/01-audit-decision.md).
2. [Arquitetura e contratos](docs/02-architecture.md).
3. [Sequência, avaliação e esforço](docs/03-roadmap-evaluation.md).
4. [Codex e agentes de desenvolvimento](docs/04-codex-workflow.md).
5. [Tokens, preços e limites](docs/05-token-budget.md).
6. [Evidências e apresentação](docs/06-portfolio-evidence.md).
7. [Referências verificadas](docs/07-references.md).

Em caso de conflito com a proposta anterior, esta revisão e os documentos numerados prevalecem. Qualquer mudança posterior de escopo, modelo ou avaliação exige registrar a decisão e repetir somente as verificações afetadas.

Nenhuma aplicação, chamada paga, experimento de recomendação ou implantação foi executado para concluir esta planta. A publicação pública do portfólio continua adiada.
