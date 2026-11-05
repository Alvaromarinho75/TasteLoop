# Fase 2 — T3: dinheiro e cotações

5/11/2026. Base: T2 encerrada e publicada no commit
`0418567af00eed7f7c41e040bca02b9530f7b899`. T3 aprovada pelo autor condicionada
à correção dos dois P3; correções e commit local de encerramento autorizados.
Sem novas dependências, push, merge ou chamadas pagas. Implementação inicial sem
subagentes; revisão independente executada posteriormente conforme pedido do autor.

## Funções e decisões

`src/tasteloop/pricing.py` contém funções puras, sem IO ou estado global mutável:

- `validate_cents`: aceita somente type(value) is int, de zero a 2**63-1.
  TypeError para tipos inválidos (incluindo bool); ValueError para negativo ou
  valor fora da representação inteira SQLite. Não converte nem arredonda.
- `total_cents`: valida preço e taxa individualmente, soma com inteiros Python
  e valida o resultado antes de retorná-lo. Nenhum overflow vira float ou wrap.
- `fits_budget`: valida total e orçamento; compara com limite inclusivo <=.
  None não significa orçamento ilimitado nesta função; deve ser resolvido por
  um futuro contrato/serviço antes de chamar a regra.
- `is_quote_current`: valida o tipo DeliveryQuote e os três instantes (updated_at,
  valid_until, at) como datetimes UTC; rejeita intervalo vazio/invertido e usa
  updated_at <= at < valid_until. Datas não UTC são rejeitadas, como nos contratos
  existentes, sem conversão silenciosa. Não há dependência do relógio atual.

As verificações da soma são mais restritas que o tipo Pydantic Cents básico da
Fase 1 (sem teto), mas seguem o limite já exigido pela persistência. Os contratos
e o schema existentes não foram alterados. A persistência continua rejeitando
valores que não cabem em SQLite; seu checksum histórico permanece fixo.

As funções recebem valores escalares/uma cotação, não determinam identidade ou
relacionamentos entre recursos. A seleção de oferta/cotação da mesma área e
snapshot caberá ao serviço que as consumir. A cotação temporalmente válida pode
continuar inelegível por outros filtros futuros. Não há ranking, API de
recomendações, sessões, perfis ou agente nesta fatia.

## Verificações

`tests/test_pricing.py` cobre:

- Preço 3500 + entrega 500 = 4000 e entrega 501 = 4001, em orçamentos inclusivos
  4000 e 4001. Zero, valor máximo e soma acima de 2**53 recuperada exatamente.
- Tipos inválidos e valores fora do intervalo em todas as posições de entrada;
  propriedade Hypothesis gera somas com operandos válidos que excedem o máximo.
- Instantes um microssegundo antes/depois dos limites e igualdade exata;
  rejeição de datetime naive, offset -03:00 e tipos inválidos; intervalos
  inválidos mesmo via model_copy sem validação; ausência de mutação da cotação.
- Três snapshots persistidos/reabertos: extremos suportados de anos 1/9999 e
  referência com microssegundos. Contrato/JSON, UTC e timestamps preservados;
  regras executadas sobre os valores recuperados, inclusive cotações expiradas
  e a que vence exatamente na referência do snapshot.

Com dependências já instaladas e sem resolução de rede:

- `.venv/Scripts/python.exe -m pytest tests/test_pricing.py --basetemp artifacts/private/pytest-t3`:
  37 testes passaram no sandbox (6,06 s).
- `.venv/Scripts/ruff.exe check .`: passou.
- `.venv/Scripts/ruff.exe format --check .`: 13 arquivos passaram.

- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-t3-full`:
  119 testes passaram (24,26 s), fora do sandbox com autorização para ASGI;
  todos os testes históricos da persistência/catálogo continuaram passando.
- `.venv/Scripts/python.exe scripts/validate_plan.py`: passou
  (21 Markdown, 7 TOML, 3 contratos JSON).
- `git diff --check`: passou. Diff de README/PLANS e arquivos novos examinados;
  checks de whitespace dos dois Python novos também não apontaram erros.
  Git avisou sobre conversão futura LF/CRLF, sem alteração de configuração.

## Limites

Execução local Windows/Python 3.12.16. Sem benchmark ou garantias universais de
correção. Testes são offline; teste ASGI da
suíte completa exige execução autorizada fora do sandbox neste ambiente, com
conexões externas bloqueadas pelo teste. Não houve mudança de snapshot, migração
ou atualização automática de referência temporal. T4 não iniciada.

## Revisão independente e correções P3

O subagente personalizado reviewer foi realmente executado como
`/root/reviewer_t3`, em modo somente leitura contra o commit final da T2.
Não demonstrou defeito funcional bloqueante/importante; identificou duas
fragilidades P3 de cobertura. O autor aprovou a implementação condicionada às
duas correções, sem nova delegação. Somente os testes e a documentação foram
alterados nessa correção; pricing.py permanece como implementado inicialmente.

1. Os testes monetários importavam MAX_CENTS e acompanhavam alterações erradas
   da constante. Agora o oráculo SIGNED64_MAX é o literal 9223372036854775807,
   independente da implementação. Teste explícito fixa a constante nesse valor;
   casos aceitam 2**63-1 como preço/taxa/orçamento/resultado e rejeitam 2**63
   em todas as entradas monetárias. Dois casos determinísticos verificam soma
   de operandos válidos resultando em 2**63; a propriedade de overflow também
   usa o limite independente.
2. Os casos naive/string nos campos da cotação podiam falhar pela própria
   comparação Python, sem comprovar validação UTC. Quatro novos casos usam
   model_copy e astimezone com offsets -03:00/+03:00 em updated_at/valid_until,
   preservando o instante. Exigem ValueError com mensagem de validação UTC.

Evidência de sensibilidade: sondagem `python -B` sem escrita alterou somente em
memória MAX_CENTS para 2**64-1 antes de carregar test_pricing.py via runpy. O teste
da constante, o caso de entrada 2**63 e os dois casos de soma detectaram a
regressão. Outra mutação recompilou is_quote_current em memória removendo apenas
_utc dos dois campos da cotação, mantendo a validação de at. Os quatro novos
casos UTC detectaram essa regressão. O processo terminou com oito verificações
de detecção bem-sucedidas; nenhuma alteração de código foi gravada no disco.
Isso comprova sensibilidade às regressões específicas, não análise exaustiva.

Verificações após as correções:

- `.venv/Scripts/python.exe -m pytest tests/test_pricing.py --basetemp artifacts/private/pytest-t3-p3`:
  45 testes passaram no sandbox (8,69 s).
- Ruff check e format --check passaram (13 arquivos).
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-t3-close`:
  127 testes passaram (39,73 s), fora do sandbox com autorização para ASGI;
  conexões externas mantidas bloqueadas pelo teste.
- validate_plan.py passou (21 Markdown, 7 TOML, 3 contratos JSON).
  Diff final examinado e check de whitespace passou antes do commit local.
