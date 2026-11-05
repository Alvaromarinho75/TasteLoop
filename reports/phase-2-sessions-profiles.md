# Fase 2 — T4: sessões e perfis

5/11/2026. Base: T3 encerrada em
`2e6827c1992941bf85ad9499912ebbf15786c579`. T4 aprovada pelo autor condicionada
à correção P3, com commit local de encerramento autorizado após verificações.
Sem push, merge, novas dependências, ferramentas instaladas ou chamadas pagas.
Implementação inicial sem subagentes; reviewer executado posteriormente por pedido
do autor. Nenhuma skill adicional ofereceu vantagem concreta nesta fatia.

## Implementação e decisões

- `sessions.py`: SessionStore com criação, autenticação, leitura de perfil,
  substituição de preferências explícitas e exclusão própria. Toda operação
  privada autentica novamente dentro de sua transação; nenhum método recebe
  user_id/session_id-alvo para escolher o proprietário. O token é credencial
  bearer: quem obtiver um token válido poderá representar aquela sessão.
- Token gerado por secrets.token_urlsafe(32), com 256 bits aleatórios do SO;
  somente SHA-256 é persistido, com unicidade. ID interno independente, gerado
  por secrets.token_hex(16), não autentica. CreatedSession entrega o token
  bruto uma vez, omitindo-o do repr; autenticação retorna somente metadados.
  Nenhum token é passado como parâmetro SQL, registrado ou salvo em texto puro.
- Expiração absoluta: created_at + 24 h, sem alteração posterior. Relógio UTC
  real do servidor por padrão, injetável nos testes; nenhum timestamp de
  catálogo ou argumento de horário do cliente define a expiração. Intervalo
  autorizado: created_at <= now < expires_at. Clock naive/não UTC/tipo inválido
  é rejeitado; overflow do prazo de 24 h não deixa registros parciais.
- Perfil copia valores de persona do snapshot carregado e verificado, sem
  referências mutáveis à fixture. Preferências tipadas e versionadas por sessão;
  derived_weights começa vazio e não é atualizado por inferência nesta etapa.
  Alterar preferências incrementa a versão sem renovar prazo. Revalidação de
  campos ocorre antes da escrita, mesmo para model_copy sem validação.
- `catalog_schema.py`: v2 adiciona demo_sessions/preference_profiles. FK de
  sessão para persona inclui snapshot_id; perfil referencia sessão+snapshot
  com ON DELETE CASCADE e área+snapshot. Restrição impede perfil órfão ou com
  snapshot diferente do proprietário. Exclusão do catálogo referenciado por
  sessão não é disponibilizada pelo serviço e as FKs continuam aplicáveis.
- `migrate_schema` e CLI `catalog_store migrate`: migração aditiva explícita
  v1 -> v2, transacional, sem alterar tabelas/dados do catálogo. init cria v2
  somente sem tabelas; operações normais bloqueiam v1. Repetir migrate em v2
  é no-op após validar versão. Schema desconhecido/incompleto não é adotado.
  A decisão anterior sobre views legadas continua mantida: inspeção de tabelas.

Fontes oficiais consultadas: [secrets no Python 3.12](https://docs.python.org/3.12/library/secrets.html),
[FKs compostas e cascata SQLAlchemy 2.1](https://docs.sqlalchemy.org/en/21/core/constraints.html)
e [sessões OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html).

## Testes e resultados

Testes em SQLite real em arquivo privado temporário:

- Geração com 32 bytes explícitos, IDs distintos, hash persistido, ausência dos
  tokens no dump SQL e repr. Cópia correta da persona e catálogo inalterado.
- Sessão/perfil após reabertura, tokens inválidos/adulterados, IDs e hashes
  apresentados como token rejeitados, tentativas de passar ID de B sem efeito.
- Sessões A/B com mesma persona e com snapshots diferentes: alterar/excluir A
  preserva B e catálogo. Objetos devolvidos não compartilham dicionário persistido.
- Limite exato de 24 h e microssegundo anterior; acesso/alteração não renovam.
  Todas as operações privadas rejeitam expirados. Clock real verificado contra
  intervalo UTC observado; clock anterior à criação não autoriza.
- Falha injetada no insert do perfil desfaz criação da sessão; persona/snapshot
  ausentes não deixam dados; colisão de token não sobrescreve sessão anterior.
- Atualizações inválidas, órfãos e FKs entre snapshots rejeitados. Cascata
  remove apenas perfil próprio; PRAGMA foreign_key_check sem violações.
- Migração explícita preserva JSON do snapshot; falha injetada após criação
  da tabela de sessões reverte DDL e mantém versão 1. Fixture v1 remove apenas
  as duas tabelas novas vazias e restaura versão 1; DDL de catálogo é inalterado.
- Versão desconhecida não migra nem autoriza sessão. CLI migrate testada em
  processo separado. Importação do módulo não cria armazenamento.

Falha observada na rodada inicial: 24 testes passaram e um falhou porque
model_dump_json podia serializar bool em campo int como 1 antes da validação.
Corrigido replace_preferences para validar dict(preferences), mantendo os tipos
Python originais. O caso de bool em todas as atualizações inválidas agora passa;
não se enfraqueceu a asserção que encontrou a falha.

Verificações com dependências já instaladas, sem resolução de rede:

- `.venv/Scripts/python.exe -m pytest tests/test_sessions.py tests/test_catalog_store.py --basetemp artifacts/private/pytest-t4-persistence`:
  47 testes passaram no sandbox (43,74 s), antes dos dois testes finais.
- `.venv/Scripts/python.exe -m pytest tests/test_sessions.py --basetemp artifacts/private/pytest-t4-final`:
  29 testes passaram no sandbox (15,54 s).
- Ruff check e format --check passaram (15 arquivos).

- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-t4-full`:
  156 testes passaram (67,59 s), fora do sandbox com autorização para ASGI;
  testes históricos de catálogo, persistência e dinheiro continuaram passando.
- `.venv/Scripts/python.exe scripts/validate_plan.py`: passou
  (22 Markdown, 7 TOML, 3 contratos JSON).
- `git diff --check`: passou; diff de código e documentação examinado, incluindo
  arquivos novos. Avisos LF/CRLF do Git não indicaram erro de whitespace.

## Limitações

Sem autenticação de pessoas: são sessões anônimas separadas. Acesso direto ao
arquivo/engine por código ou usuário privilegiado não é isolado pelo SQLite.
Sem HTTP, cookies, Origin/CSRF, endpoint de trace, rate limiting ou UI; esses
controles permanecem em T5 ou fases posteriores. Não há coleta automática de
sessões expiradas: expiração bloqueia uso, mas não implica remoção física.
Exclusão pelo serviço exige token ainda válido; limpeza administrativa é futura.

Atualizações de perfil são substituições completas e incrementam versão; não
há promessa de merge de edições concorrentes, retry ou escalabilidade. As
transações são curtas e sem chamadas externas. Migração deve ocorrer com
consumidores parados; não há downgrade/migração genérica. Validação de versão
e nomes de tabelas não é auditoria exaustiva de DDL adulterado manualmente.
Execução verificada somente em Windows/Python 3.12.16. Não foi realizada
simulação de falha de disco/processo durante commit.
Testes da suíte completa usam execução autorizada fora do sandbox para ASGI
Windows e mantêm o bloqueio de conexões externas. T5 não iniciada.

## Revisão independente e encerramento P3

O subagente personalizado reviewer foi realmente executado como
`/root/reviewer_t4`, em modo somente leitura contra a T3. Não demonstrou defeito
funcional bloqueante/importante. Identificou uma fragilidade P3: a reexecução da
migração era testada antes de criar sessões, permitindo que uma regressão que
apagasse dados privados passasse despercebida. O autor condicionou o encerramento
à correção desse teste, sem alteração da implementação caso continuasse correta.

O teste test_explicit_migration_preserves_existing_snapshots foi reforçado:

- Prepara schema v1 com dois snapshots, migra explicitamente para v2 e cria
  duas sessões de personas/snapshots diferentes, com horários distintos.
- Atualiza orçamento/categorias de A e verifica versão 2; B permanece versão 1.
- Reexecuta migrate_schema com dados privados existentes e confirma ambas as
  credenciais, metadados completos (incluindo criação/expiração), perfis completos
  e versões. Confere IDs persistidos, schema 2 e JSON integral dos dois snapshots.

Evidência de sensibilidade: uma sondagem python -B carregou a função de teste
via runpy, usando SQLite apenas em memória, autocommit=False e FKs ativas.
Substituiu migrate_schema somente no namespace em memória do teste por um wrapper
que chama a migração real e então apaga preference_profiles e demo_sessions.
O teste reforçado falhou com SessionUnavailable na autenticação após reexecução;
a sondagem confirmou zero sessões e perfis e terminou com detecção bem-sucedida.
Nenhum código mutante foi escrito em disco. A implementação real passou pelo
mesmo teste em SQLite em arquivo. Isso cobre a regressão específica, não todas
as possíveis falhas destrutivas. Nenhum código de produção foi alterado nesta correção.

Verificações de encerramento:

- `.venv/Scripts/python.exe -m pytest tests/test_sessions.py --basetemp artifacts/private/pytest-t4-p3`:
  29 testes passaram no sandbox (10,19 s).
- Ruff check e format --check passaram (15 arquivos).
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-t4-close`:
  156 testes passaram (25,59 s), fora do sandbox com autorização para ASGI;
  conexões externas continuaram bloqueadas pelo teste.
- validate_plan.py passou (22 Markdown, 7 TOML, 3 contratos JSON).
- Diff final e arquivos novos examinados; check de whitespace passou antes do
  commit local. Sem novas ferramentas, push, merge ou avanço para T5.
