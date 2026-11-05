# Fase 2 — T1: infraestrutura SQLite

Escopo autorizado: somente T1; plano aprovado em princípio após Fase 1 no commit
`a339a4c558f05be3a324ffcf030cbb94de2f0487`. Implementação inicial sem novas
dependências, API paga, subagentes, commits ou push. Posteriormente o autor
solicitou revisão independente, correção P3 e commit local (abaixo).
Seleção efetiva do coordenador Sol/Medium não
atestada por telemetria nesta execução.

## Esclarecimentos de arquitetura

- Sem Alembic inicialmente: T2 introduzirá versão de schema e criação apenas de
  schema vazio. Futuras mudanças aditivas terão versão e procedimento explícitos;
  mudanças de tabelas exigirão migração transacional testada, possivelmente com
  cópia para tabela nova, validação e troca. Versão incompatível bloqueia abertura;
  nunca recriar/apagar automaticamente. Alembic pode ser adotado posteriormente
  por decisão registrada. Descarte de dados da demo só mediante ação explícita.
- Política HTTP planejada para T5: mutações exigem um único Origin exatamente
  igual à origem configurada (scheme, host e porta); ausente, null, malformado
  ou diferente retorna 403, sem fallback para Host/Referer/forwarded headers.
  Bootstrap sem cookie exige Origin válido e application/json. Cookie fornecido
  mas inválido/expirado recebe 401, sem bootstrap implícito. Com sessão válida,
  mutações exigem também CSRF dessa sessão no header; ausente/incorreto retorna
  403. POST /api/session com Origin e CSRF válidos retorna 409 e preserva cookie
  e perfil existentes. Origin é verificado antes do restante. GET /api/session
  não muda estado, exige sessão válida, retorna CSRF no corpo e no-store, sem
  CORS; Origin externo, quando fornecido, é rejeitado, ausência é permitida no GET.
  Clientes de linha de comando terão de enviar Origin nas mutações. Esses
  controles ainda não estão implementados nem testados.
- Caminho: override absoluto TASTELOOP_DB_PATH ou diretório local de dados do
  sistema. Não se usa cwd como fallback. Configuração não cria diretórios.
  A opção de caminho não certifica ausência de sincronização ou protege contra
  um atacante local com acesso ao arquivo. Testes injetam diretório temporário.

## Implementação

`src/tasteloop/database.py`: engine síncrono SQLAlchemy 2.1.8 já no lock,
Python 3.12 com autocommit=False, FK habilitada/verificada fora de transação em
cada conexão, timeout padrão de 5 s (configurável até 30 s). URI SQLite em modo
rw para abertura normal, rwc apenas para inicialização explícita; URL construída
sem interpolação de credenciais ou SQL. Sessão ORM por unidade de trabalho,
commit/rollback/close por context manager; dispose explícito do engine.

Referência: [dialeto SQLite do SQLAlchemy 2.1](https://docs.sqlalchemy.org/en/21/dialects/sqlite.html).
O serviço HTTP permanece mínimo; integração do ciclo de vida com requisições
será feita quando houver consumidor. T1 não contém modelos/tabelas de domínio,
schema versionado, catálogo persistido ou isolamento entre visitantes.

## Verificações

Executadas com os binários já instalados na .venv, sem resolução de dependências:

- `.venv/Scripts/python.exe -m pytest tests/test_database.py --basetemp artifacts/private/pytest-t1`:
  5 testes passaram. Arquivo com espaços e #; abertura sem criação; configuração;
  persistência após reabertura; rollback integral; FKs em duas conexões físicas;
  sessões ORM distintas; conexões devolvidas ao pool; rollback de DDL.
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-t1-full`:
  57 testes passaram (11,26 s), com permissão adicional para ASGI.
- Ruff check e format --check passaram (8 arquivos Python/TOML).
- validate_plan.py passou (19 Markdown, 7 TOML, 3 contratos JSON).
- git diff --check passou; alterações e arquivos novos examinados. Git avisou
  sobre conversão futura LF/CRLF nos Markdown existentes, sem erro de whitespace.

Limites: execução local Windows; branches macOS/Linux do caminho ainda não
executadas nesses sistemas. Sem avaliação de carga, isolamento de sessões de
produto ou garantias de capacidade. A suíte ASGI completa usa a permissão
adicional já necessária na Fase 1 e mantém o bloqueio de conexões externas.

## Revisão independente e correção P3

O subagente personalizado reviewer foi realmente executado como
`/root/reviewer_t1`, seguindo `.codex/agents/reviewer.toml`, em modo somente
leitura. Parecer: aprovação possível com ressalva P3 não bloqueante; nenhum
achado crítico, P1 ou P2. O teste de sessões distintas não adquiria conexão e
podia passar mesmo se as sessões nunca fossem fechadas. O autor condicionou o
encerramento à correção e autorizou commit local da T1 completa.

Somente os testes de ciclo de vida foram corrigidos; database.py foi mantido.
Agora SELECT 1 efetivamente adquire uma conexão, e o mesmo verificador exige
pool com uma conexão retirada dentro do contexto e zero após sucesso ou exceção.
Dois testes de sensibilidade aplicam esse verificador a um contexto defeituoso,
que apenas cria/yield uma Session sem fechá-la: ambos detectam a conexão vazada
com AssertionError. Referências fortes impedem que o coletor mascare a falha;
finally fecha as sessões simuladas para não contaminar outros testes.
Outro caso executa SQL em duas sessões e comprova conexões físicas distintas,
com retorno das duas ao pool. Não há objetos ORM mapeados/persistidos adequados
nesta fatia, portanto não se introduziu teste de desanexação artificial.

Verificações após a correção:

- `.venv/Scripts/python.exe -m pytest tests/test_database.py --basetemp artifacts/private/pytest-t1-p3`:
  10 testes passaram no sandbox.
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-t1-p3-full`:
  suíte completa executada fora do sandbox com permissão para ASGI; 62 testes passaram.
- Ruff check e format --check passaram (8 arquivos).
- validate_plan.py passou (19 Markdown, 7 TOML, 3 contratos JSON);
  git diff --check passou. Revisão final incluiu os arquivos novos da T1.

Os testes de sensibilidade comprovam a detecção da regressão específica de
sessão sem tratamento transacional/fechamento; não são uma verificação universal
de todo possível defeito de lifecycle. Integração HTTP e falha durante commit
continuam fora da cobertura atual. Sem T2, push ou chamadas pagas.
