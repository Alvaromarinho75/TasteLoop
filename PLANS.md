# Plano de execução

## Estado atual em 02/12/2026

A demo local está entregue com formulário A/B, conversa offline por regras
e feedback idempotente. A primeira avaliação offline está registrada no
relatório do 6B. O README é a apresentação principal do portfólio.

**Última validação da interface.** A suíte no Windows passou com **549 testes**,
incluindo Firefox desktop e largura móvel emulada de **390 × 844 px CSS**.
[Registro da Fase 7](#fase-7--concluída-em-01122026)

**Pendência da Fase 8.** Falta minha reprodução pessoal no Windows seguindo
o README. O vídeo foi dispensado. A promoção a main e a visibilidade ficam
para uma decisão posterior. [Passos de reprodução](README.md#iniciar-a-demo-no-windows)

| Marco | Entrega | Evidência |
| --- | --- | --- |
| 1–2 | Catálogo sintético, domínio de preços e persistência com isolamento de sessão | [Catálogo](reports/phase-1-catalog-hardening.md) · [Auditoria de integração](reports/phase-2-integration-audit.md) |
| 3 | Comparação por formulário entre popularidade e personalização | [Auditoria](reports/phase-3-integration-audit.md) · [Formulário](reports/phase-3-minimal-form.md) |
| 4 | Conversa offline com esclarecimento e o mesmo recomendador de B | [Protocolo](docs/09-phase-4-protocol.md) · [Registro do bloco](#plano-de-trabalho-de-30112026) |
| 5 | Feedback idempotente e atualização de preferências | [Registro](#evidência-da-fase-5--feedback-no-checkout-local) · [Testes](tests/test_feedback.py) |
| 6A–6B | Regras congeladas e avaliação de ranking e conversa | [Protocolo](docs/10-evaluation-protocol.md) · [Resultados](reports/phase-6-evaluation.md) |
| 7 | Interface aprovada em Firefox desktop e largura móvel emulada | [Verificação no Windows](#fase-7--concluída-em-01122026) |
| 8 | Apresentação escrita revisada e reprodução pessoal pendente | [README](README.md) · [Registro](#fase-8--apresentação-no-readme) |

## Fase 8 — apresentação no README

O fechamento da Fase 7 foi publicado na branch privada
`codex/demo-checkpoint` (`7c3df56ddc0cdb9ff4d7d715163da4aa2331225a`).
O Codex reproduziu a inicialização em Linux em uma cópia limpa, com SQLite
temporário. Confirmou a página e os caminhos de conversa, paridade e feedback
via HTTP. O navegador local estava sem o binário Chromium e o download
retornou HTTP 403. `check.py full` passou com 545 testes aprovados e
quatro testes opcionais de Firefox pulados.
O autor escolheu o README como apresentação principal e dispensou o vídeo.
A Fase 8 fecha com a documentação revisada e a reprodução pessoal da demo
no Windows, ainda pendente de confirmação do autor. A publicação pública
fica para decisão posterior. [Apresentação](README.md) ·
[Início da demo no Windows](README.md#iniciar-a-demo-no-windows)

## Fase 7 — concluída em 01/12/2026

No PowerShell do autor, o caso móvel passou em 8,94 s e mediu
**390 × 844 px CSS** nas duas navegações. A suíte completa terminou
com **549 testes aprovados em 118,75 s** e `PASS: ui`, incluindo o
fluxo por teclado no Firefox desktop e na viewport móvel emulada.
A reprodução pessoal da demo no Windows pertence à Fase 8.

O primeiro ensaio no PowerShell teve 548 aprovados e uma falha.
`WebDriver:SetWindowRect` produziu 500 × 759 px CSS no caso estreito.
O teste passou a aplicar as dimensões à viewport da aba via WebDriver
BiDi, preservando as asserções de largura, teclado e feedback.
No ambiente Windows do Codex, os ensaios anteriores pararam na
inicialização do Firefox, com `WinError 10054`.

A demo identifica lista e posição em cada oferta. O recibo identifica
a ação e a oferta e permite consultar novamente. Com o mesmo contexto,
B mostra a mudança de posição. A revisão independente reconferiu a
preservação de centavos de 64 bits e o vínculo de cada recibo à sua
oferta. O protocolo e os cenários congelados permanecem inalterados.
Gasto adicional de R$ 0.

## Fase 6B — primeira medição em 01/12/2026

Os dois experimentos de `tasteloop-6a-v1` foram executados e revisados.
Na UCI, B ampliou a cobertura de 12 para 69 restaurantes (de 130) e
ficou abaixo de A em NDCG@5, Recall@5 e diversidade por lista. Nos
cenários reservados da conversa offline, foram 19/19 casos aplicáveis,
25/25 turnos, 14/14 paridades, zero ocorrências inseguras e um caso
fora do escopo offline. O ZIP oficial e as primeiras saídas foram
preservados fora do Git. O revisor recalculou A × B de forma independente
e reproduziu a saída reservada de B × C. O modo quick teve 10 aprovados.
O check oficial full passou com 545 aprovados e dois testes opcionais
de Firefox pulados. A validação em Firefox foi concluída na Fase 7.
R$ 0 adicionais.
[Resultados, limitações e reprodução](reports/phase-6-evaluation.md)

## Plano de trabalho de 30/11/2026

Fases 1–3 aprovadas. A T1 da Fase 4 fixou o protocolo. A T2 foi integrada
ao **4A** com seus 92 testes aprovados de novo. O 4A está implementado e
revisado no checkout local, com a suíte completa bloqueada neste ambiente.
O [repasse ao implementador](prompts/development/phase-4a.md) delimita o
trabalho. O 4B está implementado e revisado no checkout local. A validação
no Firefox foi concluída na Fase 7.

| Bloco | Entrega e critério para fechar |
| --- | --- |
| 4A | Conversa offline no serviço, com estado efêmero por sessão. Demonstrar esclarecimento em dois turnos e paridade com B. |
| 4B | Integrar o serviço a HTTP, revogação e interface mínima. Verificar as duas ordens da corrida com exclusão da sessão e o fluxo em Firefox. |
| 5 | Registrar exposição e feedback idempotente, mostrando o efeito reproduzível no perfil e na recomendação seguinte. Reavaliar a divisão se a migração exigir decisão de compatibilidade. |
| 6A | Protocolo de avaliação v1 congelado antes da primeira medição. Verificadores e cenários reservados preparados. |
| 6B | Executar os dois experimentos congelados e registrar resultados em relatório local. |
| 7 | Fluxo aprovado em Firefox desktop e viewport móvel emulada a 390 px CSS. |
| 8 | README como apresentação principal e reprodução no Windows pelo autor. |

Nos blocos 4A e 4B, registrar no fechamento quantas intervenções do autor foram
necessárias durante a execução, quantas rodadas de correção seguiram à revisão
e quais critérios do bloco ficaram sem evidência. Usar as duas entregas para
ajustar o tamanho da Fase 5.

Evidência 4A em 30/11/2026. “Até 30, no Norte” pediu esclarecimento
`budget_or_eta`, sem consulta a B. “30 min” manteve Norte e usou o orçamento
de R$ 50 do perfil. A comparação com B direto teve 10 candidatos com a
mesma ordem interna, projeção e fatos. Ofertas exibidas `offer-013`,
`offer-033` e `offer-020`.

O reviewer encontrou um P2 na janela entre a leitura final do perfil e a
publicação. A coordenação no `SessionStore` compartilhado passou a ordenar
a revalidação e a publicação com mutações de sessão. A regressão de
concorrência e o retorno do reviewer confirmaram a correção. A purga de
estado junto ao `DELETE` HTTP segue para o 4B.

Indicadores do piloto 4A. Zero intervenções do autor durante a execução,
uma rodada de correção após a revisão e um critério sem evidência neste
ambiente, o pytest completo. A rodada dirigida final teve 105 aprovados.
A rodada sem os cinco módulos com `TestClient` teve 414 aprovados e um
Firefox opcional pulado, antes da última asserção dirigida de oferta única.
`python scripts/check.py full` passou Ruff,
formatação, plano e diff, mas a sondagem de loopback do asyncio impediu a
etapa pytest no Windows. Reexecutar o mesmo comando no PowerShell normal
com a barreira offline do script. R$ 0 adicionais.

Evidência 4B em 30/11/2026. A API de conversa usa as proteções e a cota
do formulário. A exclusão revoga a sessão e purga suas conversas e reservas
sob a mesma coordenação da publicação. Os testes HTTP sincronizados
verificaram ambas as ordens, incluindo o isolamento do segundo visitante.
Com o perfil Rapidez fictícia, “Até 30, no Norte” pediu esclarecimento.
“30 min” aplicou Norte, prazo de 30 minutos e orçamento de R$ 50, com
10 candidatas e as ofertas `offer-005`, `offer-020` e `offer-051`, iguais
ao B direto. O reinício devolveu 204 e preservou a sessão.

O reviewer confirmou as correções de descarte de respostas atrasadas e de
limpeza do histórico ao perder a referência. Entre abas cooperantes, o
descarte depende de `BroadcastChannel` e de a notificação chegar antes do
processamento da resposta antiga. O reviewer reproduziu essa ordem em Node,
sem executar Firefox.

Indicadores do piloto 4B. Zero intervenções do autor, uma rodada de
correção após a revisão e dois critérios pendentes de evidência, o fluxo no
Firefox real e a execução integral pelo comando de fechamento. O
`check.py ui` passou Ruff, formatação, plano, diff e sintaxe JavaScript,
mas o loopback impediu a etapa pytest. Em uma execução complementar com
cliente ASGI em processo, loop de teste sem sockets e barreira offline,
525 testes passaram e os dois testes Firefox ficaram pulados. No fechamento
do 4B, faltava executar `python scripts/check.py ui` no PowerShell normal com
`TASTELOOP_TEST_FIREFOX` configurado. A execução foi confirmada na
[Fase 7](#fase-7--concluída-em-01122026).
R$ 0 adicionais. Feedback e perfil pertencem à Fase 5.

## Evidência da Fase 5 — feedback no checkout local

O schema v3 adiciona exposições, posições por coluna e eventos por sessão.
A migração explícita preserva catálogo e dados privados do v2. O formulário
e C entregam `X-TasteLoop-Exposure`; A/B distinguem posições por política
solicitada. O servidor grava a oferta entregue para exibição, sem assumir
que a pessoa a viu. O feedback aceita quatro tipos e preserva no recibo o
efeito original nos reenvios. Um evento e a alteração do perfil são
confirmados juntos, com cota de efeito por oferta, tipo e dia UTC.

Demonstração com o perfil Rapidez fictícia em sessão nova, Norte e ETA 30.
A ordem de A ficou `offer-047`, `offer-042`, `offer-051`. Um `like` na
terceira oferta de B (`offer-051`) elevou o peso de cozinha brasileira de
0 a +1 e a versão do perfil de 1 para 2. B passou de `offer-005`,
`offer-020`, `offer-051` para `offer-005`, `offer-051`, `offer-022`.
Reenvios concorrentes retornaram o mesmo recibo e deixaram um único evento
e um único incremento de versão. A segunda sessão manteve perfil e listas.

O reviewer reproduziu um P2 em que o turno expirado gravava exposição.
A publicação agora valida a reserva e o prazo antes de gravar.
A regressão em SQLite passou na revisão de retorno. Em C, um perfil
alterado exige reiniciar a conversa; a elegibilidade continua comum a A,
B e C.

Verificação em 01/12/2026. Suíte complementar offline com transporte ASGI
em processo e loop de teste sem sockets teve 535 aprovados e 2 pulados
(os dois testes Firefox). Incluiu HTTP, migração v2 preenchida e reabertura,
reenvio concorrente e falha transacional. O comando `check.py ui` passou
Ruff, formatação, plano, diff e sintaxe JavaScript, mas a sondagem de loopback
do Windows impediu a execução oficial de pytest e Firefox. A validação real
do navegador segue pendente. R$ 0 adicionais.

## Fase 6A — protocolo congelado em 01/12/2026

A [versão `tasteloop-6a-v1`](docs/10-evaluation-protocol.md) fixa a origem,
o split e os denominadores de A × B, e a visão autorizada e os oráculos de B × C.
O [arquivo congelado](evals/conversation-v1.json) tem 20 cenários de
desenvolvimento e 20 reservados, separados por família de formulação. A UCI
e o conjunto reservado permanecem sem execução.

O reviewer confirmou a ausência de vazamento direto para o treino
e a igualdade de candidatos. Após correções, reconferiu a ingestão CSV,
o oráculo independente de elegibilidade, a visão pré-turno para B e
os denominadores e tempos de conclusão. Parecer final sem bloqueio.
O 6B começa no roteiro de proveniência e comandos do protocolo. R$ 0 adicionais.

Verificações do 6A. Dez testes dirigidos passaram com dados artificiais e
cenários de desenvolvimento. A suíte complementar em processo teve
545 aprovados e dois testes Firefox pulados. O `check.py full` passou
Ruff, formatação, validação de documentos e diff. A sondagem de loopback
do Windows bloqueou a etapa pytest desse comando. A evidência em Firefox
permanece pendente das fases anteriores.

SHA-256 do protocolo no congelamento
`2fb009ba46d4fcf2f1d7cc6f5f2831291e0120c8272fb50d1ac92652856125a2`.
SHA-256 dos cenários
`13c15bf2af103ebbfa48aa6a7eb1ee8c944536e94a17d8100914f6bc415545d6`.

## Histórico das fases

Atualização: 18/11/2026. Fase 2 concluída e aprovada; T1 documental da Fase 3
oficialmente aprovada e encerrada. T2 de elegibilidade aprovada e encerrada após P3;
T3 de popularidade sintética aprovada e encerrada após P3; T4 de B aprovada e
encerrada após os dois P3. T5 de recomendações HTTP aprovada tecnicamente e
encerrada após os dois P3 da revisão independente.
Fase 1 encerrada no commit a339a4c. Plano da Fase 2 aprovado em princípio;
T1 encerrada pelo autor no commit fb2df21. T2 encerrada no commit 0418567.
T3 encerrada e publicada no commit 2e6827c. T4 encerrada/publicada em 5727860;
T5 encerrada/publicada em bce5ce2. T6 e encerramento técnico da Fase 2
oficialmente aprovados pelo autor após correção P2 na importação programática.
Elegibilidade comum, referências A/B e API de recomendações concluídas.
T5 publicada em `63b0c653`. T6 definitivamente aprovada e encerrada localmente
após correção do Firefox e dos dois P3. T7 e conclusão técnica da Fase 3
oficialmente aprovadas em 18/11/2026. A T1 documental da Fase 4 está aprovada.

Restrição permanente registrada em 5/11/2026: R$ 0 em gastos adicionais de
desenvolvimento, testes, demo e operação. Sem dependência de API paga,
créditos/trials ou contratação. Live desligado por padrão; exceção só com
autorização explícita. Conversação offline gratuita obrigatória em fase futura,
sem alegar equivalência a geração real por LLM. Propostas live/US$ 5/US$ 2
anteriores ficam substituídas ou opcionais não autorizadas. T5 mantém seu escopo.

- [x] Auditar propostas, selecionar TasteLoop e registrar referências.
- [x] Definir arquitetura, avaliações, modelos, papéis, orçamento e evidências.
- [x] Validar ambiente operacional: Git, Python, uv, sandbox, MCP e researcher.
- [ ] Verificar modelo/esforço efetivos e os papéis builder/evaluator do Codex.
- [x] Fase 1: ambiente, contratos e fixtures.
- [x] Fase 2: domínio, banco e isolamento.
- [x] Fase 3: referências A/B por formulário, auditadas e aprovadas.
- [ ] Fase 4: agente, ferramentas e limites.
- [ ] Fase 5: feedback e perfil.
- [ ] Fase 6: avaliações e resultados.
- [x] Fase 7: interface e demonstração.
- [ ] Fase 8: apresentação no README e reprodução pelo autor no Windows.

## Fase 4 — T1: protocolo da condição C

- Base `1df870ccb8368e62758893fcb07023b715f8bd00`. O autor aprovou o
  caminho determinístico offline com o serviço B e autorizou apenas a T1.
- [Protocolo v1](docs/09-phase-4-protocol.md) aprovado oficialmente em 18/11/2026.
  Fixa gramática, precedência, estado efêmero, contratos, controles HTTP,
  oráculos e critérios de paridade. Os contratos da conversa registram o
  perfil explícito disponível e excluem histórico e `prefer_variety`.
- Revisão independente em leitura favorável após esclarecer a ordenação
  entre revogação de sessão e publicação de turno, os casos de recuperação
  e a precisão de valores no navegador. Evidências desta T1 são documentais.
- Encerramento documental publicado em `3a620b7847e0d627a4f3e242d93d47e7dd108208`,
  na branch `codex/phase-4-protocol`. R$ 0 adicionais. Qualquer prova de LLM local
  depende de nova aprovação.

## Fase 4 — T2: interpretação de um turno

- Interpretador determinístico em `src/tasteloop/conversation_intent.py`
  com edições explícitas, retorno à herança por `None` e pendências ordenadas.
  Perguntas anteriores chegam como argumento da chamada, sem memória própria.
  Pedidos recusados não retornam edições. Áreas ficam limitadas à gramática
  da demonstração e sua disponibilidade no catálogo fica para a integração.
- Revisão independente somente leitura com parecer favorável após ajustes
  na exigência de unidade, nos valores inválidos com marcador reconhecível
  e na normalização de separadores. T3 depende de autorização do autor.
- Verificação local: 92 testes dirigidos aprovados. A suíte completa ficou
  bloqueada no primeiro `TestClient`, na abertura do socket interno do
  `asyncio` no Windows. A rodada sem os cinco módulos que usam `TestClient`
  teve 401 aprovados e um teste opcional de Firefox pulado. Ruff, formatação,
  validação documental e checagem de espaços no diff aprovados.
- Condição da aprovação técnica cumprida em 19/11/2026. Na execução do
  autor no PowerShell normal do Windows, a suíte completa com barreira de
  rede limitada a loopback teve 494 aprovados em 170,44 s, incluindo os
  cinco módulos com `TestClient`. O único teste pulado foi o Firefox
  opcional, desativado nessa rodada.
- R$ 0 adicionais.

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

## Fase 3 — T1: contratos e protocolo

- Planejamento aprovado pelo autor: popularidade sintética separada, schema v2
  preservado; categorias/contexto, novidade zero sem redistribuição e variedade
  adiada; formulário mínimo, com feedback/histórico/estatística posteriores.
- Publicação da base `0ab862399a9e601c30fbf6c03392f273a89c6dbc` e visibilidade
  privada confirmadas diretamente no GitHub antes de editar arquivos.
  Branch local `codex/phase-3-contracts-protocol` criada dessa base exata.
  Sandbox bloqueou index.lock; criação repetida com permissão adicional e sucesso.
- [Protocolo v1](docs/08-phase-3-protocol.md): contratos textuais HTTP/serviço,
  precedência, elegibilidade, fallback, critérios e comparação com contexto e
  candidatos exatamente iguais. Ranking completo separado da projeção por
  restaurante e do corte de exibição em três, preservando avaliação futura @5.
- T1 documental oficialmente aprovada pelo autor, incluindo escopo, decisões,
  comparação A/B, critérios e limitações. Encerramento com commit local autorizado.
  Sem alteração de código,
  contratos JSON de agente, schema, fixtures ou dependências. Sem T2, algoritmos,
  UI, avaliação, push, merge ou chamadas pagas; R$ 0 preservado.
- Verificações T1: validate_plan passou (25 Markdown, 7 TOML, 3 JSON), Ruff
  check e format --check passaram (19 arquivos), git diff --check passou.
  Diff documental e protocolo novo inspecionados. Sem pytest nesta tarefa
  documental; os 223 testes são evidência histórica da Fase 2, não nova execução.

## Fase 3 — T2: elegibilidade comum

- Núcleo puro e serviço autenticado em eligibility.py; leitura de catálogo/perfil
  na mesma transação em SessionStore. Contexto e candidatos imutáveis, completos
  e na ordem do catálogo, sem políticas ou corte de exibição.
- Restrições estritas, herança/override explícitos, vegetarianismo obrigatório
  preservado, dinheiro/UTC/ETA e integridade antes de filtros. Schema v2,
  fixtures, dependências e contratos JSON preservados.
- Testes novos: 68 passaram sem avisos; suíte completa: 291 passaram, incluindo
  os 223 casos da Fase 2. Ruff check/format passaram (21 arquivos).
  validate_plan passou (26 Markdown, 7 TOML, 3 JSON); diff --check passou.
- Implementação e testes inspecionados pelo coordenador, sem subagentes.
  [Evidências, comandos e limites](reports/phase-3-eligibility.md).
  Entrega inicial preparada para aprovação; sem T3, nova API, ranking, formulário,
  push, merge ou chamadas pagas. Orçamento permanente R$ 0 preservado.
- Reviewer realmente executado em revisão somente leitura: favorável com P3
  de cobertura de overrides válidos de ETA/área, sem defeito funcional demonstrado.
  Autor aprovou tecnicamente condicionando encerramento à correção do P3.
- Correção somente nos testes: ETA35 -> 36, ETA35 -> 34 e central -> norte,
  com contextos/IDs exatos. Mutantes de ignorar ETA e área válida detectados em
  memória. Produção preservada, sem novo subagente. 3 testes dirigidos, 71 de
  elegibilidade e 294 na suíte completa passaram sem avisos. Ruff, formatação,
  validate_plan e diff --check passaram. Autor autorizou commit local de
  encerramento após essas verificações; T2 encerrada, T3 não iniciada.

## Fase 3 — T3: referência A sintética

- Fixture artificial separada em data/synthetic, com versão/gerador/seed,
  snapshot, checksum do catálogo, checksum próprio e contagens por todas as
  ofertas. Vinculação/verificação explícitas, sem regeneração ou zeros implícitos.
- Política A recebe elegibilidade comum e fixture vinculada; somente ordena
  contagem decrescente, total crescente e ID crescente. Candidatos e contexto
  preservados. Ranking completo separado da projeção por restaurante e corte
  até três, sem B, API ou UI.
- Entrega inicial: 28 testes novos passaram; suíte completa: 322 passaram, sem avisos.
  Ruff check/format passaram (24 arquivos), validate_plan passou (27 Markdown,
  7 TOML, 3 contratos JSON), diff --check passou. Diff/arquivos novos inspecionados.
  [Comandos, origem artificial, resultados e limites](reports/phase-3-popularity.md).
- Implementação inicial sem subagentes ou dependências novas, preparada para aprovação;
  sem T4, push, merge, chamada paga ou gasto adicional. Schema v2,
  catálogo histórico e T2 preservados.
- Inspeção final identificou possibilidade de saída CLI sobre o catálogo de
  entrada; protegida antes da entrega, com regressão e repetição da suíte.
- Reviewer realmente executado, somente leitura: favorável com P3 de cobertura
  dos fatos das razões; nenhum defeito funcional P0/P1/P2 demonstrado. Autor
  aprovou tecnicamente com encerramento condicionado à correção desse P3.
- Correção apenas em testes: dois cenários com oráculos independentes e parsing
  de fatos, sem exigir frases completas. Cinco mutantes do reviewer detectados,
  mais status vegetariano incorreto. Produção/fixture preservadas por hashes.
- Pós-correção: 2 testes dirigidos, 30 de popularidade e 324 na suíte completa
  passaram sem avisos. Ruff, formatação, validate_plan e diff --check passaram;
  diff/arquivos novos inspecionados. T3 encerrada com commit local autorizado;
  sem novo subagente na correção, T4, push, merge, instalações ou chamadas pagas.
- Preparação do commit reproduziu conversão CRLF da fixture via filtro Git;
  atributo eol=lf restrito a esse arquivo preserva reprodução byte a byte no
  checkout Windows, sem alterar código ou contagens.

## Fase 3 — T4: personalização B

- Núcleo novo em personalization.py recebe elegibilidade comum, popularidade
  vinculada e vocabulário do snapshot completo. Cosseno binário, contexto com
  total/ETA e pesos 0.70/0.20/0.10; novidade zero sem redistribuição.
- Fallback explícito para A, vazio prioritário, artefatos incompatíveis negados.
  Contexto/candidatos preservados, sem mudança de filtros ou corte interno.
  Seletores existentes de restaurantes/exibição reutilizados sem alteração.
- Casos controlados alteram preferência e ordem de B, mantendo candidatos e A.
  20 testes novos e suíte completa de 344 passaram sem avisos. Ruff check/format
  passaram (26 arquivos). Doze mutantes dirigidos detectados em memória.
  validate_plan passou (28 Markdown, 7 TOML, 3 JSON); diff --check passou.
  Diff e arquivos novos inspecionados, sem mudanças na elegibilidade/A ou dados.
- [Decisões, comandos, demonstração e limites](reports/phase-3-personalization.md).
  Implementação inicial sem subagentes, dependências novas ou gasto, para
  aprovação; sem T5, HTTP, formulário, aprendizado, push ou chamada paga.
- Reviewer e evaluator realmente executados sequencialmente, somente leitura:
  favoráveis com dois P3 de cobertura, sem defeito funcional P0/P1/P2 demonstrado.
  Autor aprovou tecnicamente, condicionando encerramento à correção dos dois P3.
- Correção somente em testes: scores próximos sem arredondamento e contexto
  determinando ordem com afinidade igual. IDs exatos, scores independentes e
  candidatos preservados; os dois mutantes foram detectados em memória.
  Produção preservada por hash. Ressalvas metodológicas registradas sem benchmark.
- Pós-correção: 2 testes dirigidos, 22 de B e 346 na suíte completa passaram sem
  avisos. Ruff check/format, validate_plan e diff --check passaram. Diff final
  inspecionado. T4 encerrada com commit local autorizado, sem novo subagente,
  push, merge, T5, instalações ou chamadas pagas. Orçamento permanente R$ 0.

## Fase 3 — T5: API protegida de recomendações

- POST /api/recommendations com modelos estritos, política A/B/compare, contexto
  por sessão e elegibilidade única compartilhada. Rankings completos preservados,
  projeção em até três restaurantes distintos e fallback explícito de B para A.
- Origin, autenticação, HMAC/CSRF, limites locais/streaming, no-store e erros
  sanitizados estendidos sem mudar bootstrap/409 da sessão. Revalidação de
  identidade e perfil/catálogo antes do retorno; sem nova persistência/migração.
- Fixtures explícitas locais por snapshot via TASTELOOP_POPULARITY_DIR; padrão
  do repositório atende só ao snapshot compatível com fixture42, sem geração
  automática. Arquivo ausente/incompatível é erro controlado.
- Revisão independente identificou dois P3. A API rejeita chaves JSON repetidas
  com 422 sanitizado, inclusive em objetos aninhados. Os testes HTTP verificam
  ordem de B e fatos das razões, detectando os dois mutantes separadamente.
- [Resultados, decisões, configuração e limites](reports/phase-3-recommendation-http.md).
  No encerramento passaram 84 testes dirigidos e 394 na suíte completa.
  Ruff check/format, validate_plan e diff --check passaram. Encerramento em
  commit local, com R$ 0 e sem push, merge ou início da T6.

## Fase 3 — T6: formulário mínimo

- Interface local em `/`, com sessão recuperável, filtros por consulta,
  comparação pareada pela API, contexto efetivo e projeções com razões.
- Renderização com escape no HTML e conteúdo textual no navegador. Sem novas
  dependências ou serviço externo. [Verificações e limites](reports/phase-3-minimal-form.md).
- Firefox 160 reproduziu `Origin: null` na criação da sessão. O HTML usa
  `Referrer-Policy: same-origin`. A API conserva `no-referrer` e exige origem exata.
- A revisão independente encontrou uma corrida de cookie entre abas e perda
  de foco na consulta. A correção usa recuperação explícita, coordenação entre
  abas e restauração de foco. O teste Firefox é opcional na suíte habitual.
- Aprovação definitiva do autor em 18/11/2026 após parecer independente
  favorável. Na correção passaram 9 testes dirigidos com Firefox e 402 na suíte
  habitual, com 1 teste opt-in pulado. Encerramento com commit local autorizado.
  A T7 segue por iniciar. Orçamento adicional de R$ 0.

## Fase 3 — T7: auditoria final integrada

- Baseline auditado publicado `164a6c267f020bb267e5d1476d68d556a64f6d55`,
  branch `codex/phase-3-contracts-protocol`, árvore limpa.
- Reviewer e evaluator executados independentemente, somente leitura.
  Pareceres APROVAR, sem novos achados P0–P3 ou correções bloqueantes.
- Auditoria reexecutou 402 testes da suíte habitual, 1 opt-in pulado,
  92 dirigidos e 1 teste Firefox real aprovado. Subagentes aprovaram suas
  rodadas de 58 e 123 testes. Totais sobrepostos, não somáveis.
- Cenários adicionais de navegador falharam na inicialização em duas tentativas.
  O relatório distingue esse timeout, a cobertura HTTP aprovada e as evidências
  históricas da T6. [Rastreabilidade, pareceres e limites](reports/phase-3-integration-audit.md).
- Autor aprovou oficialmente T7 e conclusão técnica da Fase 3. Encerramento
  documental com commit local autorizado, sem iniciar a Fase 4. R$ 0.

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

## Fase 2 — T3

- Regras puras em pricing.py: validação estrita de centavos no intervalo inteiro
  SQLite, soma exata com rejeição de overflow, orçamento inclusivo e validade
  de cotação no intervalo updated_at <= at < valid_until, somente UTC explícito.
- Sem mudança de schema, snapshots, fixtures ou regras de persistência. Sem
  relógio implícito, ranking, rotas, sessões, perfis ou agente conversacional.
- Testes incluem limites 4000/4001, microssegundos, tipos inválidos, overflow,
  intervalos temporais e execução das regras após reabertura dos snapshots.
- Reviewer realmente executado por pedido do autor: sem defeito funcional
  demonstrado; dois P3 nos testes corrigidos. Oráculo signed64 independente e
  offsets não UTC nos dois campos da cotação; mutações em memória detectadas.
  pricing.py preservado. Correção sem outro subagente.
- Autor aprovou T3 condicionada às correções, com commit local de encerramento
  autorizado. Sem push, merge, chamadas pagas ou T4. Evidências em
  [reports/phase-2-money-quotes.md](reports/phase-2-money-quotes.md).

## Fase 2 — T4

- Schema v2: sessões com hash de token e perfis copiados da persona, vinculados
  ao snapshot por FKs compostas. Migração v1 -> v2 explícita/transacional,
  com rollback de DDL e preservação dos snapshots; abertura normal não migra.
- Serviço autoriza toda operação por token aleatório de 32 bytes, sem ID-alvo;
  expiração absoluta de 24 h no relógio UTC real/injetável e exclusão em cascata.
- Preferências persistidas/versionadas por sessão; pesos derivados vazios,
  sem inferência ou feedback. Sem HTTP, cookies, Origin/CSRF ou endpoints T5.
- Falha observada/corrigida antes da entrega: revalidação por JSON podia converter
  bool inserido via model_copy em inteiro. Substituída por validação dos valores
  Python sem conversão; teste de atualização inválida preserva os dois perfis.
- Reviewer executado por pedido do autor: sem defeito funcional demonstrado;
  P3 de reexecução da migração com tabelas privadas vazias corrigido no teste.
  Duas sessões, perfil atualizado, versões/expirações e dois snapshots preservados.
  Mutação destrutiva em memória detectada; implementação preservada na correção.
- Sem skill adicional com vantagem concreta ou dependências novas. Correção sem
  outro subagente. Autor autorizou commit local após verificações; sem push,
  merge, chamadas pagas ou T5. T4 aprovada com essa condição;
  testes e limites em [reports/phase-2-sessions-profiles.md](reports/phase-2-sessions-profiles.md).

## Fase 2 — T5

- GET/POST/DELETE de sessão integrados ao FastAPI com lifespan e fechamento
  do engine. Snapshot/origem/segredo configurados no servidor; startup não cria
  ou migra armazenamento, e identidade vem somente do cookie/token existente.
- Política Origin/CSRF aprovada preservada: 403 para Origin ausente/incorreto
  em mutações, 401 para cookie fornecido inválido, 409 para sessão já válida com
  CSRF correto; sem renovação implícita. POST bootstrap exige JSON.
- Decisão adicional apresentada e aprovada pelo autor: HMAC com segredo
  persistente do servidor para CSRF. Schema v2 preservado, sem token CSRF novo
  em banco. HTTPS Secure/HttpOnly/Strict; HTTP inseguro somente local explícito.
- Headers contra cache/exposição, validação estrita, limites locais de body/taxa
  e erros sanitizados. Testes HTTP de dois visitantes, expiração, revogação,
  Origem/CSRF, cookies e persistência após reabertura.
- Reviewer executado por pedido do autor: sem defeito funcional demonstrado;
  P3 de limite de body corrigido com JSON válido de 4096/4097 bytes e tamanhos
  verificados em bytes. Mutação para 4095 detectada; implementação preservada.
- Sem dependências novas; implementação/correção sem delegação, revisão
  independente delegada. Autor aprovou T5 condicionada ao P3 e autorizou commit
  local após verificações. Sem push, chamadas pagas, ranking, agente, UI ou T6.
  Evidências em
  [reports/phase-2-session-http.md](reports/phase-2-session-http.md).

## Fase 2 — T6

- Auditoria do coordenador e revisão independente do reviewer executadas.
  Novo teste integrado cobre migração, reabertura HTTP com mudança do snapshot
  padrão, perfis privados versionados, relógios, 4000/4001 e CSRF entre visitantes.
- Reviewer verificou também schema/importador históricos da T2, migração atual
  e preservação dos dois snapshots e dados privados após reexecução.
- Falha material P2 reproduzida por ambos: import_catalog revalida via JSON e
  converte bool inserido por model_copy em int(1), inclusive dinheiro/ETA;
  orçamento adulterado da persona propaga ao perfil. Não houve exploração HTTP
  demonstrada. Autor autorizou correção mínima e regressões, sem encerrar a fase.
- Correção: revalidação recursiva do dump Python antes de identidade/checksum/SQL,
  preservando tipos e contratos estritos. Doze regressões cobrem True/False nos
  cinco campos monetários/ETA, ausência de gravações parciais após reabertura e
  impossibilidade de criar perfil do snapshot inválido. Os 12 casos detectaram
  o código anterior e passaram após a correção. Sem alteração de schema/migração.
- Após a correção: 32 testes de persistência, teste integrado T6 e suíte completa
  de 223 casos passaram; Ruff, formatação, validação do plano e diff passaram.
  Reviewer executado novamente: 20 sondagens de bool/model_copy/model_construct
  rejeitadas e importação válida/idempotência preservadas; sem novos achados.
  Recomendação técnica favorável; autor aprovou oficialmente T6 e o encerramento
  técnico da Fase 2, autorizando commit local da correção, integração e documentação.
- Resultados, critérios e limitações em
  [reports/phase-2-integration-audit.md](reports/phase-2-integration-audit.md).
  Encerramento formal registrado; evidências, decisões, limites e parecer do
  reviewer preservados. Sem push, merge, instalações, chamadas pagas ou Fase 3.
