# Desenvolvimento local do TasteLoop

Para experimentar a aplicação, use o [bloco de início no Windows](../README.md#iniciar-a-demo-no-windows).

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

### Verificar um bloco de desenvolvimento

Na raiz do checkout, o mesmo comando serve ao desenvolvedor e ao Codex. O modo
`quick` exige pelo menos um arquivo ou ID de teste. O modo `full` roda Ruff,
formatação, validação do planejamento, diferenças Git e a suíte habitual.

```powershell
python scripts/check.py quick tests/test_conversation_intent.py
python scripts/check.py full
```

Para um bloco de interface, use a suíte completa com o Firefox instalado e a
checagem de sintaxe dos arquivos JS locais (requer Node no PATH).

```powershell
$env:TASTELOOP_TEST_FIREFOX = 'C:\Program Files\Mozilla Firefox\firefox.exe'
python scripts/check.py ui
```

O verificador usa uv com lock e cache privado offline, cria temporários próprios
por execução e limita as operações de rede do Python de testes a loopback.
`full` deixa o teste opcional de navegador desativado. Saída 0 indica aprovação
do modo escolhido, 1 indica falha de uma verificação e 2 indica erro de uso ou
pré-requisito indisponível. Se o asyncio travar na sondagem do Windows, o modo
completo termina como bloqueado. Rode o mesmo comando em um PowerShell local
com loopback disponível quando isso ocorrer.

Para diagnosticar etapas individualmente:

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

`GET /health` retorna `{"status":"ok"}`. O serviço expõe os endpoints de
sessão, `POST /api/recommendations`, `POST /api/conversations` e
`POST /api/feedback`. Siga o [roteiro da demo](../README.md#experimente-a-demo) após iniciar
o servidor. **Reiniciar conversa** limpa a conversa e mantém a sessão do
formulário. Após aplicar feedback, reinicie a conversa aberta para usar a
nova versão do perfil. Se o envio do feedback falhar, tente o mesmo botão
para reutilizar o ID do evento.

Bancos existentes no schema v1 ou v2 precisam de migração explícita.
Pare o servidor, preserve uma cópia do SQLite e execute
`uv run --locked --offline python -m tasteloop.catalog_store migrate` com
`TASTELOOP_DB_PATH` apontando para esse banco. O schema v3 adiciona as
tabelas de exposição e feedback. Bancos novos já começam no v3.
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
estruturalmente válidos, preservados como casos de borda para os filtros.

Casos explícitos: `offer-001` soma 4000 centavos com frete e tem ETA de 35 min;
`offer-002` soma 4001 com ETA de 36 min e não atende o centro; `offer-003` está
indisponível; `offer-004` tem cotação vencida; `offer-005` tem vegetarianismo
`unknown`; `offer-006` vence exatamente no instante de referência. Há ofertas
disponíveis com cotações válidas em cada estado `yes`, `no` e `unknown`.
Neste comando de exportação, são gerados apenas os dados do catálogo.

Resultados e checksum em [reports/phase-1-catalog.md](../reports/phase-1-catalog.md).

Na revisão, Economia passou intencionalmente de 2500 para 3000 centavos:
o cenário padrão oferece três opções de restaurantes distintos; restringir o
orçamento a 2500 preserva o caso vazio. O blueprint não fixa esse orçamento.
Preços, IDs e cotações foram preservados. Essa mudança de fixture e sua versão
geram um novo checksum, registrado em
[reports/phase-1-catalog-hardening.md](../reports/phase-1-catalog-hardening.md).
O teste histórico fixa seed, instante, versão e SHA-256 do JSON exportado.
Se ele falhar, investigar como regressão; mudanças intencionais exigem revisão,
nova versão do catálogo e atualização explícita do checksum e das evidências.

## API, banco e marcos anteriores

- [Arquitetura e contratos da aplicação](02-architecture.md).
- [Banco e persistência do catálogo](../reports/phase-2-integration-audit.md).
- [API de sessões, segurança e verificação](../reports/phase-2-session-http.md).
- [API de recomendações e provisionamento](../reports/phase-3-recommendation-http.md).
- [Formulário A/B, testes e limites](../reports/phase-3-minimal-form.md).
