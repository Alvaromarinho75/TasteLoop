# TasteLoop

**Recomendações de refeições com contexto, evidências e feedback.**

**Orçamento adicional: R$ 0** para desenvolver, testar, demonstrar e operar.
O fluxo obrigatório não depende de APIs pagas, créditos promocionais, trials ou
contratação de serviços. OpenAI pago fica desabilitado por padrão; qualquer
exceção exige autorização explícita. A futura interface conversacional terá
modo offline gratuito, identificado com suas limitações frente a geração real
por LLM; esse modo ainda não foi implementado. A T5 atual não faz chamadas LLM.

Projeto de portfólio com Fase 2 concluída e aprovada: catálogo sintético persistido
em SQLite, regras monetárias/cotações, sessões, perfis e API HTTP com isolamento,
cookies, Origin e CSRF. Auditoria integrada, correção P2 e parecer independente
registrados no [relatório T6](reports/phase-2-integration-audit.md).
Planejamento da Fase 3 aprovado; T1 documental aprovada e encerrada conforme o
[protocolo v1](docs/08-phase-3-protocol.md). T2 de elegibilidade comum aprovada e
encerrada após correção P3, conforme [evidências](reports/phase-3-eligibility.md).
T3 de referência A por popularidade artificial aprovada e encerrada após P3:
[origem, reprodução e evidências](reports/phase-3-popularity.md).
T4 de personalização B aprovada e encerrada após correção dos dois P3:
[score heurístico, comparação controlada e evidências](reports/phase-3-personalization.md).
T5 de API protegida de recomendações encerrada após revisão e correção dos P3.
[contrato, configuração e evidências](reports/phase-3-recommendation-http.md).
Formulário local A/B aprovado e concluído na T6. Os experimentos continuam planejados.
T7 e conclusão técnica da Fase 3 oficialmente aprovadas.
[Auditoria integrada, rastreabilidade e limites](reports/phase-3-integration-audit.md).
A Fase 4 permanece não iniciada.
Não há métricas de produto obtidas nesta etapa.

> “Quero jantar por até R$ 40, incluindo a entrega. Prefiro algo vegetariano, em até 35 minutos, e quero variar.”

TasteLoop combinará um agente conversacional com um recomendador testável e regras de back-end. As sugestões terão preço total e razões verificáveis. O feedback permitirá ajustar a personalização e comparar versões.

## O que este projeto pretende demonstrar

- Transformar uma necessidade em contratos e critérios de aceite.
- Integrar catálogo, preferências, histórico e eventos com acesso delimitado.
- Diferenciar interpretação por LLM, ranking e validação determinística.
- Comparar soluções com os mesmos dados e registrar custo, erros e limitações.
- Trabalhar com Codex e agentes especializados, mantendo revisão humana e autoria das decisões.

## Planta de engenharia

| Documento | Decisão principal |
| --- | --- |
| [Auditoria](docs/01-audit-decision.md) | TasteLoop priorizado após comparação com OrderOps |
| [Arquitetura](docs/02-architecture.md) | Um agente, ferramentas limitadas e recomendação de ofertas com preço total |
| [Execução e avaliações](docs/03-roadmap-evaluation.md) | Etapas com critérios de saída e três condições de comparação |
| [Desenvolvimento com Codex](docs/04-codex-workflow.md) | Modelos, esforço, papéis, ferramentas e configuração local |
| [Tokens e orçamento](docs/05-token-budget.md) | Contagem por execução e limites de chamadas |
| [Apresentação](docs/06-portfolio-evidence.md) | Evidências, roteiro de demo e participação do autor |
| [Referências](docs/07-references.md) | Projetos relacionados, dados e documentação oficial |

Prompts estão em [prompts/](prompts/), contratos de exemplo em [contracts/](contracts/) e configurações propostas em [.codex/](.codex/). O [AGENTS.md](AGENTS.md) define o modo de trabalho no repositório.

## Conferir a planta

Com Python 3.12 ou superior:

```sh
python scripts/validate_plan.py
```

O comando valida os arquivos de planejamento e a consistência das configurações. Ele não executa a aplicação, não testa a qualidade dos modelos e não realiza chamadas à API.

## Ambiente de desenvolvimento

Pré-requisitos: Python 3.12.16 e uv 0.13.7. A `.python-version` seleciona o Python
do projeto; o Python global não precisa ser alterado. As dependências diretas e
transitivas estão resolvidas em `uv.lock`. SQLite vem com o Python.

No PowerShell, na raiz do repositório:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'artifacts/private/uv-cache'
$env:UV_PYTHON_DOWNLOADS = 'never'
uv sync --locked
```

Se uv não estiver no PATH desta sessão, use o executável instalado, por exemplo
`& "$env:LOCALAPPDATA/Microsoft/WinGet/Links/uv.exe"`, no lugar de `uv`.
O primeiro sync requer acesso ao PyPI. `.venv/` e o cache privado não são versionados.

Após instalar, as verificações são offline e não exigem chave OpenAI:

```powershell
uv sync --locked --offline
uv run --locked --offline pytest --basetemp artifacts/private/pytest-full
uv run --locked --offline ruff check .
uv run --locked --offline ruff format --check .
uv run --locked --offline python scripts/validate_plan.py
git diff --check
```

Para iniciar a API local, primeiro prepare o banco/snapshot como abaixo e
configure a origem e o segredo persistente da T5. Em desenvolvimento HTTP local:

```powershell
$env:TASTELOOP_ORIGIN = 'http://127.0.0.1:8000'
$env:TASTELOOP_ALLOW_INSECURE_LOCALHOST = 'true'
# Defina TASTELOOP_CATALOG_SNAPSHOT com o ID retornado pela importação.
# Defina TASTELOOP_CSRF_SECRET com 32 bytes aleatórios persistentes, em 64 dígitos hex.
uv run --locked --offline uvicorn tasteloop.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Gere o segredo uma vez com um gerador criptográfico (por exemplo secrets.token_hex(32))
e mantenha-o em armazenamento de segredos fora do Git. Não o imprima em logs,
não use o segredo fixo dos testes e não gere outro a cada inicialização.
Configuração ausente/inválida, arquivo ausente ou schema incompatível bloqueiam
startup: o servidor não cria/migra o banco nem inventa uma origem ou segredo.

`GET /health` retorna `{"status":"ok"}`. O serviço usa o banco e expõe os endpoints
de sessão da Fase 2 e POST /api/recommendations da Fase 3/T5.
A interface mínima é servida em `/` na T6. O agente permanece planejado.
Os testes HTTP da API usam cliente ASGI e bloqueiam conexões externas durante
a inicialização e as requisições. Conexões de
loopback são permitidas para o funcionamento interno do asyncio no Windows.
Neste sandbox Windows, o teste ASGI precisou de permissão para executar fora
do sandbox. Os testes exclusivos do catálogo rodam dentro dele:

```powershell
uv run --locked --offline pytest tests/test_catalog.py --basetemp artifacts/private/pytest-catalog
```

`--basetemp` usa diretórios descartáveis privados do projeto, que o pytest pode
recriar; não aponte essa opção para uma pasta de dados a preservar.

Fluxo conferido nas documentações oficiais de
[lock e sync do uv](https://docs.astral.sh/uv/concepts/projects/sync/),
[variáveis de ambiente do uv](https://docs.astral.sh/uv/reference/environment/) e
[testes do FastAPI](https://fastapi.tiangolo.com/tutorial/testing/).

## Reproduzir o catálogo sintético

Com o ambiente e as variáveis uv acima:

```powershell
uv run --locked --offline python -m tasteloop.fixtures --seed 42 --output artifacts/private/catalog-seed-42.json
Get-FileHash artifacts/private/catalog-seed-42.json -Algorithm SHA256
```

O JSON UTF-8 com LF é validado antes da escrita. O arquivo de saída é substituído
se já existir. O artefato gerado fica privado; código, contratos tipados e testes
são versionados. Não há acesso à rede, relógio atual, banco ou modelo.

O catálogo `synthetic-v2` contém 30 restaurantes fictícios, duas refeições por
restaurante (60 ofertas), 90 cotações, duas áreas (`demo-central`, `demo-north`)
e cinco personas fictícias. IDs são estáveis por posição, inclusive entre seeds;
cotações são identificadas pelo par `(offer_id, area_id)`, sem duplicatas.
Cada oferta ímpar tem cotação nas duas áreas; as pares apenas no norte.

O instante padrão é `2026-11-04T18:00:00Z`, independente da data de execução.
Via Python, `generate_catalog(seed=42, reference_at=...)` aceita outro instante
timezone-aware UTC. O intervalo suportado é de `0001-01-01T00:10:00Z` até
`9999-12-31T23:29:59.999999Z`, inclusive: reserva dez minutos antes e trinta
depois para as cotações. Instantes fora dele são rejeitados com `ValueError`
antes da aritmética temporal. Seed e referência iguais produzem os mesmos dados no ambiente
travado. A seed varia preços/taxas/ETAs gerais; os seis casos iniciais permanecem
fixos para os testes de borda. Não interprete disponibilidade ou validade em
relação ao relógio de hoje: use o instante de referência explícito do snapshot.

| Persona fictícia | Área | Orçamento total | Prazo | Vegetariana obrigatória |
| --- | --- | --- | --- | --- |
| Economia | central | 3000 centavos | 45 min | não informado |
| Vegetariana | norte | 4000 centavos | 35 min | sim |
| Rapidez | central | 5000 centavos | 25 min | não |
| Variedade | norte | 6000 centavos | 60 min | não informado |
| Limite | central | 4000 centavos | 35 min | não |

As personas são preferências iniciais, sem identidade, histórico ou sessão.
Os modelos rejeitam referências inexistentes, IDs duplicados, campos extras,
dinheiro negativo ou não inteiro (inclusive booleanos), disponibilidade não
booleana, tempos não positivos, datas sem timezone ou fora de UTC e intervalos
de validade invertidos. Cotações vencidas e ofertas indisponíveis são dados
estruturalmente válidos, preservados para testar filtros futuros.

Casos explícitos: `offer-001` soma 4000 centavos com frete e tem ETA de 35 min;
`offer-002` soma 4001 com ETA de 36 min e não atende o centro; `offer-003` está
indisponível; `offer-004` tem cotação vencida; `offer-005` tem vegetarianismo
`unknown`; `offer-006` vence exatamente no instante de referência. Há ofertas
disponíveis com cotações válidas em cada estado `yes`, `no` e `unknown`.
Nenhum filtro ou recomendador é executado nesta fatia.

Resultados e checksum em [reports/phase-1-catalog.md](reports/phase-1-catalog.md).

Na revisão, Economia passou intencionalmente de 2500 para 3000 centavos:
o cenário padrão oferece três opções de restaurantes distintos; restringir o
orçamento a 2500 preserva o caso vazio. O blueprint não fixa esse orçamento.
Preços, IDs e cotações foram preservados. Essa mudança de fixture e sua versão
geram um novo checksum, registrado em
[reports/phase-1-catalog-hardening.md](reports/phase-1-catalog-hardening.md).
O teste histórico fixa seed, instante, versão e SHA-256 do JSON exportado.
Se ele falhar, investigar como regressão; mudanças intencionais exigem revisão,
nova versão do catálogo e atualização explícita do checksum e das evidências.

## Infraestrutura e marcos da Fase 2

A infraestrutura SQLite da Fase 2/T1 está disponível em `tasteloop.database`,
sem integração ao serviço HTTP. A T2 adiciona schema e persistência do catálogo. Configure
`TASTELOOP_DB_PATH` com um caminho absoluto. Sem override, o padrão é
`LOCALAPPDATA/TasteLoop/tasteloop.sqlite3` no Windows,
`~/Library/Application Support/TasteLoop/tasteloop.sqlite3` no macOS e
`${XDG_DATA_HOME:-~/.local/share}/TasteLoop/tasteloop.sqlite3` no Linux.
Nenhum nome de usuário é fixado. Overrides devem apontar para armazenamento local
fora de pastas sincronizadas; o código não detecta provedores de sincronização.

`DatabaseConfig.from_environment()` e `Database(config)` não criam arquivos.
`db.initialize_storage()` cria explicitamente diretório e arquivo, preservando
conteúdo existente. `with db.transaction() as session:` fornece uma sessão ORM
independente, com commit em sucesso, rollback em falha e fechamento ao sair.
O proprietário do engine chama `db.close()` ao encerrar. A abertura normal exige
arquivo existente. O catálogo usa SQLAlchemy Core para tabelas e operações em lote,
com o mesmo engine e controle transacional da T1.
Os testes usam apenas arquivos temporários privados, sem criar o banco padrão.

Para criar explicitamente arquivo/schema e importar um catálogo já exportado,
com o ambiente uv acima (e, opcionalmente, TASTELOOP_DB_PATH absoluto):

```powershell
uv run --locked --offline python -m tasteloop.catalog_store init
uv run --locked --offline python -m tasteloop.fixtures --seed 42 --output artifacts/private/catalog-seed-42.json
uv run --locked --offline python -m tasteloop.catalog_store import --catalog artifacts/private/catalog-seed-42.json
```

Importar imprime o ID do snapshot; repetir os mesmos dados retorna o mesmo ID,
sem duplicação. `CatalogStore(db).load(snapshot_id)` recupera o contrato completo
e verifica seu checksum. Identidade deriva de versão, seed e referência UTC;
conteúdo divergente com essa identidade é rejeitado, sem sobrescrita. Para uma
mudança intencional, gere outro snapshot com metadados distintos e revisão explícita.
`--catalog` é obrigatório para `import` e rejeitado por `init`.

Schema v2 é criado somente em banco sem tabelas. A inicialização repetida valida
a versão; banco não versionado com tabelas, incompleto ou de outra versão exige
migração explícita. Não há migração/reset automático. Todas as operações do catálogo
verificam a versão. Comandos de manutenção devem ser executados sequencialmente;
não há retries automáticos para contenção de importações concorrentes.
Para banco v1 da T2/T3, feche os consumidores e execute explicitamente:

```powershell
uv run --locked --offline python -m tasteloop.catalog_store migrate
```

A migração v1 -> v2 adiciona sessões/perfis e atualiza a versão na mesma
transação, preservando o catálogo. `init` e operações normais não migram bancos.
O comando não cria arquivo ausente e rejeita versões/layouts desconhecidos.

T1, T2 e T3 aprovadas. Regras da T3 em `tasteloop.pricing`:
`total_cents(price_cents, fee_cents)` soma valores inteiros entre 0 e 2**63-1,
rejeitando também overflow da soma; `fits_budget(total, max_total_cents)` usa
limite inclusivo e valida ambos os valores. Não há conversão de strings,
floats, Decimal ou booleanos em dinheiro. `validate_cents(value)` expõe essa
mesma validação para futuros consumidores.

`is_quote_current(quote, at=instante_utc)` exige datetime aware em UTC e usa
`updated_at <= at < valid_until`. Assim, no instante exato de expiração a
cotação já não está válida. Use a referência explícita do snapshot sintético;
nenhuma dessas funções lê o relógio atual. São regras escalares: selecionar
oferta e cotação da mesma área/snapshot é responsabilidade do futuro serviço;
validade temporal não implica elegibilidade por disponibilidade, ETA ou dieta.
Não há ranking ou nova API nesta etapa.

T4 aprovada: `SessionStore(db)` em `tasteloop.sessions` usa
relógio UTC real por padrão, separado da referência sintética. `create(snapshot_id,
persona_id)` copia a persona e devolve `CreatedSession`; o token secreto em
`.token` é entregue somente nessa criação e deve ser protegido pelo consumidor.
Não o registre em logs. O banco contém apenas SHA-256 do token aleatório de
32 bytes; o ID interno não é credencial. `authenticate(token)`,
`read_profile(token)`, `replace_preferences(token, Preferences(...))` e
`delete(token)` validam a sessão em cada transação, sem aceitar ID-alvo.
Perfil é persistido/versionado, com pesos derivados inicialmente vazios.
Excluir uma sessão válida remove seu perfil por cascata e preserva o catálogo.

A expiração é absoluta em 24 horas, inclusive na fronteira exata, sem renovação
por acesso/alteração. Sessão expirada não autoriza operação; expiração não apaga
fisicamente os registros. Limpeza administrativa de expirados permanece futura.
T4 não inclui HTTP; a integração abaixo pertence à T5, aprovada após revisão e correção P3.
Evidências em [reports/phase-2-infrastructure.md](reports/phase-2-infrastructure.md)
e [reports/phase-2-catalog-persistence.md](reports/phase-2-catalog-persistence.md);
T3 em [reports/phase-2-money-quotes.md](reports/phase-2-money-quotes.md) e
T4 em [reports/phase-2-sessions-profiles.md](reports/phase-2-sessions-profiles.md).

## T5 — API de sessões

O servidor seleciona o snapshot por TASTELOOP_CATALOG_SNAPSHOT. A identidade é
resolvida exclusivamente pelo cookie de sessão, nunca por corpo, query ou headers
de identificadores/Authorization. GET/DELETE não aceitam parâmetros de query.

| Rota | Contrato |
| --- | --- |
| POST /api/session | JSON contendo somente persona_id; sem cookie cria sessão própria (201) |
| GET /api/session | Retorna perfil próprio, expires_at e csrf_token (200); não renova cookie/prazo |
| DELETE /api/session | Revoga sessão/perfil próprios e remove cookie (204) |

Mutações exigem exatamente um Origin idêntico à configuração, sem barra final,
path, credenciais ou porta padrão explícita. Ausente/null/divergente/duplicado
retorna 403 antes da autenticação/body. Sem fallback para Referer/forwarded headers.
GET permite Origin ausente; um Origin informado também deve ser exatamente o permitido.
Host e esquema do request devem corresponder à origem configurada.

Cookie fornecido inválido/adulterado/revogado/expirado retorna 401, inclusive na
criação; nunca é substituído automaticamente. Sem cookie, GET/DELETE retornam 401.
Com cookie válido, POST/DELETE também exigem X-CSRF-Token; ausente/incorreto ou
de outra sessão retorna 403. POST com sessão e CSRF válidos retorna 409 e mantém
a sessão existente. Bootstrap exige application/json, sem exigir CSRF prévio.

O usuário aprovou CSRF via HMAC-SHA256 com segredo persistente do servidor,
vinculado ao ID interno da sessão e separado do token bearer. CSRF retorna no
corpo do GET/POST bem-sucedidos e volta somente no header; não em cookie/URL.
Reabertura com o mesmo segredo preserva CSRF. Rotação explícita do segredo
invalida os CSRF anteriores; um GET recupera o novo, sem renovar a sessão.
Nenhum token bearer/hash é retornado no JSON. O bearer vai somente em Set-Cookie.

HTTPS usa cookie __Host-tasteloop_session, HttpOnly, SameSite=Strict, Secure,
Path=/, sem Domain. HTTP sem Secure só funciona com flag explícita e origem
localhost/127.0.0.1/[::1]; usa outro nome, tasteloop_session_dev. HTTPS continua
exigindo Secure mesmo com a flag local habilitada. Testes HTTP usam HTTPS simulado
no TestClient; não demonstram TLS real ou execução em navegador.

Respostas /api/ usam no-store, no-cache, Vary Cookie/Origin, nosniff, no-referrer,
DENY e CSP restritiva, inclusive em erros. Não há CORS liberado. Erros não
refletem valores recebidos ou exceções internas. O código não registra credenciais;
use --no-access-log para impedir que o servidor registre query strings deliberadamente
maliciosas. Logs de proxy/infraestrutura externos também devem omitir headers,
cookies, corpos e queries sensíveis; não foram configurados nesta tarefa.

Criação limita body a 4096 bytes (413); formato/campos/persona inválidos retornam
422 e content-type inadequado retorna 415. Limites locais: 60 requests/minuto por
sessão válida e 10 tentativas de criação/minuto por IP observado, com até 4096
chaves ativas e expiração em 60 s. Excesso retorna 429/Retry-After. São controles
em memória de processo único, não defesa distribuída contra DoS; reiniciar os
contadores não altera sessões no SQLite. Não há frontend ou atualização HTTP
de preferências nesta fatia. Evidências em
[reports/phase-2-session-http.md](reports/phase-2-session-http.md). Auditoria T6 e
encerramento da Fase 2 em [reports/phase-2-integration-audit.md](reports/phase-2-integration-audit.md).

## Fase 3 — T5: recomendações HTTP

Após criar a sessão, POST /api/recommendations aceita JSON como
`{"policy":"compare"}`, com o cookie próprio, Origin configurado e X-CSRF-Token
retornado pela API de sessão. Chaves JSON repetidas em qualquer objeto do corpo
retornam 422 sanitizado. A/B/compare compartilham as mesmas regras de
elegibilidade. A resposta limita a exibição a três restaurantes distintos;
rankings completos permanecem internos. Não há formulário nesta tarefa.

O checkout usa por padrão data/synthetic/popularity-seed-42.json apenas para o
snapshot compatível. Para outros snapshots ou execução sem assets do repositório,
defina TASTELOOP_POPULARITY_DIR como diretório absoluto local contendo
`<snapshot_id>.json` para cada snapshot das sessões ainda usadas. Gere as fixtures
explicitamente com a CLI da T3; ausência/incompatibilidade gera erro sanitizado,
sem regeneração automática. Não são necessários API paga, chave ou rede externa.
Contrato, provisionamento e limites em
[reports/phase-3-recommendation-http.md](reports/phase-3-recommendation-http.md).

## Fase 3 — T6: formulário local

Prepare o banco e importe o snapshot com seed 42 conforme as instruções de
persistência acima. Inicie o servidor com a origem e o segredo local descritos
em Ambiente de desenvolvimento. Abra **<http://127.0.0.1:8000/>** usando o mesmo
host e porta configurados. O segredo protege a sessão local e nenhuma chave de
API é necessária.

Selecione o perfil fictício padrão e inicie a sessão. Deixe os filtros em
branco e use **Comparar A e B** para ver as duas listas sob as mesmas condições.
Abra **Ver razões** para conferir os fatos de cada oferta. Recarregue a página
para recuperar a sessão. Se ela expirou ou foi revogada, inicie outra pelo
formulário. Abas da mesma origem compartilham a sessão do navegador. Envie
orçamento `0,00` para ver a lista vazia ou
`12,345` para verificar a validação de entrada. O formulário também funciona
com orçamento em reais usando ponto decimal, sem separador de milhares.

Para verificar com teclado, percorra os controles com Tab e abra as razões com
Espaço. Reduza a janela para largura de celular para conferir a disposição das
listas. O formulário usa JavaScript e arquivos locais. As razões, a elegibilidade
e a ordenação vêm da API. [Escopo e evidências](reports/phase-3-minimal-form.md).

Para rodar o teste de navegador opcional com o Firefox já instalado no Windows:

```powershell
$env:TASTELOOP_TEST_FIREFOX = 'C:\Program Files\Mozilla Firefox\firefox.exe'
uv run --locked --offline pytest tests/test_demo_firefox.py
Remove-Item Env:TASTELOOP_TEST_FIREFOX
```

O teste usa um perfil temporário, abre duas abas e executa a aplicação em loopback.
