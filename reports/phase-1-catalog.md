# Catálogo sintético — Fase 1, tarefa 2

Execução em 4/11/2026 sobre a fundação `92584bf`, na branch
`codex/phase-1-foundation`. Sem dependências novas, alteração do lock, banco,
LLM, endpoints de catálogo, ranking, push ou merge.

## Dados e reprodução

Gerador: `tasteloop.fixtures.generate_catalog`, seed 42, referência fixa
`2026-11-04T18:00:00Z`, versão `synthetic-v1`. Foram gerados e validados
30 restaurantes, 60 ofertas, 90 cotações, cinco personas e duas áreas fictícias.

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'artifacts/private/uv-cache'
$env:UV_PYTHON_DOWNLOADS = 'never'
uv run --locked --offline python -m tasteloop.fixtures --seed 42 --output artifacts/private/catalog-seed-42.json
Get-FileHash artifacts/private/catalog-seed-42.json -Algorithm SHA256
```

SHA-256 observado do JSON exportado (UTF-8, indentação de 2 espaços e LF final):
`bf45b45894b7b593ddd497f40108143dd522f7ef7c29c36a1eaf95dd7c70cccf`.
O arquivo gerado é ignorado pelo Git. Os detalhes dos cenários e personas estão
no [README](../README.md#reproduzir-o-catálogo-sintético).

## Verificações

- `uv run --locked --offline pytest tests/test_catalog.py --basetemp artifacts/private/pytest-catalog`:
  43 testes passaram no sandbox em 13,28 s, incluindo exportação CLI.
- `uv run --locked --offline pytest --basetemp artifacts/private/pytest-full`:
  44 testes passaram em 10,81 s, incluindo o teste ASGI da fundação. Executado
  fora do sandbox com aprovação, devido à limitação de loopback já observada.
- Hypothesis explorou 20 combinações de seed e instante UTC: igualdade exata
  de serialização, roundtrip JSON e coerência temporal. Testes independentes
  também conferem a preservação do estado do PRNG global.
- Casos parametrizados rejeitam dinheiro coercível/negativo, disponibilidade
  inválida, ETA inválido, timezone incorreto, intervalos temporais inválidos,
  duplicatas, referências inexistentes e campos ausentes/extras.
- Exportação CLI executada em dois processos: arquivos idênticos byte a byte,
  com validação do JSON resultante e sem CRLF.
- `uv run --locked --offline ruff check .`: passou.
- `uv run --locked --offline ruff format --check .`: seis arquivos passaram na
  verificação de formatação, sem alterações feitas por esse comando.
- `uv run --locked --offline python scripts/validate_plan.py`: passou, com
  17 Markdown, 7 TOML e 3 contratos JSON conferidos.
- `git diff --check`: passou. Diff revisado antes do commit local.

Os contratos usam validação de campos e do catálogo conforme a documentação
oficial de [validadores Pydantic](https://docs.pydantic.dev/latest/concepts/validators/)
e [datetimes](https://docs.pydantic.dev/latest/api/standard_library_types/#datetimes).

## Falhas observadas e limites

- Primeira execução do catálogo: 42 testes passaram e o teste CLI falhou no
  setup, por indisponibilidade do diretório temporário padrão do sandbox.
  Os comandos passaram a direcionar temporários para `artifacts/private/`.
- Ruff detectou dois problemas de imports nos testes; corrigidos antes da
  verificação final. A formatação foi aplicada nos arquivos novos com
  `ruff format`; `ruff format --check` apenas verifica o estado final.
- Reprodutibilidade verificada em Python 3.12.16/Windows com dependências
  travadas; não executada em outro sistema operacional ou versão Python.
- Dados sintéticos não representam restaurantes, usuários ou disponibilidade
  reais. A condição vegetariana não oferece garantia alimentar.
- A validação é estrutural: preserva cotações vencidas e ofertas indisponíveis.
  Não implementa orçamento, elegibilidade, persistência ou isolamento de sessão.
- As configurações do Codex continuam parcialmente verificadas: execução do
  researcher e conexão MCP confirmadas pelo autor; modelos/esforços efetivos
  e os outros três subagentes não foram verificados.

Próximo marco proposto: Fase 2, persistência dos contratos de domínio e isolamento
de sessão. Iniciar somente após revisão desta entrega.
