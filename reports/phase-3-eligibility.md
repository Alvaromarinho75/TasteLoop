# Fase 3 — T2: elegibilidade comum

Data: 5/11/2026. Base local: T1 aprovada/encerrada em
`a2d3994ad82c7180ca3fd12fec9eae8bd0b963a6`, branch
`codex/phase-3-contracts-protocol`, árvore inicialmente limpa. T2 implementada
inicialmente para aprovação do autor. Após revisão independente, o autor aprovou
tecnicamente a T2 condicionada ao P3 de testes e autorizou commit local de
encerramento após correção/verificações. Sem push, merge ou avanço para T3.

## Mudança e decisões técnicas

`src/tasteloop/eligibility.py` separa `eligible_catalog`, núcleo puro sobre dados
do servidor, de `EligibilityService.eligible(token, constraints)`, entrada
autorizada. O núcleo não autentica um perfil arbitrário fornecido por terceiros;
consumidores privados devem usar o serviço autenticado.

`SessionStore.read_catalog_profile` autoriza o token e recupera catálogo e perfil
na mesma transação SQLite, usando `_load` e as validações de checksum/schema
existentes. Nenhum ID-alvo, snapshot ou relógio vem da consulta. A operação não
altera perfil, catálogo ou expiração; a autorização vale no instante dessa leitura.

`Constraints` permite apenas área, orçamento, ETA e exigência vegetariana. Campos
nulos/ausentes herdam perfil, zero de orçamento é preservado, valores explícitos
podem substituir orçamento/ETA só na consulta. Vegetarianismo obrigatório do
perfil não pode ser removido. Área precisa existir no snapshot da sessão.
Preferências de categorias são preservadas no contexto, sem influir na inclusão.

Modelos aninhados são revalidados a partir de valores Python, sem normalização
prévia por JSON. Campos extras, bool/string/float em inteiros, dinheiro/ETA fora
do intervalo e referências inválidas falham. Integridade monetária de todas as
ofertas/cotações é verificada antes de filtrar, inclusive overflow em cotação
de outra área ou oferta indisponível. Falha lança erro; nunca devolve resultado
parcial ou filtro relaxado. Não há tratamento HTTP novo nesta tarefa.

Seleção reutiliza `total_cents`, `fits_budget` e `is_quote_current`. Aplica
disponibilidade, cotação da área, intervalo UTC, total inclusivo com frete, ETA
inclusiva e status `yes` quando obrigatório. Catálogo anterior ao updated_at da
cotação já é rejeitado pelo contrato estrutural de Catalog, em vez de aceitar
snapshot inconsistente. Relógio de sessão real permanece separado da referência
sintética do snapshot.

Resultado: contexto congelado com identidade/checksum do catálogo, versão do
perfil e referência, mais tupla de candidatos congelados com oferta, restaurante,
cotação e total inteiro. Preserva a ordem do catálogo, sem score, agrupamento,
corte em três ou cinco, política A/B ou fallback de ranking. Vazio é tupla vazia.
A futura comparação pode compartilhar o mesmo objeto entre políticas.

## Verificações executadas

Com o ambiente já instalado, sem instalações ou chamadas a provedores:

- `.venv/Scripts/python.exe -m pytest tests/test_eligibility.py --basetemp artifacts/private/pytest-phase3-t2-final -q`:
  68 passaram, sem avisos, em 8,05 s.
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-phase3-t2-full -q`:
  291 passaram, sem avisos, em 64,62 s, incluindo os 223 casos anteriores.
  Execução fora do sandbox com permissão adicional para testes ASGI Windows,
  conforme limitação existente; testes HTTP mantêm bloqueio de rede externa.
- `.venv/Scripts/ruff.exe check --no-cache .` e
  `.venv/Scripts/ruff.exe format --check --no-cache .`: passaram, 21 arquivos.
- `.venv/Scripts/python.exe -B scripts/validate_plan.py`: verificação documental
  passou (26 Markdown, 7 TOML, 3 JSON), sem testar qualidade de recomendação.
- `git diff --check` e inspeção dos arquivos novos e diff: sem erro de whitespace;
  avisos de conversão LF/CRLF do Git não alteram o comportamento.

Primeira execução: 67 passaram com avisos da preparação dos testes (acesso a
model_fields na instância e model_construct com dicionários aninhados). Corrigida
a preparação e adicionado caso de ausência de cotação/permutação; rodada final
acima. Ruff apontou inicialmente uma linha longa, resolvida pela formatação.
Nenhuma falha material de produto foi observada nesta tarefa.

## Cobertura e limites

Os testes incluem 4000/4001 com frete, ETA 35/36, fronteiras UTC de microssegundo,
ausência/cotação de outra área, zero e máximo signed64, overflow e entradas
adulteradas por model_copy. As 27 combinações de dieta do perfil/consulta/status
verificam inclusive `unknown`. O cenário Economia tem oráculo explícito com IDs
005/017/059 e totais 2900/2850/2750, independente do cálculo do serviço.

Uma propriedade Hypothesis executa 50 exemplos com seed do catálogo,
orçamento, ETA e dieta variados: invariantes das ofertas, determinismo e
monotonicidade ao aumentar orçamento/ETA. Permutação preserva membros e segue
a ordem do catálogo. Coleção com mais de cinco e ofertas do mesmo restaurante
confirma ausência de truncamento/agrupamento. Mutação comum de candidatos e
contexto é negada; não é defesa contra código Python malicioso com acesso ao processo.

Integração usa SQLite em arquivo temporário, dois snapshots com IDs internos
iguais, duas sessões/perfis, alteração de um perfil sem afetar o outro, restart,
versão do perfil, expiração exata e revogação. Não existe snapshot padrão na
entrada do serviço que possa substituir o snapshot da sessão.

Sem teste de carga/concorrência ou desempenho de produto, browser, nova API,
ranking, popularidade, personalização, interface, métricas @5 ou avaliação
estatística. Implementação inicial sem delegação; revisão independente posterior
descrita abaixo, sem atribuir ao reviewer os testes completos do coordenador.
Futura camada de recomendação deve revalidar autorização/fatos ao concluir seu
próprio fluxo; um resultado em memória não é credencial durável.

Preservados schema v2, fixtures/checksums históricos, contratos JSON futuros e
dependências. R$ 0 adicionais; nenhuma chave, API paga ou serviço obrigatório.

## Revisão independente e P3

Reviewer realmente executado, por solicitação do autor, como
`/root/reviewer_phase3_t2`, somente leitura. Leu diff contra T1, arquivos novos,
contratos, protocolo e componentes afetados da Fase 2. Parecer favorável com uma
ressalva P3 de cobertura, sem defeito funcional P0/P1/P2 demonstrado.

Sondagens próprias com Python -B e SQLite em memória verificaram dois snapshots
com IDs internos coincidentes, autorização por token, dez SELECTs na mesma
conexão/transação, preservação das tabelas, revogação e expiração exata.
Mutações em memória de disponibilidade, orçamento, ETA exclusiva, dieta,
precedência vegetariana, truncamento, fronteiras updated_at/valid_until e soma
sem rejeição de overflow foram detectadas pelos testes exercitados.

P3 em `tests/test_eligibility.py`, antigo teste de overrides nas linhas 130–142:
não exigia efeito/contexto de override válido de área/ETA. Mutantes que ignoravam
ETA ou somente área válida sobreviveram a 114 casos diretos (66 determinísticos
e 48 combinações do corpo da propriedade, sem executor Hypothesis). O código
original aplicava ambos corretamente. Reviewer não executou pytest completo,
disco/restart, HTTP ou carga/concorrência; não alterou arquivos.

## Correção P3 autorizada e encerramento

Adicionados somente três testes pertinentes, sem alterar produção:

- `test_eta_override_expands_eligibility_at_exact_boundary`: perfil ETA35 e
  oferta ETA36; contexto35/IDs vazios antes, contexto36/ID `offer-001` depois.
- `test_eta_override_restricts_eligibility`: oferta ETA35 elegível com perfil35;
  override34 resulta em contexto34 e IDs vazios.
- `test_area_override_selects_exclusive_north_quote`: uma única cotação, norte;
  perfil central produz contexto central/IDs vazios; override norte produz
  contexto norte/ID `offer-001` e cotação norte.

Cada teste verifica contexto e IDs exatos antes/depois, sem apenas contagem ou
monotonicidade; confirma também que o perfil original permanece intacto.

Coordenador executou os três corpos diretamente com Python -B: baseline passou.
Em cópias em memória de `inspect.getsource(eligible_catalog)`, compiladas com
globais originais, substituiu o laço de overrides para remover max_eta_minutes:
os dois testes ETA falharam por AssertionError. Outro mutante aplicava área
somente quando inválida, ignorando área válida: o teste norte falhou por
AssertionError. Restauração em memória seguida de nova baseline passou.
Nenhum arquivo de produção foi temporariamente modificado.

SHA-256 de produção iguais antes/depois da sondagem e preservados na correção:

- eligibility.py: `88d647ac016267c4f47ab5f042b5539fae90729a3e612232a3958bdda6cd72d3`.
- sessions.py: `8f0ff9b1e4c18ff72008f094e76b9bdcf2528c34f4661fcd95d552ece3d9d97f`.

Verificações pós-correção do coordenador:

- `.venv/Scripts/python.exe -m pytest tests/test_eligibility.py -k 'eta_override or area_override' --basetemp artifacts/private/pytest-phase3-t2-p3-targeted -q`:
  3 passaram, 68 desmarcados, em 6,85 s.
- `.venv/Scripts/python.exe -m pytest tests/test_eligibility.py --basetemp artifacts/private/pytest-phase3-t2-p3-eligibility -q`:
  71 passaram, sem avisos, em 6,88 s.
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-phase3-t2-p3-full -q`:
  294 passaram, sem avisos, em 80,41 s. Rodada fora do sandbox autorizada para
  ASGI Windows, sem chamadas pagas; bloqueio externo mantido nos testes HTTP.
- Ruff check e format --check passaram (21 arquivos); validate_plan passou
  (26 Markdown, 7 TOML, 3 JSON); diff --check passou. Diff final e arquivos novos
  inspecionados, sem credenciais ou arquivos indevidos identificados.

P3 corrigido no escopo demonstrado, implementação preservada, sem novo defeito
funcional encontrado. Sem novo subagente na correção. Permanecem os limites
de carga/concorrência, ausência de nova API/browser/ranking e autorização no
instante da leitura. Evidência de mutações específicas não é prova universal.

T2 encerrada sob a aprovação técnica condicionada do autor, com P3 corrigido e
verificações concluídas. Commit local autorizado, sem push, merge ou T3;
orçamento permanente R$ 0 preservado.
