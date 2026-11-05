# Fase 2 — T5: API HTTP, cookies e Origin/CSRF

5/11/2026. Base: T4 aprovada/publicada no commit
`572786020861674c79da7a88079e1a777dfd9ab1`. T5 aprovada pelo autor condicionada
à correção P3; commit local de encerramento autorizado após verificações.
Sem push, dependências novas, instalações ou chamadas pagas. Implementação
inicial sem subagentes; revisão independente delegada posteriormente por pedido do autor.

## Contratos e decisões

- A semântica de Origin/CSRF registrada na T1 foi mantida. O autor escolheu,
  após apresentação das alternativas, HMAC com segredo persistente de servidor
  para CSRF em vez de adicionar armazenamento/migração. Nenhuma alteração de
  schema, snapshot ou código de autorização/persistência da T4 foi necessária.
- HttpSettings valida origem canônica, snapshot e segredo de 32 bytes. Variáveis
  obrigatórias: TASTELOOP_ORIGIN, TASTELOOP_CATALOG_SNAPSHOT e TASTELOOP_CSRF_SECRET
  (64 dígitos hex). Sem geração/fallback automático de segredo ou origem.
- Lifespan abre banco existente, valida schema v2/snapshot e fecha o engine ao
  sair. Não há conexão no import. Serviço síncrono roda em threadpool; não existe
  Session ORM compartilhada entre requests. O relógio UTC das sessões continua
  separado do catálogo sintético, injetado apenas como configuração de servidor.
- POST /api/session aceita apenas persona_id (str com formato/limite e extras
  proibidos), usando snapshot do servidor. Bootstrap sem cookie: 201, perfil,
  expiração e CSRF no JSON; bearer somente no cookie protegido.
- GET /api/session autentica cookie e devolve somente perfil próprio, expires_at
  e csrf_token. Sem ID interno, token bearer ou hash no JSON e sem Set-Cookie.
- DELETE /api/session revoga sessão/perfil por cascata e apaga cookie, retornando
  204 sem corpo. Não há endpoint de seleção/alteração de perfil por ID, ranking,
  recomendação ou agente. Authorization/X-Session-ID não selecionam identidade.
- Origin de mutações precisa ocorrer exatamente uma vez e ser idêntico à origem
  configurada. Ausente/null/divergente/duplicado retorna 403 antes de cookie/body.
  GET aceita ausência; Origin informado incorreto também retorna 403. Sem fallback
  para Referer/forwarded headers. Host e esquema devem coincidir com configuração.
- Cookie fornecido inválido, adulterado, revogado ou expirado retorna 401 em todas
  as operações. Cookie ausente permite somente bootstrap. Cookies de sessão
  duplicados são rejeitados; body/query/headers de identidade não escolhem sessão.
- Com sessão válida, mutações exigem X-CSRF-Token exatamente uma vez. HMAC-SHA256
  usa segredo do servidor e mensagem domain-separated "TasteLoop CSRF v1:" + ID
  interno. Token de 64 hex é comparado com hmac.compare_digest; header ausente,
  incorreto ou de outra sessão retorna 403. POST válido com sessão/CSRF já existentes
  retorna 409 e não troca cookie/perfil/expiração. Sessão não é renovada no GET.
- O mesmo segredo e banco preservam CSRF após reabertura. Rotação explícita do
  segredo invalida CSRF antigo, mas GET recupera novo sem renovar a credencial.
- HTTPS: __Host-tasteloop_session, Secure, HttpOnly, SameSite=Strict, Path=/,
  sem Domain, Max-Age inicial 86400 e Expires absoluto da sessão. Sem Secure
  somente se TASTELOOP_ALLOW_INSECURE_LOCALHOST=true e origem HTTP loopback/local;
  nome separado tasteloop_session_dev. Configuração inválida é rejeitada.
- /api/ recebe no-store/no-cache/Vary, nosniff, no-referrer, DENY e CSP restritiva,
  inclusive em erros. Sem CORS. JSON de erro não ecoa dados ou exceções; falhas
  internas são respondidas como 500 genérico sem rethrow de parâmetros privados.
- Body de criação limitado durante leitura a 4096 bytes (413). Tipo de conteúdo
  precisa ser application/json (415), entrada/persona inválida retorna 422.
  Validação pública de persona é separada de falhas internas de armazenamento.
- Limites fixos em memória: 60 requests/min por sessão válida, 10 tentativas de
  bootstrap/min por IP observado, 4096 chaves ativas, com limpeza após 60 s e
  lock entre threads. Sem confiar diretamente em X-Forwarded-For. Excesso 429 e
  Retry-After 60. Parâmetros podem ser injetados em HttpSettings para testes.

## Evidências e verificações

TestClient/HTTPX faz requests HTTP através do app ASGI, com SQLite real em arquivo
temporário e cookie jars separados. Não foi aberto listener público/TCP externo.
Os testes bloqueiam conexões externas e removem OPENAI_API_KEY; loopback é
permitido somente para o mecanismo interno asyncio do Windows.

- Fluxo 201/200/204, revogação e cascata; cookie host-only com flags e prazo;
  ausência de bearer/hash em JSON e cabeçalhos privados em sucesso/erros.
- A/B com personas próprias: CSRF de B não encerra A, headers/query/ID não
  selecionam B, método de alteração inexistente retorna 405 e excluir A mantém B.
- Tokens ausentes/malformados/adulterados/duplicados/revogados/expirados; limite
  exato e microssegundo anterior; ausência de troca/renovação em GET/409.
- Origin ausente/null/divergente/com path/porta padrão e duplicado; origem
  autorizada; CSRF ausente/incorreto/duplicado e pertencente a outra sessão.
- Formatos/campos inválidos, erros sanitizados, payload excedente, Host/transporte
  divergentes, exceções internas sem valor privado em corpo/log capturado.
- Reabertura do app/engine preservando cookie, perfil, expiração e CSRF; rotação
  explícita da chave e recuperação por GET sem renovação da sessão.
- Modo local explícito, limites HTTP e armazenamento bounded/expiração dos
  contadores; configuração ausente/inválida sem fallback e arquivo ausente sem criação.

Rodadas executadas com dependências já instaladas, sem resolução de rede:

- `.venv/Scripts/python.exe -m pytest tests/test_http_security.py --basetemp artifacts/private/pytest-t5-config`:
  19 testes passaram no sandbox (7,36 s).
- `.venv/Scripts/python.exe -m pytest tests/test_session_http.py tests/test_foundation.py --basetemp artifacts/private/pytest-t5-http`:
  31 testes passaram (20,32 s), antes dos casos finais. Fora do sandbox com
  autorização devido à restrição ASGI Windows já observada na T1.
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-t5-full`:
  207 testes passaram (83,62 s), antes do ajuste final de classificação de erros.
- `.venv/Scripts/python.exe -m pytest tests/test_session_http.py -k 'internal_errors or invalid_bootstrap_body' --basetemp artifacts/private/pytest-t5-errors`:
  6 testes passaram (7,11 s) após separar falhas internas de persona inválida.

- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-t5-final`:
  208 testes passaram (82,18 s), fora do sandbox com a mesma autorização ASGI.
  Inclui 33 casos HTTP de sessão, 19 casos de configuração/limites e todos os
  testes históricos das tarefas anteriores.
- Ruff check passou; format --check passou (18 arquivos).
- Opção --no-access-log confirmada também no --help do Uvicorn instalado;
  nenhuma configuração global de logging foi alterada.
- `.venv/Scripts/python.exe scripts/validate_plan.py`: passou
  (23 Markdown, 7 TOML, 3 contratos JSON).
- `git diff --check`: passou. Diff de implementação e documentação e arquivos
  novos examinados; checks de whitespace sem erros, apenas avisos LF/CRLF.

## Referências e limites

Fontes primárias consultadas: [lifespan FastAPI](https://fastapi.tiangolo.com/advanced/events/),
[cookies FastAPI](https://fastapi.tiangolo.com/advanced/response-cookies/),
[CSRF OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html).
Starlette e Uvicorn são usados nas versões já travadas no ambiente; sem alterações do lock.

Execução verificada somente em Windows/Python 3.12.16. HTTPS no TestClient é
simulado: não houve verificação em navegador, handshake TLS real ou proxy.
Cookies/headers emitidos e comportamento da cookie jar são evidências de teste,
não garantia universal de comportamento dos navegadores. Reverse proxy futuro
deverá preservar Host e apresentar esquema HTTPS confiável ao ASGI; nenhuma
configuração/provisão de proxy foi feita aqui.

O app não registra tokens, hashes, corpos ou exceções privadas. O comando de
execução documentado desativa access log, pois um cliente pode deliberadamente
colocar valores sensíveis em queries rejeitadas e logs externos poderiam capturá-los.
Logs de servidor/proxy/observabilidade fora do app precisam da mesma política;
não se promete controle sobre infraestrutura externa nem sobre logger do cliente.
Tratamento genérico de 500 prioriza não expor dados; diagnóstico operacional
sanitizado mais detalhado permanece futuro.

Rate limiting é local a um processo e reinicia com o app; não é proteção
distribuída contra DoS ou benchmark de capacidade. Limite de IP pode agrupar
visitantes atrás de NAT/proxy. A autenticação exige posse do cookie: quem roubar
um bearer válido poderá representar essa sessão. Limpeza física de expirados,
UI, atualização HTTP de preferências e endpoints de outras fases não foram
implementados. A revisão independente posterior está registrada abaixo.
Schema v2 e as tarefas anteriores permanecem preservados.
T6 não iniciada.

## Restrição permanente recebida após a implementação da T5

Em 5/11/2026 o autor fixou R$ 0 de gastos adicionais para desenvolvimento,
testes, demo e operação, sem dependência de APIs pagas, créditos promocionais,
trials ou contratação. Registrado em AGENTS, especificação, arquitetura,
roadmap, orçamento, evidências, README e PLANS. O runtime-plan (ainda não
carregado pelo app) mantém live desligado e tetos zerados; validate_plan verifica
essa política. O futuro modo conversacional offline é obrigatório, sem simular
qualidade de LLM ou declará-lo já implementado. Qualquer exceção exige autorização
explícita. Sem mudança da arquitetura HTTP/schema ou de comportamento da T5,
sem contratação/faturamento e sem chamadas pagas.
Após esse registro, validate_plan.py (23 Markdown, 7 TOML, 3 contratos JSON),
Ruff check/format --check (18 arquivos) e git diff --check passaram. A suíte
HTTP não foi repetida porque a mudança foi documental/de planejamento; os 208
testes da T5 já executados permanecem a evidência da implementação inalterada.

## Revisão independente e correção P3

O subagente personalizado reviewer foi realmente executado como
`/root/reviewer_t5`, em modo somente leitura contra o commit final da T4.
Não demonstrou defeito funcional/de segurança bloqueante ou importante. Apontou
P3 de cobertura: o teste rejeitava apenas 4097 bytes e não detectava um limite
errado de 4095 bytes. O autor aprovou a implementação condicionada à correção
desse caso e autorizou o commit local da T5 após as verificações.

Somente testes e documentação foram ajustados nessa correção. A implementação
continua usando len(data) + len(chunk) > 4096, sem alteração de comportamento.
O novo teste parametrizado constrói bytes determinísticos a partir de JSON
válido de persona-01 e espaços ASCII até 4096/4097 bytes. Afirma len(body) em
bytes e valida o JSON decodificado antes do envio. Cada caso começa sem cookie:
4096 exige 201, cookie e consulta funcional; 4097 exige 413, nenhum Set-Cookie
e nenhuma sessão persistida. Ambos verificam os headers privados.

Sondagem python -B com SQLite apenas em memória e TestClient confirmou a
sensibilidade: uma cópia de create_app compilada em memória mudou somente
> 4096 para > 4095. A função real do novo teste, carregada via runpy, falhou na
asserção 201 do corpo válido de 4096 bytes; a sondagem confirmou resposta 413.
Nenhum código mutante foi gravado em disco nem foi criado arquivo SQLite.
A execução necessitou da mesma permissão ASGI Windows fora do sandbox.

Verificações de encerramento:

- `.venv/Scripts/python.exe -m pytest tests/test_session_http.py --basetemp artifacts/private/pytest-t5-p3`:
  35 testes passaram (11,96 s), fora do sandbox com autorização ASGI.
- Ruff check e format --check passaram (18 arquivos).
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-t5-close`:
  210 testes passaram (71,12 s), fora do sandbox com autorização ASGI; conexões
  externas mantidas bloqueadas pelos testes HTTP.
- validate_plan.py passou (23 Markdown, 7 TOML, 3 contratos JSON), incluindo
  orçamento R$ 0 e live desligado. Diff final e arquivos novos examinados;
  verificação de whitespace passou antes do commit local autorizado.

As evidências cobrem a regressão de fronteira demonstrada; não constituem teste
exaustivo de todas as divisões possíveis do body em chunks. Limites de TLS,
browser, proxy e concorrência acima permanecem. Sem T6, push, merge, ferramentas
adicionais, contratação ou chamadas pagas; orçamento adicional R$ 0 mantido.
