# TasteLoop

**“Até 30, no Norte”** pode significar até R$ 30 ou até 30 minutos.
O TasteLoop guarda o Norte e pergunta o que “30” quer dizer. Se a pessoa
responde **“30 min”**, a busca usa esse prazo e mantém os **R$ 50 com frete**
do perfil Rapidez. Com os mesmos filtros, um **Gostei** na refeição 51 faz
essa oferta subir do terceiro para o segundo lugar na próxima lista personalizada.

Construí esta demo para explorar como uma busca de refeições pode lidar com
pedidos incompletos, respeitar os filtros e incorporar feedback. O catálogo é
fictício e a aplicação roda localmente, com **R$ 0 de custo adicional**.

[Experimentar no Windows](#iniciar-a-demo-no-windows) ·
[Como usei o Codex](#como-usei-o-codex) ·
[Resultados da avaliação](#o-que-a-avaliação-mostrou)

## Da conversa à lista

O formulário tem duas opções de ranking. **A** ordena por popularidade e
**B** usa as preferências do perfil. **C** é a conversa. Escolhi reservar o
ranking para o mesmo recomendador de B e usar a conversa para chegar aos
filtros da busca. Pedir esclarecimento evita transformar um número ambíguo
em um filtro errado. Assim, dá para comparar a interpretação de C com os
filtros preenchidos diretamente em B e investigar divergências sem trocar de
recomendador. O catálogo e a versão do perfil também ficam iguais na comparação.
[Protocolo da conversa](docs/09-phase-4-protocol.md) ·
[Serviço de conversa](src/tasteloop/conversations.py) ·
[Testes HTTP](tests/test_conversation_http.py)

## Como usei o Codex

Defini as regras da conversa, pedi que o feedback tivesse efeito uma única vez
e congelei os critérios de avaliação antes de rodar o conjunto reservado.
O Codex implementou o fluxo, escreveu testes e corrigiu achados de um revisor
independente. A conversa executada pela demo usa regras determinísticas em
Python, offline e sem chamadas a APIs de IA.

Na revisão do 6A, apareceu um problema: se B e C omitissem a mesma oferta
elegível, a comparação entre eles poderia passar. O Codex corrigiu o
verificador para calcular, a partir do catálogo e dos filtros, quais ofertas
deveriam ser elegíveis. Uma omissão compartilhada passou a reprovar o caso.
[Relato de desenvolvimento e evidências](AI_WORKFLOW.md) ·
[Verificador](src/tasteloop/conversation_evaluation.py) ·
[Testes de avaliação](tests/test_evaluation.py) · [Índice de prompts](prompts/README.md)

## O que a avaliação mostrou

### Ranking na base UCI · A × B

| Métrica | A · Popularidade | B · Personalização |
| --- | ---: | ---: |
| Cobertura do catálogo candidato | 12/130 | 69/130 |
| NDCG@5 (100 usuários) | 0,114 | 0,061 |
| Recall@5 (60 usuários) | 0,200 | 0,081 |
| Diversidade de cozinhas no top 5 | 0,860 | 0,470 |

A cobertura conta quantos restaurantes diferentes apareceram somando as
recomendações de todos os usuários. A diversidade mede a variedade de
cozinhas dentro de cada lista. B distribuiu as recomendações por mais
restaurantes no conjunto de usuários e produziu listas individuais menos
variadas. A se saiu melhor em ordenar e recuperar restaurantes bem
avaliados nas notas de teste. Mais de 93% das posições de ambas as políticas
ficaram sem nota de teste, o que limita a leitura desses resultados.

### Conversa no catálogo sintético · B × C

Os 20 cenários reservados verificaram esclarecimentos, recusas e erros esperados,
além de recomendações. Os 19 casos aplicáveis passaram, com **25/25 turnos
corretos**. O caso de orçamento de tokens ficou fora do modo offline.
Nos **14 turnos previstos para comparar recomendações**, incluindo três
listas vazias, C e B coincidiram nos filtros efetivos, no conjunto elegível,
no ranking e na lista exibida. Esse é o resultado para os cenários testados
com a gramática offline e o catálogo sintético.
[Relatório do 6B com método, resultados e reprodução](reports/phase-6-evaluation.md) ·
[Protocolo congelado](docs/10-evaluation-protocol.md)

## Experimente a demo

Selecione **Rapidez ficticia** e clique em **Iniciar sessão**:

1. Em **Conversa offline por regras**, envie “Até 30, no Norte” e responda
   “30 min” ao esclarecimento. Confira as refeições **05, 20 e 51**.
2. Abra o formulário A/B. Selecione **Norte**, prazo **30** e
   **Comparar A e B**, com orçamento em branco. Clique em **Consultar ofertas**.
   B repete as três ofertas na mesma ordem.
3. Em uma sessão nova, refaça a busca do passo 2. Clique em **Gostei** na
   **Refeicao individual ficticia 51**, em **B · 3º lugar**. O recibo mostra
   **Peso por categoria: +1**. Use **Consultar novamente** no recibo. A lista
   B passa a mostrar **05, 51 e 22** e a ordem de A permanece igual.

Na Fase 7, a suíte no Windows teve **549 testes aprovados**, incluindo
Firefox desktop e viewport móvel emulada de **390 × 844 px CSS**.
Minha reprodução pessoal seguindo este README segue pendente.

### Iniciar a demo no Windows

Use Python 3.12.16, uv 0.13.7 no PATH e Firefox em um PowerShell novo.
Se estiver começando em uma pasta sem checkout, clone a branch privada:

```powershell
git clone --branch codex/demo-checkpoint --single-branch https://github.com/Alvaromarinho75/TasteLoop.git TasteLoop-demo
if ($LASTEXITCODE -ne 0) { throw 'Falha ao clonar a branch privada' }
Set-Location -LiteralPath .\TasteLoop-demo -ErrorAction Stop
```

A primeira sincronização precisa de acesso ao PyPI. Depois dela, o
servidor e o catálogo funcionam offline. Na raiz do checkout, com a porta
8000 livre, copie o bloco inteiro.

```powershell
$env:UV_PYTHON_DOWNLOADS = 'never'
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'artifacts/private/uv-cache'
uv sync --locked
if ($LASTEXITCODE -ne 0) { throw 'Falha ao preparar o ambiente' }

$demo = Join-Path ([IO.Path]::GetTempPath()) ('TasteLoop-demo-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $demo -ErrorAction Stop | Out-Null
$catalogo = Join-Path $demo 'catalog.json'
$env:TASTELOOP_DB_PATH = Join-Path $demo 'demo.sqlite3'
$env:TASTELOOP_ORIGIN = 'http://127.0.0.1:8000'
$env:TASTELOOP_ALLOW_INSECURE_LOCALHOST = 'true'
Remove-Item Env:TASTELOOP_POPULARITY_DIR -ErrorAction SilentlyContinue
uv run --locked --offline python -m tasteloop.catalog_store init
if ($LASTEXITCODE -ne 0) { throw 'Falha ao iniciar o banco de ensaio' }
uv run --locked --offline python -m tasteloop.fixtures --seed 42 --output $catalogo
if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar o catálogo' }
$env:TASTELOOP_CATALOG_SNAPSHOT = uv run --locked --offline python -m tasteloop.catalog_store import --catalog $catalogo
if ($LASTEXITCODE -ne 0) { throw 'Falha ao importar o catálogo' }
$env:TASTELOOP_CSRF_SECRET = uv run --locked --offline python -c "import secrets; print(secrets.token_hex(32))"
if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar o segredo de ensaio' }
uv run --locked --offline uvicorn tasteloop.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Quando o Uvicorn iniciar, abra `http://127.0.0.1:8000/` em uma janela
privativa e siga [Experimente a demo](#experimente-a-demo). Para reiniciar
só a sessão, feche todas as janelas privativas, abra outra e escolha o
perfil novamente. As janelas privativas abertas compartilham os cookies.
Para reiniciar também o banco, pare o servidor com **Ctrl+C** e execute
o bloco de novo. Cada execução usa um diretório temporário exclusivo e
preserva o banco atual. Ao terminar, feche o PowerShell de ensaio.

## Planta de engenharia

| Se você quer entender… | Onde encontrar |
| --- | --- |
| Por que escolhi o TasteLoop | [Auditoria e comparação com OrderOps](docs/01-audit-decision.md) |
| Como catálogo, sessão, ranking e conversa se conectam | [Arquitetura e contratos](docs/02-architecture.md) |
| O que foi entregue e o que falta confirmar | [Plano e histórico](PLANS.md) · [Roadmap e critérios](docs/03-roadmap-evaluation.md) |
| Como conduzi o trabalho com o Codex | [Relato com exemplos](AI_WORKFLOW.md) · [Fluxo de desenvolvimento](docs/04-codex-workflow.md) · [Índice de prompts](prompts/README.md) |
| Como rodar os testes, preparar o catálogo ou diagnosticar a API | [Guia de desenvolvimento local](docs/12-local-development.md) |
| O que pode ser mostrado no portfólio | [Evidências e apresentação escrita](docs/06-portfolio-evidence.md) |
| Quais são os limites de custo e chamadas | [Tokens e orçamento](docs/05-token-budget.md) |
| Como os experimentos foram definidos e executados | [Protocolo](docs/10-evaluation-protocol.md) · [Relatório do 6B](reports/phase-6-evaluation.md) |

## Reproduzir o catálogo sintético

O [guia local](docs/12-local-development.md#reproduzir-o-catálogo-sintético)
tem o comando de exportação da seed 42 e a verificação do checksum.

## Fase 3 — T6: formulário local

Para reproduzir o formulário, use o [início no Windows](#iniciar-a-demo-no-windows)
e os [testes e evidências do formulário](reports/phase-3-minimal-form.md).
