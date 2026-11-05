# Plano de execução

Atualização: 4/11/2026. Fase atual: início da Fase 1; fundação Python implementada,
sem funcionalidades de recomendação.

- [x] Auditar propostas, selecionar TasteLoop e registrar referências.
- [x] Definir arquitetura, avaliações, modelos, papéis, orçamento e evidências.
- [x] Validar carregamento das configurações ao abrir nova sessão no projeto.
- [ ] Fase 1: ambiente, contratos e fixtures.
- [ ] Fase 2: domínio, banco e isolamento.
- [ ] Fase 3: referências A/B por formulário.
- [ ] Fase 4: agente, ferramentas e limites.
- [ ] Fase 5: feedback e perfil.
- [ ] Fase 6: avaliações e resultados.
- [ ] Fase 7: interface e demonstração.
- [ ] Fase 8: documentação, vídeo e entrega.

## Fase 1 — tarefa 1

- Validação inicial concluída conforme relato do autor: Git, Python 3.12.16,
  uv 0.13.7, AGENTS.md, sandbox, Docs MCP e execução do researcher.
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
- Catálogo, contratos de domínio e fixtures ainda pendentes; Fase 1 permanece
  aberta. Próxima fatia: catálogo sintético determinístico, após revisão.

Atualizar em mudança de fase, bloqueio observado ou decisão relevante. Registrar comandos e artefatos nas evidências, não repetir logs completos aqui. Estimativas e critérios em [docs/03-roadmap-evaluation.md](docs/03-roadmap-evaluation.md).
