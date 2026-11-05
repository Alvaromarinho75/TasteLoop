# Fase 2 — T6: auditoria de integração

Data: 5/11/2026. Base: T5 aprovada/publicada em
`bce5ce263eb3df3dadbf4f2d1051811624091215`, branch
`codex/phase-2-sqlite-infrastructure`, árvore inicialmente limpa.
Auditoria solicitada pelo autor, seguida de correção P2 explicitamente autorizada.
Sem push, merge, instalações, chamadas pagas ou funcionalidades da Fase 3.
Após aprovação oficial, o autor autorizou commit local de encerramento.
Os resultados iniciais e os da correção são distinguidos abaixo.

Estado atual: P2 corrigido e verificado pelo coordenador e pelo reviewer.
T6 e encerramento técnico da Fase 2 oficialmente aprovados pelo autor.
Resultados da correção e registro do encerramento ao final. Os pareceres e
pendências iniciais abaixo são evidências históricas, não o estado atual.

## Parecer inicial da auditoria (antes da correção)

Não encerrar a Fase 2 ainda. Um defeito importante P2 na importação programática
foi reproduzido tanto pelo coordenador quanto pelo reviewer. As demais fronteiras
verificadas passaram; suíte verde não cobre essa rejeição estrita de tipos.
Correção e teste de regressão abaixo ficam propostos, aguardando decisão do autor.

## Fontes e responsabilidades

Coordenador: AGENTS.md, PROJECT_SPEC.md, PLANS.md, arquitetura, roadmap,
contratos JSON, relatórios T1–T5, implementação e testes atuais. Executou a suíte
offline, um novo teste integrado em arquivo SQLite e sondagem independente da
coerção de tipos. Atualizou apenas teste e documentação factual de estado/rotas.
Os relatórios T1–T5 são históricos: seus limites e contagens não representam
o estado final sem as tarefas posteriores.

O subagente personalizado reviewer foi realmente executado como
`/root/reviewer_phase2_integration`, somente leitura. Inspecionou diretamente
código, contratos, testes e histórico; não se limitou aos relatórios. Não editou
arquivos nem executou a suíte completa. Suas sondagens usaram SQLite em memória.
Não há telemetria independente do modelo/esforço efetivamente servido.

## Achado importante P2 — revalidação perde tipos antes de persistir

Arquivo: `src/tasteloop/catalog_store.py`, linhas 66–68, especialmente 68:
`Catalog.model_validate_json(catalog.model_dump_json())`.

O comentário promete revalidar objetos produzidos por model_copy/model_construct,
mas a serialização ocorre antes da validação. Um True inserido como valor Python
em um campo inteiro estrito pode virar 1 no JSON, sendo aceito e persistido como
int. Isso viola a rejeição de tipos inválidos e a preservação de valores na
fronteira programática, apesar de pricing.validate_cents(True) rejeitá-lo.

Reprodução executada por ambos, em bancos independentes em memória:

1. Gerar catálogo válido; substituir seu primeiro registro de uma coleção usando
   record.model_copy(update={campo: True}); recolocar a tupla no catálogo via
   catalog.model_copy(update={colecao: registros}).
2. Inicializar schema atual e chamar CatalogStore.import_catalog nesse objeto.
3. Recuperar: offers.price_cents, quotes.fee_cents, personas.max_total_cents e
   quotes.eta_minutes foram todos aceitos e recuperados como int(1), em quatro
   execuções isoladas. Validação do dump Python bruto rejeitou os mesmos objetos.
4. Criar sessão da persona adulterada: seu perfil privado recebe orçamento 1.

Não foi demonstrado acesso cruzado nem exploração HTTP. A CLI valida o JSON de
entrada antes desse ponto e rejeita booleanos nos campos inteiros. O defeito está
na importação programática que afirma revalidar objetos sem confiar na construção.
Não é preferência de estilo, previsão de carga ou funcionalidade futura.

Correção mínima proposta: validar recursivamente valores Python antes da
serialização, por exemplo Catalog.model_validate(catalog.model_dump(mode="python")),
preservando a checagem signed64 e a transação existentes. Essa alternativa
rejeitou os quatro casos nas sondagens; não foi aplicada à implementação.

Regressão proposta: parametrizar os quatro pares acima em test_catalog_store.py;
manter um snapshot válido já importado, adulterar outro seed com bool, exigir
ValidationError ao importar, confirmar que só o snapshot anterior e suas linhas
permanecem, e comparar sua recuperação integral. Esse teste deve falhar na versão
atual. Não foi adicionado um xfail nem um teste que aceite a coerção para fazer a
suíte parecer cobrir o contrato; a sondagem reproduz o defeito e esta proposta
explicita a cobertura pendente.

## Verificação integrada do coordenador

Novo `tests/test_phase2_integration.py`: arquivo SQLite temporário, transações e
lifespans reais de FastAPI/TestClient, sem servidor remoto. O cenário verifica:

- Dois snapshots com IDs internos iguais e personas de orçamento diferente.
- Fixture v1 com tabelas de catálogo preservadas; migração explícita para v2.
- Startup pela configuração de ambiente, incluindo segredo HMAC estável e HTTP
  localhost habilitado explicitamente; nenhum serviço externo ou chave OpenAI.
- Criação de A no snapshot original; restart com outro snapshot padrão e criação
  de B. A mantém seu snapshot, B recebe o novo. Atualização de A pela camada de
  domínio (não existe endpoint HTTP de atualização nesta fase), versão 2 e B intacto.
- Reexecução da migração com dados privados, recuperação integral dos snapshots,
  FKs ativas e foreign_key_check sem violações.
- Soma recuperada 4000/4001, orçamento inclusivo e vencimento em valid_until,
  usando relógio sintético para cotações e relógio separado para sessões.
- Nova reabertura: cookie recupera perfil/versão, CSRF e expiração originais;
  GET não envia novo cookie; respostas privadas no-store.
- CSRF de B não encerra A; POST autenticado com CSRF próprio retorna 409 sem
  mudar estado; exclusão revoga A e preserva B. B expira exatamente na fronteira.
- Reabertura final confirma snapshots íntegros e cascata de A. B expirado continua
  armazenado, conforme retenção já aceita, mas não pode se autenticar.

Na primeira execução, o teste procurava a oferta 002 na área central da persona
01, onde não existe cotação: StopIteration. Corrigida a preparação para atualizar
A à área demo-north, que contém as duas cotações de fronteira. Isso foi erro no
novo teste, não defeito funcional; a execução corrigida passou.

## Verificação independente do reviewer

O reviewer carregou com git show o schema e importador efetivos do commit T2
`0418567af00eed7f7c41e040bca02b9530f7b899`. Criou banco v1 e importou dois
snapshots com esse código histórico, depois executou a migração atual. Recuperação
integral, duas sessões de snapshots distintos, perfil A versão 2/orçamento 4001,
reexecução da migração e preservação de metadados/expirações/perfis passaram.
Também verificou soma 4000, fronteiras inclusivas 4000/4001, relógio sintético
e rejeição da sessão exatamente após suas 24 horas, sem renovação.

Reproduziu independentemente o P2 e a propagação ao perfil. Não identificou outro
defeito demonstrado em identidade, hash, autorização, Origin, HMAC ou cookies.
Parecer do reviewer: corrigir P2 e acrescentar regressão antes de encerrar.

Na leitura final independente do novo test_phase2_integration.py, sem executar
o teste, não identificou falso positivo ou preparação incorreta relevante.
Confirmou que reinjetar os cookies após exclusão/na fronteira de expiração testa
a autorização do servidor sem deixar o CookieJar mascarar o resultado. Destacou
que a fixture v1 recomposta não substitui sua sondagem com código histórico real.
O parecer P2 permaneceu inalterado.

## Critérios de aceitação na auditoria inicial

| Critério | Resultado e evidência |
| --- | --- |
| T1: conexão, FKs, transações e fechamento | Atendido nos testes existentes, inclusive aquisição/liberação efetivas e rollback; integração também verifica FKs após reabertura |
| T2: catálogo completo, ordem, IDs, dinheiro, UTC e snapshots coexistentes | Atendido para entradas válidas, round-trip/checksum e reabertura; rejeição de tipos na importação programática pendente pelo P2 |
| T2: importação atômica/idempotente e divergência | Atendido nos testes de falhas intermediárias/finais, idempotência, corrupção e conflito de conteúdo válido; não confundir com validação inválida pendente |
| Schema: vazio/legado/incompatível e migração explícita | Atendido nos cenários testados, rollback DDL e reexecução; reviewer confirmou schema v1 histórico real |
| T3: signed64, soma exata, orçamento inclusivo e cotações UTC | Atendido na camada pricing e snapshots válidos, inclusive limites 4000/4001 e valid_until; importação não pode normalizar um operando inválido antes disso |
| T4: token seguro, hash, isolamento, perfil versionado e 24 horas | Atendido nos testes de domínio/HTTP/reabertura; nenhuma renovação implícita observada |
| T5: GET/POST/DELETE, 401/403/409, Origin, CSRF e cookies | Atendido pela suíte HTTP, inclusive Origin ausente/null/divergente, CSRF de outra sessão, revogação, expiração e flags HTTPS/local explícito |
| T5: erros, cache, limites e configuração obrigatória | Atendido nos testes definidos: no-store, sanitização, segredo persistente obrigatório, 4096/4097 bytes e limite local de taxa |
| Documentação consistente com escopo atual | Cabeçalhos e tabela de rotas corrigidos nesta auditoria; contratos de agente/ranking continuam planejados, não implementados |
| R$ 0 e independência de serviços externos | Atendido no runtime atual inspecionado e nos fluxos offline executados; configuração mantém live desligado e orçamento zero |
| Encerramento da Fase 2 | Pendente: correção/regressão P2, verificações posteriores e aprovação do autor |

## Checks executados

- `.venv/Scripts/python.exe -m pytest tests/test_phase2_integration.py --basetemp artifacts/private/pytest-t6-integration-final`:
  1 passou (2,56 s), antes da asserção adicional de reabertura final.
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-t6-full`:
  211 passaram (31,46 s), também antes dessa última asserção; rodada final abaixo.
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-t6-close`:
  211 passaram (55,33 s), incluindo reabertura final e cascata. Depois, o início
  do relógio injetado do novo teste foi ajustado para datetime.now(UTC), evitando
  que o CookieJar descarte cookies após uma data fixa no futuro. O catálogo segue
  com referência sintética fixa; a fronteira de expiração segue explícita.
- `.venv/Scripts/python.exe -m pytest tests/test_phase2_integration.py --basetemp artifacts/private/pytest-t6-clock-final`:
  versão final do teste passou (1 teste, 6,83 s). Sem novo código de produção.
- Ruff check e format --check passaram (19 arquivos). validate_plan.py passou
  (24 Markdown, 7 TOML, 3 contratos JSON). Diff examinado, incluindo arquivos
  novos; git diff --check passou. A validação do plano verifica orçamento zero
  e live desligado, sem alegar execução de agente ou qualidade de recomendação.
- Sondagem python -B do coordenador: quatro coerções indevidas reproduzidas e
  propagação ao perfil confirmada, SQLite em memória, sem mutações no código.
- TestClient no Windows executado fora do sandbox com permissão adicional;
  rede externa bloqueada pelos testes HTTP, loopback permitido para asyncio.

## Limitações da auditoria inicial e melhorias futuras

Sem achado crítico/P1 demonstrado. P2 acima é importante e impede recomendar
encerramento. Desatualização documental de status/rotas corrigida sem ampliar API.

Limitações já aceitas: validação de schema não audita todo DDL adulterado; views
sem tabelas não bloqueiam init; hash/checksum não defendem atacante com acesso
ao arquivo; caminho configurável não certifica que pasta não esteja sincronizada.
Sessões expiradas são negadas e retidas; limpeza fica futura. Segredo HMAC deve
permanecer estável, rotação muda CSRF. Limite de taxa é local ao processo e pode
reiniciar; CLI/migração são manutenção sequencial, sem retry de concorrência.

Sem benchmark/carga, browser real, TLS/proxy real, múltiplos workers, falha de
processo/disco durante commit, testes Linux/macOS ou garantia universal de
segurança. Testes ASGI verificam contrato HTTP, não comportamento de navegador.
O reviewer não rodou HTTP, disco nem suíte completa; esses resultados são do
coordenador. Não foram executadas análises exaustivas de todas as mutações possíveis.

Runtime atual não importa/aciona cliente OpenAI nem exige serviço externo. SDK
no lock não implica chamada ou gasto. Não houve instalação/contratação/download
externo nesta auditoria. Modo conversacional offline gratuito e demo com ranking
continuam futuros; a Fase 2 demonstra persistência/sessões, sem alegar produto final.

## Correção P2 autorizada após a auditoria

O autor aprovou o parecer da T6 e autorizou somente a correção mínima e robusta
do P2, regressões, verificações e revisão independente direcionada. Não autorizou
commit/publicação nem encerrou a Fase 2.

Causa: o caminho anterior validava uma representação JSON já normalizada; bool
em campo inteiro adulterado por model_copy podia ser transformado em 0/1 antes
de alcançar o contrato strict=True. False em ETA podia ser rejeitado apenas pelo
mínimo positivo, sem demonstrar preservação/rejeição do tipo original.

Correção em src/tasteloop/catalog_store.py, linhas 67–69:
Catalog.model_validate(catalog.model_dump(mode="python")). O dump Python
recursivo conserva os valores booleanos dos modelos aninhados; a reconstrução
pelos contratos existentes os rejeita com ValidationError/int_type. Isso ocorre
antes de calcular identidade/checksum, abrir transação ou produzir SQL. O restante
da importação, signed64, checksum, schema, sessões e migrações permanece intacto.
Sem nova dependência ou mudança de arquitetura/contrato.

Novos testes em tests/test_catalog_store.py:

- Dez casos (True/False × offers.price_cents, quotes.fee_cents,
  personas.max_total_cents, quotes.eta_minutes, personas.max_eta_minutes).
  Adulteram registro aninhado e catálogo por model_copy. Exigem int_type no campo
  correto e comparam o conteúdo completo de todas as tabelas antes/depois e após
  reabertura, preservando o snapshot original integralmente.
- Dois casos de propagação: com duas sessões/perfis existentes, rejeitar orçamento
  bool da persona de outro snapshot; impedir criação de sessão desse snapshot
  ausente e confirmar que todas as tabelas, credenciais, perfis e expirações
  anteriores permanecem inalterados. Depois, importar o catálogo válido de mesmo
  seed e criar seu perfil corretamente, comprovando recuperação do caminho válido.

### Sensibilidade à regressão original

Os 12 casos foram executados contra a implementação anterior antes da mudança:
12 falharam (10 por não lançar ValidationError; 2 por não rejeitar False em ETA
como int_type). Nenhum xfail ou alteração de expectativa foi usado para ocultar
o defeito. Após a correção os mesmos 12 passaram, sem mudar seus oráculos.
Logo, restaurar a revalidação por JSON seria detectado. Os caminhos reproduzidos
na auditoria agora são rejeitados antes de persistir e não propagam orçamento
normalizado ao perfil; isso não equivale a uma prova para toda entrada possível.

### Verificações do coordenador após a correção

- `.venv/Scripts/python.exe -m pytest tests/test_catalog_store.py -k 'copied_boolean or cannot_propagate' --tb=line --basetemp artifacts/private/pytest-t6-p2-before`:
  12 falharam como esperado contra a implementação anterior (3,61 s).
- Mesma seleção após a correção, basetemp artifacts/private/pytest-t6-p2-after:
  12 passaram (3,47 s); 20 casos existentes não selecionados nessa rodada.
- `.venv/Scripts/python.exe -m pytest tests/test_catalog_store.py --basetemp artifacts/private/pytest-t6-p2-catalog`:
  32 passaram (22,57 s), incluindo CLI, integridade, idempotência e falhas de importação.
- `.venv/Scripts/python.exe -m pytest tests/test_phase2_integration.py --basetemp artifacts/private/pytest-t6-p2-integration`:
  1 passou (3,55 s), migração/reabertura/HTTP/isolamento e regras monetárias.
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-t6-p2-full`:
  223 passaram (44,33 s), incluindo os novos testes e o teste integrado T6.
- Ruff check/format --check passaram (19 arquivos); a formatação inicial dos
  novos testes foi corrigida antes das rodadas completas. validate_plan.py passou
  (24 Markdown, 7 TOML, 3 JSON); git diff --check passou e diff final inspecionado.

Testes de catálogo executados no sandbox. Integração e suíte completa tiveram
permissão adicional para ASGI no Windows, com rede externa bloqueada nos testes
HTTP e sem chamadas pagas, ferramentas adicionais ou serviços externos.

### Verificação independente direcionada

O reviewer foi realmente executado novamente como
`/root/reviewer_phase2_integration`, somente leitura, examinando diretamente o
diff de produção e dos testes. Não se baseou apenas nos resultados do coordenador.
Executou sondagem própria com SQLite em memória:

- 20 combinações: cinco campos × True/False × model_copy/model_construct,
  todas rejeitadas com int_type; tabelas e duas sessões/perfis preservados.
- Snapshots rejeitados indisponíveis para criar perfis.
- Seeds 42, 43 e 2**80: importação válida, JSON recuperado exatamente,
  idempotência e sessões anteriores preservadas.
- git diff --check dos dois arquivos passou, com apenas avisos CRLF.

Sem novos achados; considerou P2 corrigido no escopo verificado e deu parecer
favorável ao encerramento técnico condicionado às verificações/documentação do
coordenador. Não executou suíte completa, disco ou HTTP nesta rodada; esses
resultados acima são exclusivamente do coordenador.

### Critérios e parecer após a correção

A pendência de rejeição de tipos na importação T2 foi atendida nos casos definidos,
assim como o bloqueio da propagação ao perfil. Critérios T1–T5 e integração T6
continuam atendidos nos cenários executados, sem novo defeito demonstrado.
A recomendação inicial de não encerrar fica substituída por recomendação técnica
favorável, aguardando aprovação final do autor. PLANS.md mantém Fase 2 desmarcada.

Permanecem as limitações aceitas de schema/arquivo local, retenção de expiradas,
concorrência/rate limiting por processo e ausência de browser/TLS/carga/falhas de
disco/processo e de execução multiplataforma. Esta correção não repara dados já
importados incorretamente por versões anteriores: os artefatos locais da auditoria
eram temporários e não foi demonstrado catálogo de operação afetado. Não há
migração ou saneamento automático. Nenhuma alegação de segurança universal.
Sem commit, push, merge, Fase 3, instalações ou chamadas pagas; orçamento R$ 0.

## Encerramento formal aprovado pelo autor

Em 5/11/2026, o autor aprovou oficialmente a T6 e o encerramento técnico da
Fase 2, reconhecendo a correção P2, as 12 regressões aprovadas, a suíte de 223
testes e a confirmação independente do reviewer. Autorizou commit local da
correção, testes de integração e documentação; não autorizou push ou merge.

PLANS.md marca a Fase 2 concluída. README, especificação, arquitetura e roadmap
refletem o estado entregue, mantendo recomendações/conversação e Fase 3 como
trabalho futuro. Evidências, resultados iniciais, decisões, limitações e parecer
do reviewer foram preservados neste relatório. A aprovação final substitui as
pendências históricas de aprovação registradas nas seções anteriores.

Verificações comportamentais vigentes: 223 testes passaram após a correção,
incluindo 12 regressões P2 e integração T6. Neste encerramento houve somente
atualização documental; código e testes aprovados permanecem inalterados.
Ruff check/format --check passaram novamente (19 arquivos); validação do plano
passou (24 Markdown, 7 TOML, 3 JSON), assim como git diff --check. Diff e nove
arquivos previstos foram inspecionados, sem credenciais identificadas nem banco,
.env, cache ou artefatos privados no conjunto do commit. A chave HMAC presente
no teste é determinística e exclusiva do teste, sem segredo operacional.
A suíte completa não foi repetida por esta alteração apenas documental; a
evidência permanece a execução após a correção P2. Nenhuma instalação foi feita.

Restrição permanente preservada: R$ 0 em gastos adicionais, sem dependência
de APIs pagas, trials/créditos promocionais ou contratação. Sem Fase 3, push,
merge, publicação ou chamadas pagas nesta operação de encerramento.
