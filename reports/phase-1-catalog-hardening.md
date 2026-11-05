# Encerramento da Fase 1 — melhorias da revisão

4/11/2026. Parecer independente aprovado pelo autor; melhorias implementadas
sem subagentes, dependências novas, persistência, ranking, push ou merge.

## Mudanças intencionais

- Referência temporal aceita somente entre `0001-01-01T00:10:00Z` e
  `9999-12-31T23:29:59.999999Z`, inclusive. Validação anterior aos deltas evita
  OverflowError e produz ValueError descritivo fora desse intervalo.
- O blueprint exige cinco personas, mas não fixa seus orçamentos. Economia
  passou de 2500 para 3000 centavos, mantendo área, prazo e preferências.
  A seed 42 agora oferece `offer-005` (2900), `offer-017` (2850) e `offer-059`
  (2750 centavos com frete), de três restaurantes. Com 2500, o resultado é vazio.
  O oráculo de filtros existe somente nos testes; não há serviço de elegibilidade.
- A versão passou de `synthetic-v1` para `synthetic-v2`. Preços, IDs, ofertas,
  cotações e demais personas foram preservados. O relatório anterior permanece
  como evidência histórica da v1, não como checksum atual.

## Referência histórica

O teste fixa literalmente seed 42, instante `2026-11-04T18:00:00Z`, versão v2 e
SHA-256 do JSON UTF-8 com indentação de dois espaços e LF final:

`c88ee5a0e9dc5bc6558f3732b5f23a23953c1c2fb7c3290d839ff52918199b08`

Reprodução: comando de exportação do [README](../README.md#reproduzir-o-catálogo-sintético)
seguido de `Get-FileHash`. O teste calcula o hash em memória, sem arquivo.
Não atualizar o esperado automaticamente quando falhar: investigar regressão.
Mudanças intencionais exigem revisão de dados, versão, checksum e documentação.
Schemas tipados aceitam a versão atual; não foi implementada migração da v1.

## Verificações

Com `UV_CACHE_DIR=artifacts/private/uv-cache`, `UV_PYTHON_DOWNLOADS=never` e
uv 0.13.7/Python 3.12.16:

- `uv run --locked --offline pytest tests/test_catalog.py --basetemp artifacts/private/pytest-catalog`:
  51 testes passaram no sandbox (10,88 s).
- `uv run --locked --offline pytest --basetemp artifacts/private/pytest-full`:
  52 testes passaram (7,77 s), fora do sandbox com aprovação para o ASGI.
- `uv run --locked --offline ruff check .`: passou.
- `uv run --locked --offline ruff format --check .`: seis arquivos passaram;
  o comando não alterou arquivos.
- `uv run --locked --offline python scripts/validate_plan.py`: passou
  (18 Markdown, 7 TOML, 3 contratos JSON).
- `git diff --check`: passou; diff examinado antes do commit.
- Testes novos cobrem os dois extremos suportados, um microssegundo fora de
  cada limite, datetime.min/max UTC, as três opções da Economia, o vazio com
  orçamento menor e a referência histórica fixa. Os testes anteriores permanecem.

Limitação mantida: execução verificada em Windows; teste ASGI requer execução
fora do sandbox com aprovação. Nenhuma chamada à API OpenAI foi realizada.

Os critérios técnicos da Fase 1 foram atendidos. Fase 2 não iniciada.
