# TasteLoop

**Recomendações de refeições com contexto, evidências e feedback.**

Projeto de portfólio no início da Fase 1. A planta e a fundação Python estão prontas; recomendações e experimentos ainda serão construídos. Não há métricas de produto obtidas nesta etapa.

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
uv run --locked --offline pytest
uv run --locked --offline ruff check .
uv run --locked --offline ruff format --check .
uv run --locked --offline python scripts/validate_plan.py
git diff --check
```

Para iniciar somente o serviço local mínimo:

```powershell
uv run --locked --offline uvicorn tasteloop.main:app --host 127.0.0.1 --port 8000
```

`GET /health` retorna `{"status":"ok"}`. O serviço ainda não possui catálogo,
banco de domínio, agente ou interface. O teste usa o cliente ASGI em memória e
bloqueia conexões externas durante a inicialização e a requisição. Conexões de
loopback são permitidas para o funcionamento interno do asyncio no Windows.

Fluxo conferido nas documentações oficiais de
[lock e sync do uv](https://docs.astral.sh/uv/concepts/projects/sync/),
[variáveis de ambiente do uv](https://docs.astral.sh/uv/reference/environment/) e
[testes do FastAPI](https://fastapi.tiangolo.com/tutorial/testing/).

## Próxima entrega

Catálogo sintético determinístico e contratos de dados, com validação de IDs,
preços em centavos e cotações. Essa próxima fatia depende da revisão da fundação;
a Fase 1 só estará concluída com fixtures determinísticas e validação dos dados.
