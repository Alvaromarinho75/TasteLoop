# Fundação Python — Fase 1, tarefa 1

Execução em 4/11/2026, Windows, branch `codex/phase-1-foundation`, criada de
`codex/blueprint` após confirmar árvore limpa. Sem push ou chamadas OpenAI.

## Ambiente e dependências observados

Python 3.12.16, uv 0.13.7, SQLite 3.53.1 (biblioteca do Python).
Pacote local instalado em modo editável na `.venv`; Python 3.14 global preservado.
Backend de build resolvido e fixado: Hatchling 1.33.0.

| Dependência direta | Versão instalada |
| --- | --- |
| FastAPI | 0.162.0 |
| Jinja2 | 3.1.6 |
| NumPy | 2.5.4 |
| OpenAI SDK | 3.45.0 |
| Pydantic | 2.14.2 |
| scikit-learn | 1.9.1 |
| SQLAlchemy | 2.1.8 |
| Uvicorn | 0.54.0 |
| HTTPX (dev) | 0.28.1 |
| Hypothesis (dev) | 6.170.14 |
| pytest (dev) | 9.2.0 |
| Ruff (dev) | 0.17.3 |

O uv resolveu 44 entradas no lock e instalou 43 pacotes neste Windows, incluindo
o pacote local. Versões transitivas, hashes e marcadores estão em `uv.lock`.
Hatchling é dependência de build isolado, fixada no `pyproject.toml`.

## Comandos e resultados

Todos os comandos uv usaram `UV_CACHE_DIR` apontando para
`artifacts/private/uv-cache` e `UV_PYTHON_DOWNLOADS=never`. Como uv não estava no
PATH, foi chamado pelo caminho em `AppData/Local/Microsoft/WinGet/Links/uv.exe`.

- `uv lock --python C:\Users\alvar\.local\bin\python3.12.exe`: 44 entradas
  resolvidas, após aprovação de acesso externo ao PyPI.
- `uv sync --locked --python C:\Users\alvar\.local\bin\python3.12.exe`:
  43 pacotes instalados na nova `.venv`, com aprovação para download.
- `uv sync --locked --offline`: ambiente sincronizado sem rede, incluindo
  rebuild editável após fixar a versão do backend.
- `uv run --locked --offline pytest`: 1 teste passou, em 3,62 s, fora do sandbox
  com aprovação. Inicialização/lifespan e GET `/health` via TestClient, sem chave
  OpenAI e com conexões externas bloqueadas pelo teste.
- `uv run --locked --offline ruff check .`: passou para código em `src/` e `tests/`.
- `uv run --locked --offline ruff format --check .`: três arquivos passaram na
  verificação de formatação; esse comando não alterou os arquivos.
- `uv run --locked --offline python scripts/validate_plan.py`: passou; links,
  configurações planejadas e contratos JSON conferidos.
- Python da `.venv`: imports de todas as dependências de runtime passaram;
  `SELECT 1` com SQLAlchemy/SQLite em memória retornou `1`.
- `git diff --check`: passou.

## Problemas e limites

- Escrita no índice Git e acesso ao PyPI precisaram de permissão adicional.
- Bloquear todos os sockets impediu o `socketpair()` interno do asyncio no
  Windows; o teste foi corrigido para permitir loopback.
- TestClient ficou bloqueado dentro do sandbox inclusive sem essa proteção;
  fora dele o teste corrigido passou. As demais verificações offline passaram
  dentro do sandbox. Offline descreve ausência de acesso externo, não isolamento.
- Hardlinks indisponíveis em um rebuild: uv usou cópia e concluiu a instalação.
- Reprodutibilidade validada neste Windows/Python, com resync a partir do cache.
  Não foi feita instalação independente em outro sistema operacional.
- Hypothesis está instalado para próximas invariantes; ainda não há domínio
  implementado que justifique testes de propriedades. SDK instalado não implica
  API, modelo ou aceitação de schemas verificados.
- Catálogo, persistência de domínio, ranking, feedback, agente e interface
  permanecem pendentes. Docker e CI ficam para fatias posteriores.

Próxima fatia proposta, após revisão: modelos de catálogo e fixtures sintéticas
com IDs estáveis, dinheiro em centavos, referência temporal fixa e validação de
referências/cotações, sem LLM ou dados pessoais.
