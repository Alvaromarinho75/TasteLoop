# Fase 2 — T2: persistência do catálogo

Base: T1 encerrada no commit `fb2df210136eee8044c1b799b8466af4ac45ba90`.
T2 tecnicamente aprovada pelo autor após revisão independente, condicionada à
correção da CLI registrada abaixo; commit local de encerramento autorizado.
Sem push, merge ou chamadas pagas. Nenhuma dependência nova ou alteração à T1.

## Comportamento implementado

- `catalog_schema.py`: tabelas schema_version, catalog_snapshots, restaurants, areas, offers,
  quotes e personas (sete). PK/FKs compostas impedem referências entre snapshots.
- `catalog_store.py`: importação atômica, leitura reconstruída e CLI init/import.
  SQLAlchemy Core usa o engine da T1; cada operação tem transação própria. Nenhum
  efeito de escrita ao importar os módulos; nenhuma integração HTTP nesta tarefa.
- Identidade determinística: SHA-256 do JSON compacto [catalog_version, seed como
  string, reference_at UTC com microssegundos]. Checksum de conteúdo separado,
  usando exatamente JSON UTF-8 indentado e LF final, como o artefato histórico.
  Mesma identidade e conteúdo divergente gera SnapshotConflict; não há update,
  upsert ou delete de snapshots na API de persistência.
- Referências usam snapshot_id mais ID original; cotações incluem oferta/área.
  Cada coleção tem posição original, permitindo preservar ordem. Categorias e
  preferências são arrays JSON, sem interpretação de texto do catálogo.
- Dinheiro/ETAs como INTEGER com checks; limite de representação verificado
  antes do bind. Seed como TEXT decimal para preservar o inteiro arbitrário
  aceito pelas fixtures. Datas UTC como ISO de largura fixa e microssegundos;
  retorno via Pydantic restaura timezone. Nenhum relógio atual é consultado.
- Todo catálogo é revalidado na entrada e reconstruído antes do commit. Reimportar
  valida também o conteúdo já persistido, não só o checksum armazenado. Leituras
  detectam divergência de conteúdo/checksum; estruturas inválidas podem resultar
  em ValidationError. Não há reparo silencioso de dados externos alterados.
- Schema v1: criação transacional somente em banco vazio e versão única 1.
  Versão incompatível, tabelas ausentes/extras ou banco não versionado com tabelas
  são rejeitados. Todas as operações do catálogo verificam a versão; o engine
  genérico da T1 continua disponível para manutenção explícita. Migração futura
  exige tarefa e versão próprias; sem apagar/recriar automaticamente.

Documentação técnica consultada: [constraints/FKs compostas](https://docs.sqlalchemy.org/en/21/core/constraints.html)
e [transações de Engine](https://docs.sqlalchemy.org/en/21/core/connections.html),
SQLAlchemy 2.1 (versão 2.1.8 já travada).

## Verificações

Testes reais em arquivo SQLite temporário privado, com geração local de fixtures:

- Recuperação completa após reabertura, comparando contrato e JSON, contagens
  por coleção e PRAGMA foreign_key_check; timestamps nos extremos suportados e
  microssegundos; seed maior que 64 bits preservada.
- Idempotência, coexistência seed 42/43 com IDs internos repetidos e checksum
  histórico `c88ee5a0e9dc5bc6558f3732b5f23a23953c1c2fb7c3290d839ff52918199b08`.
- Preservação de ordem invertida, Unicode, categorias duplicadas e texto SQL/HTML
  não confiável como dado. Conflito preserva o snapshot anterior.
- Falha injetada na carga de cotações desfaz todas as linhas do novo snapshot,
  preserva outro snapshot e permite nova tentativa. Falha após todos os inserts
  também resulta em zero linhas do catálogo.
- Quatro FKs compostas exercitadas diretamente no banco: pai existente somente
  em outro snapshot é rejeitado com erro FOREIGN KEY, sem depender de unicidade.
- Conteúdo alterado diretamente no banco é rejeitado na leitura e reimportação.
- Schema incompatível preservado; banco desconhecido não adotado; rollback de
  DDL/versão quando a inicialização falha; operações não criam schema implicitamente.
- Overflow inteiro desfaz carga; constraint rejeita dinheiro negativo.
- CLI init/import/reimport e ausência de escrita ao importar módulos.

Resultados medidos com dependências já instaladas, sem resolução/rede:

- `.venv/Scripts/python.exe -m pytest tests/test_catalog_store.py tests/test_database.py --basetemp artifacts/private/pytest-t2-persistence`:
  28 testes passaram no sandbox (14,81 s), antes da adição do último teste de importação sem IO.
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-t2-final`:
  81 testes passaram (17,73 s), incluindo os 19 casos da T2 naquela rodada. Execução fora
  do sandbox autorizada devido à restrição ASGI Windows já observada na Fase 1;
  o teste HTTP mantém o bloqueio de conexões externas.
- `.venv/Scripts/ruff.exe check .`: passou.
- `.venv/Scripts/ruff.exe format --check .`: 11 arquivos passaram.
- `.venv/Scripts/python.exe scripts/validate_plan.py`: passou
  (20 Markdown, 7 TOML, 3 contratos JSON).
- `git diff --check`: passou. Código novo e diff de README/PLANS examinados;
  aviso LF/CRLF do Git nos Markdown existentes, sem erro de whitespace.

Na revisão local do teste de FK, a tentativa inicial atualizava várias cotações
e poderia ser rejeitada por unicidade. Corrigido para alterar uma única PK e
exigir mensagem FOREIGN KEY nos quatro relacionamentos antes da rodada final.
Sem falhas funcionais observadas nessa rodada; revisão delegada realizada depois,
conforme registro abaixo.

## Revisão independente e encerramento

O reviewer foi realmente executado como `/root/reviewer_t2`, seguindo o papel
personalizado, em modo somente leitura. Examinou diretamente diff, código,
testes e requisitos contra a T1. Não encontrou problema bloqueante/importante
demonstrado; apontou duas observações opcionais P3:

1. `init --catalog` aceitava argumento ignorado. Decisão do autor: corrigir.
   A CLI agora rejeita a combinação via argparse, com código 2 e mensagem
   `init does not accept --catalog; use import --catalog FILE`, antes da
   configuração/inicialização do banco. Teste negativo executa o processo real,
   usa arquivo de catálogo inexistente e confirma stderr, stdout vazio e que o
   diretório de armazenamento não foi criado.
2. Banco sem tabelas contendo apenas view legada é aceito. Decisão explícita do
   autor: manter comportamento atual e definição documentada de banco sem
   tabelas. Nenhuma ampliação da validação de schema foi feita.

Correção pequena realizada sem outro subagente. Verificações de encerramento:

- `.venv/Scripts/python.exe -m pytest tests/test_catalog_store.py --basetemp artifacts/private/pytest-t2-cli`:
  20 testes passaram no sandbox (18,73 s).
- Ruff check e format --check passaram (11 arquivos).
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-t2-close`:
  82 testes passaram (19,25 s), fora do sandbox com autorização para ASGI Windows;
  conexões externas mantidas bloqueadas pelo teste.
- validate_plan.py passou (20 Markdown, 7 TOML, 3 contratos JSON).
  Diff final examinado e verificação de whitespace passou antes do commit local.

## Limitações

Execução verificada somente em Windows/Python 3.12.16. Importações/init são
comandos sequenciais de manutenção; não foi medida concorrência/carga e não há
retry automático para conflitos de escrita. O checksum detecta alterações
acidentais, não autentica dados contra alguém que possa alterar banco e checksum.
Validação de versão e conjunto de tabelas não é auditoria completa contra
adulteração manual de DDL mantendo a versão. Não há migrações além da criação v1.
Sem elegibilidade, cálculo de orçamento total, ranking ou isolamento de visitantes;
essas etapas permanecem futuras. Nenhum banco padrão fora do workspace foi criado.
