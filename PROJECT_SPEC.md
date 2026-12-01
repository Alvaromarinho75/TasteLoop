# TasteLoop — especificação v0.2

Estado em 5/11/2026: Fases 1 e 2 concluídas e aprovadas pelo autor, incluindo
auditoria T6 e correção P2. Persistência SQLite, dinheiro/cotações, sessões,
perfis, API de sessão e recomendações HTTP disponíveis.
A conversação permanece planejada. Evidências da Fase 2 em
[reports/phase-2-integration-audit.md](reports/phase-2-integration-audit.md).
Planejamento da Fase 3 aprovado; T1 documental oficialmente aprovada e encerrada,
com contratos e critérios no [protocolo v1](docs/08-phase-3-protocol.md).
T2 de elegibilidade comum aprovada e encerrada após P3, sem ranking ou nova API;
evidências em [reports/phase-3-eligibility.md](reports/phase-3-eligibility.md).
T3 implementa a referência A com fixture artificial separada e ranking completo,
aprovada e encerrada após P3, sem B/API/UI; [evidências](reports/phase-3-popularity.md).
T4 acrescenta B por categorias/contexto, aprovada e encerrada após os dois P3, com fallback explícito e
novidade zero; sem API/UI ou aprendizagem. [Evidências](reports/phase-3-personalization.md).
T5 integra a API protegida de recomendações e foi encerrada após os dois P3,
sem formulário ou persistência de interações. [Evidências](reports/phase-3-recommendation-http.md).
A T6 do formulário local A/B está aprovada e concluída. [Evidências](reports/phase-3-minimal-form.md).
A T7 e a conclusão técnica da Fase 3 estão oficialmente aprovadas.
[Auditoria integrada](reports/phase-3-integration-audit.md). O autor aprovou
oficialmente a T1 documental da Fase 4 e o
[protocolo da condição C](docs/09-phase-4-protocol.md) em 18/11/2026.
A conversa offline de vários turnos opera no checkout local. O bloco 4B
conecta a camada de serviço ao HTTP e à interface de demonstração.
A Fase 5 registra as ofertas entregues para exibição e aplica feedback
idempotente aos pesos derivados usados por B e C.

**Propósito:** demonstrar a construção de um produto de IA que transforma uma intenção em recomendações válidas, registra feedback e mede o que melhora, com custo e permissões controlados.

**Mensagem do portfólio:** “Sei transformar um problema em um sistema de IA verificável: defino contratos, integro dados, comparo alternativas, uso agentes no desenvolvimento e justifico decisões com evidências.”

**Decisão:** construir TasteLoop primeiro. OrderOps permanece como alternativa posterior. A justificativa e os limites estão na [auditoria](docs/01-audit-decision.md).

**Restrição permanente — 5/11/2026:** orçamento de gastos adicionais de R$ 0
para desenvolvimento, testes, demonstração e operação. O projeto deve funcionar
sem APIs pagas, créditos promocionais, trials ou serviços que exijam contratação.
Chamadas pagas OpenAI permanecem desabilitadas por padrão; qualquer exceção exige
autorização explícita do autor para escopo e teto definidos, sem habilitar
faturamento/contratar serviços implicitamente. Esta decisão prevalece sobre
orçamentos e rodadas live propostos anteriormente.

## Recorte da v1

- Uma refeição para uma pessoa, em catálogo fictício, com preço do item e taxa de entrega conhecidos.
- Até três ofertas de restaurantes diferentes, respeitando orçamento total, disponibilidade, região de demonstração, preferência vegetariana conhecida e prazo estimado.
- Interface por formulário e conversa offline gratuita por regras, com ferramentas limitadas. Uma prova opcional com LLM local requer nova aprovação e respeita o orçamento adicional de R$ 0.
- Personalização por atributos e perfil; comparação com popularidade sob os mesmos filtros.
- Feedback explícito e eventos de exposição, com atualização de perfil identificada como tal.
- Experimento offline separado, usando avaliações públicas históricas; sem misturar avaliações com pedidos reais.
- Demo identificada como demonstração; sem compras, pagamentos, integração comercial ou garantias alimentares.

## Decisões técnicas fechadas

Python 3.12, FastAPI, Pydantic, SQLite, SQLAlchemy, NumPy/scikit-learn, Jinja2 e JavaScript pequeno. O SDK OpenAI já travado fica reservado à integração opcional autorizada, sem dependência operacional dele para o fluxo obrigatório. Testes com pytest e Hypothesis; dependências resolvidas e travadas em `uv.lock` na primeira instalação.

Desenvolvimento no Codex desktop; Git local e GitHub quando a publicação for autorizada. Um agente na aplicação. Quatro papéis de subagentes no desenvolvimento, acionados por tarefas delimitadas. Configurações em `.codex/`.

Candidatos do plano anterior para eventual experimento autorizado: `gpt-6-luna`,
esforço `low`, e `gpt-6.1-sol`, esforço `medium`; não são requisitos de execução.
O modo conversacional offline será identificado como determinístico/limitado,
sem alegar geração ou qualidade equivalente a LLM. A implementação local
do 4A usa regras e o mesmo recomendador B. Não haverá fallback automático
para API ou modelo pago.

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
