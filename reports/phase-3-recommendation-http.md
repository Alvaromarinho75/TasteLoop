# Fase 3 — T5: API protegida de recomendações

Implementação em 6/11/2026. Encerramento local em 11/11/2026. Base T4 aprovada
e publicada:
`509d2da15c8daf223c2acc8711b264d4cd69a2a7`, branch
`codex/phase-3-contracts-protocol`, árvore inicialmente limpa. Implementação
aprovada tecnicamente pelo autor, condicionada à resolução dos dois P3 da
revisão independente. O encerramento local preserva o orçamento de R$ 0.

## Contrato e integração

POST /api/recommendations exige sessão própria, Origin e X-CSRF-Token. Entrada
JSON fechada: policy obrigatório A/B/compare e overrides opcionais/null de área,
orçamento total, ETA máxima e exigência vegetariana. Tipos inteiros estritos,
centavos signed64, valores herdados e precedência da dieta seguem o protocolo.
Campos de identidade, snapshot, tempo, oferta, pesos e prefer_variety não são
aceitos. JSON malformado, chaves repetidas, campos inválidos e área fora do
snapshot retornam 422. A regra de chaves únicas se aplica a todo objeto do corpo,
incluindo objetos aninhados e nomes equivalentes após decodificação de escapes.

`recommendations.py` define modelos de entrada/saída fechados e a orquestração
offline. Request é validado após guardas e leitura limitada; response_model e
modelos estritos revalidam também a saída. OpenAPI descreve o JSON real da rota,
sem confundi-lo com os contratos JSON futuros das ferramentas do agente.
Referências oficiais consultadas: [FastAPI response_model](https://fastapi.tiangolo.com/tutorial/response-model/)
e [modo estrito Pydantic](https://docs.pydantic.dev/latest/concepts/strict_mode/).

Identidade vem somente do cookie/token. Catálogo e perfil são recuperados por
SessionStore.read_catalog_profile na mesma transação, usando o snapshot da
sessão, nunca o padrão atual do startup ou um ID recebido. Elegibilidade é
executada uma única vez por consulta. compare entrega o mesmo objeto de contexto,
candidatos e popularidade às duas políticas; B reutiliza A internamente sem nova
execução de elegibilidade. Perfil, expiração, catálogo e schema não são atualizados.

O resultado interno preserva rankings completos. Antes de projetar, a camada
de saída exige mesmos IDs, cardinalidade, contexto e objetos candidatos originais.
A seleção por restaurante/corte até três é separada e não altera esses rankings.
Resultado HTTP inclui protocolo, snapshot/catalog_version, versão de perfil,
referência UTC, contexto efetivo, quantidades elegíveis e versão da fixture.

Cada política informa requested_policy, applied_policy, policy_version, status,
fallback_reason e itens exibidos com posições1..3. Os nomes são meal_name e
restaurant_name; categories são as do restaurante. Também devolve IDs, dieta,
preço, frete, total, ETA, valid_until e razões do servidor. Dinheiro não é float.
Validação de saída confere soma, orçamento/ETA, validade, dieta, posições,
unicidade de restaurante/oferta e estado ready/empty/fallback. Não retorna token,
hash de credencial, ID interno de sessão, paths locais ou dados de outra sessão.

Fallback B->A mantém versão aplicada e itens/razões de A, explicitamente rotulado.
Ausência de elegíveis retorna 200/empty. As razões mantêm identificação de
popularidade artificial; score B permanece heurístico e novidade zero.
Não há recommendation_id inventado, exposição persistida, histórico ou feedback.

## Proteções e revalidação final

main.py estende as guardas existentes às duas rotas, preservando bootstrap sem
cookie exclusivamente em POST /api/session e 409 exclusivamente nessa criação.
Recomendações exigem sessão válida; não criam/renovam cookie. Origin precede
autenticação/body; Origin e CSRF duplicados são rejeitados. Token duplicado,
inválido, expirado ou revogado não escolhe visitante alternativo.

Limite compartilhado existente de 60 requests/minuto por sessão inclui consulta
de sessão e recomendações. Bootstrap mantém seu limite por IP. Body é limitado
em streaming a4096 bytes, mesmo sem Content-Length; 4097 gera413. Content-Type
fora de JSON gera415, query é rejeitada, transporte/Host divergente gera400.
Erros privados permanecem sanitizados, sem cache, Vary Cookie/Origin e demais
headers da Fase2. Falha de fixture/integridade/saída gera500, sem detalhes SQL,
corpos privados ou credenciais nos erros/logs da aplicação.

Após ranking e construção da resposta, reautoriza a sessão e recupera novamente
catálogo/perfil. Expiração/revogação durante o cálculo resulta401. Mudança de
perfil/catalog_version/conteúdo interrompe com500 sanitizado, sem misturar
versões ou refazer silenciosamente a consulta com outro contexto. Comparação
de catálogo inclui a validação de identidade/checksum já existente.

Isso não mantém transação aberta durante envio HTTP nem prova comportamento sob
carga/concorrência arbitrária; autorização tem um instante de verificação final.
Limites em memória continuam locais ao processo e reiniciam com ele. Logs de
infraestrutura externa continuam exigindo a configuração sem dados sensíveis
já documentada; usar uvicorn --no-access-log conforme README.

## Fixtures locais e configuração

Sem configuração adicional, a execução a partir deste repositório usa
data/synthetic/popularity-seed-42.json, validada contra o catálogo da sessão.
Esse padrão só atende ao snapshot compatível. Não se usa fixture do snapshot
padrão do startup para substituir a da sessão antiga.

Para outros snapshots ou instalação sem assets do repositório, configurar
TASTELOOP_POPULARITY_DIR com diretório absoluto local. Cada arquivo deve ter nome
`<snapshot_id>.json`, gerado/importado explicitamente pelo mantenedor. A opção
popularity_directory de create_app permite injeção equivalente em testes.
Diretório relativo bloqueia startup. Caminhos não vêm do cliente HTTP.

Pode-se gerar explicitamente a fixture com a CLI da T3, usando catálogo já
exportado e --output apontando ao nome acima. Não há geração/download em startup
ou recomendação. Arquivo ausente, adulterado ou de outro snapshot gera500, mesmo
quando não há candidatos. Nenhuma API paga ou serviço externo é necessário.

## Testes e evidências da implementação inicial

- `.venv/Scripts/python.exe -m pytest tests/test_recommendation_http.py tests/test_session_http.py tests/test_phase2_integration.py --basetemp artifacts/private/pytest-phase3-t5-http-final -q --tb=short`:
  79 passaram, sem avisos, em25,33s, antes do ajuste de lifespan dos visitantes.
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-phase3-t5-full -q`:
  389 passaram, sem avisos, em94,11s, antes do mesmo ajuste somente nos testes.
- `.venv/Scripts/python.exe -m pytest tests/test_recommendation_http.py --basetemp artifacts/private/pytest-phase3-t5-http-verified -q --tb=short`:
  43 passaram, sem avisos, em21,70s, com ciclo de vida corrigido.
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-phase3-t5-full-verified -q`:
  389 passaram, sem avisos, em86,43s, incluindo os 346 anteriores e os 43 novos.
- Ruff check e format --check passaram (28 arquivos); validate_plan passou
  (29 Markdown, 7 TOML, 3 contratos JSON); git diff --check passou. Diff final e
  arquivos novos inspecionados, sem credenciais ou arquivos indevidos identificados.

Todos os testes HTTP usam SQLite temporário, TestClient/ASGI e bloqueiam rede
externa; loopback é permitido para asyncio Windows. Rodadas ASGI executadas fora
do sandbox com permissão adicional. Nenhuma instalação ou chamada a provedor.

Casos incluem dois visitantes, CSRF cruzado, duplicate headers/cookies, ausência
de sessão, revogação/expiração, duas versões de snapshot com mesmos IDs internos,
restart mudando o padrão, HMAC estável, versão de perfil, resposta determinística,
200/empty, fallback B->A, limites e tipos inválidos. Oráculo Economia exige
offer-059/005/017 e totais2750/2900/2850; orçamento3999 remove a fronteira4000
do conjunto elegível sem exigir que a oferta de fronteira apareça no top3.

Instrumentação confirma elegibilidade uma vez, os mesmos objetos A/B e rankings
com mais de cinco preservados antes da projeção em três. Dump das tabelas antes
e depois de consultar permanece igual. Testes induzem expiração, revogação e
mudança de perfil durante ranking, injeção de ID no ranking e saída com bool em
contador inteiro: todos são rejeitados sem resposta privada parcial.

Primeira rodada:42 passaram/1 falhou por expectativa incorreta no teste que
exigia oferta elegível na projeção top3. Corrigida a preparação para examinar o
conjunto completo, sem mudar ranking. Inspeção posterior identificou dois testes
com `with TestClient(app)` para segundo visitante, que reiniciava lifespan.
Corrigidos para closing sem startup adicional; agora verificam identidade do
store/limiter e que A continua limitado enquanto B é atendido. Sem falha funcional
demonstrada da Fase2. Ruff apontou linhas longas/imports na primeira escrita,
resolvidos pela formatação/limpeza antes das rodadas finais.

## Revisão independente e encerramento

O `reviewer` inspecionou o diff contra a T4, confirmou 43 testes HTTP e apontou
dois P3. O autor aprovou tecnicamente a T5 com as seguintes correções:

- Chaves duplicadas retornam 422 com `Invalid recommendation request`. O
  decodificador lê os pares de cada objeto antes da construção do dicionário
  e da validação Pydantic. As guardas HTTP e o limite de 4096 bytes continuam
  precedendo essa etapa. A mudança vale para POST /api/recommendations e consta
  do protocolo e do contrato OpenAPI. Os testes usam JSON bruto com chaves
  repetidas na raiz, escapes equivalentes, objetos aninhados e objetos dentro
  de arrays. Um corpo válido confirma a aplicação dos overrides.
- A persona padrão ordena B como `offer-017`, `offer-005`, `offer-059`, com
  contagens artificiais `88`, `586`, `978`. O oráculo fixa os fatos do catálogo
  e da fixture e verifica total, orçamento de 3000 centavos, ETA e limite de
  45 minutos, área `demo-central` e referência UTC de 4/11/2026 às 18h.
  Asserções extraem valores e unidades das razões. Cada mutação em memória
  falhou separadamente na asserção esperada. Usar as chaves de A na projeção
  de B colocou `offer-059` em primeiro. Substituir as contagens de B por 9999
  falhou na comparação com 88 para `offer-017`.

No encerramento, os testes de recomendações, sessão e integração da Fase 2
somaram 84 casos aprovados em 14,02 s. A suíte completa teve 394 aprovados em
43,56 s. Ruff check e formatação passaram com 28 arquivos. A validação
documental e `git diff --check` passaram. A inspeção do diff incluiu os três
arquivos novos e as guardas HTTP.

## Limitações e escopo

Sem browser, TLS/proxy reais, carga, múltiplos workers ou auditoria exaustiva de
concorrência. Testes ASGI não certificam esses ambientes. API não registra
exposições ou qualidade estatística. Assets em wheel dependem do diretório
configurado; nenhum provisionamento externo foi feito.

Políticas, elegibilidade, fixtures, checksums, schema v2 e dependências
anteriores preservados. Encerramento apenas local. Formulário, histórico,
feedback, aprendizado e benchmark permanecem fora da T5. Orçamento permanente
de R$ 0 preservado.
