# Plano de execução

Atualização: 4/11/2026. Fase atual: Fase 2, T2 (persistência do catálogo).
Fase 1 encerrada no commit a339a4c. Plano da Fase 2 aprovado em princípio;
T1 encerrada pelo autor no commit fb2df21. T2 aprovada após revisão e correção CLI;
T3 e funcionalidades de produto não iniciadas.

- [x] Auditar propostas, selecionar TasteLoop e registrar referências.
- [x] Definir arquitetura, avaliações, modelos, papéis, orçamento e evidências.
- [x] Validar ambiente operacional: Git, Python, uv, sandbox, MCP e researcher.
- [ ] Verificar modelo/esforço efetivos e os papéis builder/evaluator do Codex.
- [x] Fase 1: ambiente, contratos e fixtures.
- [ ] Fase 2: domínio, banco e isolamento.
- [ ] Fase 3: referências A/B por formulário.
- [ ] Fase 4: agente, ferramentas e limites.
- [ ] Fase 5: feedback e perfil.
- [ ] Fase 6: avaliações e resultados.
- [ ] Fase 7: interface e demonstração.
- [ ] Fase 8: documentação, vídeo e entrega.

## Fase 1 — tarefa 1

- Ambiente operacional validado conforme relato do autor: Git, Python 3.12.16,
  uv 0.13.7, AGENTS.md, sandbox, conexão Docs MCP e execução do researcher.
  Configurações parcialmente verificadas: modelo/esforço efetivos e os outros
  três subagentes ainda não foram verificados.
- Git limpo confirmado antes da criação de `codex/phase-1-foundation`, a partir
  de `codex/blueprint`. A escrita no índice exigiu permissão adicional.
- Fundação: pacote em `src/tasteloop`, serviço FastAPI mínimo com `/health`,
  dependências do blueprint em `uv.lock`, pytest/HTTPX e Ruff.
- Cache uv local em `artifacts/private/uv-cache`; Python global preservado.
- Falha observada: resolução PyPI bloqueada por DNS no sandbox. Resolução
  repetida com permissão adicional; nenhuma chamada à API OpenAI.
- O bloqueio inicial de todos os sockets no teste impediu o `socketpair()`
  interno do asyncio no Windows. Ajustado para permitir loopback e bloquear
  conexões externas. O uv também usou cópia ao não conseguir criar hardlinks.
- O TestClient também ficou bloqueado no sandbox, mesmo sem o bloqueio de rede
  do teste. O mesmo teste passou fora do sandbox com permissão adicional;
  conexões externas continuaram bloqueadas pelo teste.
- Verificações concluídas: sync offline do lock, pytest (1 teste), Ruff,
  validação da planta e imports das dependências/SQLite em memória. Evidências
  e versões em [reports/phase-1-foundation.md](reports/phase-1-foundation.md).
- Ao encerrar a tarefa 1, catálogo, contratos de domínio e fixtures permaneciam
  pendentes; a próxima fatia proposta era o catálogo sintético determinístico.

## Fase 1 — tarefa 2

- Fundação `92584bf` aprovada pelo autor para esta fatia.
- Modelos de Restaurant, MealOffer e DeliveryQuote, duas áreas e cinco personas
  fictícias; geração local com seed 42, 30 restaurantes, 60 ofertas e 90 cotações.
- Snapshot em UTC fixo; dinheiro estritamente inteiro em centavos, referências,
  unicidade e intervalos temporais validados. Sem persistência ou regras de ranking.
- Corrigidas as descrições da validação parcial de configurações e do comando
  `ruff format --check` no relatório da fundação.
- Falha observada: diretório temporário padrão do pytest indisponível no sandbox.
  Temporários de teste direcionados para `artifacts/private/` nos comandos.
- Verificações: 43 testes do catálogo passaram no sandbox; suíte completa com
  44 testes passou fora dele, com aprovação para o teste ASGI. Ruff, validação da
  planta e diff passaram. Evidências em [reports/phase-1-catalog.md](reports/phase-1-catalog.md).
- Revisão desta fatia aprovada pelo autor, com melhorias incorporadas abaixo.
  Próximo marco proposto: domínio persistido e
  isolamento de sessão da Fase 2; sem início automático.

## Encerramento da Fase 1

- Reviewer executado na revisão independente; configuração declarada/roteada
  `gpt-6.1-sol/high`, sem telemetria independente do modelo/esforço efetivos.
- Limites temporais explícitos, Economia com três opções no cenário padrão e
  checksum histórico fixo implementados. Mudança intencional para `synthetic-v2`.
- Critérios técnicos da Fase 1 atendidos; Fase 2 não iniciada. Evidências em
  [reports/phase-1-catalog-hardening.md](reports/phase-1-catalog-hardening.md).

## Fase 2 — T1

- Mantidas as seis decisões propostas: catálogo/sessão/perfil nesta fase;
  sessão anônima com expiração absoluta de 24 h; GET de sessão; schema inicial
  sem Alembic; banco local fora do OneDrive; relógios separados para sessão e catálogo.
- Implementada infraestrutura síncrona, configuração injetável, abertura sem
  criação implícita, inicialização explícita do arquivo, FKs por conexão,
  controle transacional Python 3.12 e sessões ORM independentes com fechamento.
- Nenhum schema de domínio, importação de catálogo, rota de sessão ou CSRF
  implementado. T2 aguarda aprovação; sem push ou chamadas pagas.
- Branch local `codex/phase-2-sqlite-infrastructure`; criação exigiu permissão
  adicional para escrita em `.git`. Implementação sem delegação, um escritor;
  revisão independente delegada posteriormente conforme pedido do autor.
- Evidências e limites em [reports/phase-2-infrastructure.md](reports/phase-2-infrastructure.md).
- Revisão independente realmente executada pelo reviewer: nenhum achado crítico,
  P1 ou P2; ressalva P3 na força do teste de encerramento de sessão. Corrigida
  somente nos testes, com SQL real e detecção da regressão simulada em sucesso
  e exceção. Implementação preservada. Após correção: 10 testes de infraestrutura
  e 62 na suíte completa passaram; ASGI executado com permissão adicional.
- Autor autorizou encerramento após correção e commit local da T1; sem avanço
  para T2, push ou chamadas pagas.

Atualizar em mudança de fase, bloqueio observado ou decisão relevante. Registrar comandos e artefatos nas evidências, não repetir logs completos aqui. Estimativas e critérios em [docs/03-roadmap-evaluation.md](docs/03-roadmap-evaluation.md).

## Fase 2 — T2

- Persistência relacional completa de snapshots, restaurantes, ofertas, áreas,
  cotações e personas, com chaves/FKs incluindo snapshot_id, ordem preservada e
  reconstrução validada pelo contrato Pydantic e checksum histórico.
- Importação transacional e idempotente; divergência de conteúdo rejeitada,
  inclusive se os dados persistidos forem alterados fora do repositório.
- Schema v1 inicializado explicitamente apenas em banco vazio, validado em toda
  operação do catálogo. Sem migrações automáticas ou descarte de dados.
- Sem novas dependências, alterações à T1, ranking, soma/orçamento T3, sessões,
  push, merge ou chamadas pagas nesta tarefa. Implementação sem subagentes;
  revisão independente delegada ao reviewer por pedido do autor.
- Testes e limitações em [reports/phase-2-catalog-persistence.md](reports/phase-2-catalog-persistence.md).
  T2 aprovada pelo autor com correção de init --catalog e commit local autorizado.
  View legada mantida conforme decisão explícita; sem ampliar validação de schema.
  T3 não iniciada.
