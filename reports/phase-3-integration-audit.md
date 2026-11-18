# Fase 3 — T7 · Auditoria final integrada

Aprovada oficialmente pelo autor em 18/11/2026, com conclusão técnica da Fase 3.
Veredito consolidado **APROVAR**. Nenhum novo achado P0–P3 ou correção bloqueante
identificado no ciclo de auditoria. As limitações abaixo foram aceitas pelo autor.
A Fase 4 permanece não iniciada.

## Baseline e fontes

Baseline auditado e publicado `164a6c267f020bb267e5d1476d68d556a64f6d55`, na branch
`codex/phase-3-contracts-protocol`. HEAD e a referência local de origin apontavam
para esse SHA, com árvore limpa no início e no fim da auditoria.

Foram examinados AGENTS.md, PROJECT_SPEC.md, PLANS.md, o
[protocolo v1](../docs/08-phase-3-protocol.md), os contratos em `contracts/`,
implementação, testes e os relatórios de
[T2](phase-3-eligibility.md), [T3](phase-3-popularity.md),
[T4](phase-3-personalization.md), [T5](phase-3-recommendation-http.md) e
[T6](phase-3-minimal-form.md). Os JSON das ferramentas futuras continuam separados
do contrato HTTP executável de recomendações.

O primeiro ciclo da T7 foi somente leitura, sem alterações em código, testes
ou documentação. O encerramento autorizado acrescenta apenas documentação e
um commit local. Não houve instalação, chamada paga, benchmark ou gasto adicional.

## Pareceres independentes executados na T7

| Revisor | Escopo e evidência própria | Parecer |
| --- | --- | --- |
| reviewer | Persistência, snapshots, dinheiro, elegibilidade, sessões, HTTP, interface e recuperação. Reexecutou 58 testes dirigidos, todos aprovados. Examinou o diff desde a Fase 2, protocolo e relatórios. | APROVAR, sem novo achado P0–P3 bloqueante |
| evaluator | Validade metodológica, determinismo, filtros, scores, fixture, projeção e evidências. Reexecutou 123 testes, todos aprovados, e sondagens com oráculos independentes em memória. | APROVAR no recorte metodológico, sem novo achado P0–P3 |

O reviewer confirmou leitura transacional vinculada à sessão, checksum e chaves
compostas, elegibilidade anterior ao ranking, reautorização final, falhas
sanitizadas de artefatos, Origin exato e HMAC/CSRF. Confirmou navegação sem escrita
de cookie, recuperação coordenada, escape de conteúdo e restauração de foco.
Não reexecutou navegador ou suíte completa, executados pelo coordenador.

O evaluator recalculou as contagens por SHA-256 e os scores padrão com Decimal
de 60 dígitos, com diferença inferior a `2e-16` nos três casos examinados.
Confirmou 46 candidatos completos comuns, projetados em 27 restaurantes e três
itens exibidos por política. No caso controlado, a preferência italiana ordenou
B como `001,003,004,002`, e japonesa como `002,003,004,001`. A permaneceu em
`004,003,002,001`, com o mesmo conjunto elegível. Preferência desconhecida
produziu fallback exato para A.

## Execuções coordenadas nesta auditoria

As rodadas usaram o Python instalado, `-B`, pytest com `-p no:cacheprovider`,
`--basetemp` exclusivo fora do repositório e armazenamento Hypothesis temporário.
A chave OpenAI foi removida do ambiente de execução. Os fluxos examinados usam
SQLite e artefatos locais. Testes HTTP da API bloqueiam conexões externas.
Os totais abaixo são rodadas com sobreposição, não casos únicos somáveis.

| Execução na T7 | Resultado |
| --- | --- |
| Suíte completa habitual, offline | 402 aprovados, 1 opt-in pulado, em 136,01 s |
| `test_recommendation_http.py`, `test_demo_http.py`, `test_session_http.py`, `test_phase2_integration.py` | 92 aprovados em 30,14 s |
| `test_demo_firefox.py` com `TASTELOOP_TEST_FIREFOX` apontando para Firefox 160 instalado | 1 aprovado em 18,28 s |
| Ruff check e format --check | Aprovados, 30 arquivos formatados |
| `node --check src/tasteloop/demo/app.js` | Aprovado |
| `python scripts/validate_plan.py` | Aprovado, 30 Markdown, 7 TOML e 3 contratos JSON |
| Git diff, índice e status | Sem alterações, árvore limpa |

O Firefox real verificou início de sessão, duas ordens de recuperação entre
abas, resposta de navegação atrasada após criação de nova sessão, recarga,
reabertura de aba, uma chamada `compare`, ordem visível de B e foco após sucesso
e falha recuperável. A interface e a API usaram servidor temporário em loopback.

Uma extensão de auditoria em memória tentou acrescentar contexto norte,
vegetarianismo, entrada inválida e estados vazios por orçamento zero e ETA
restritiva. **Duas tentativas falharam por timeout em WebDriver:NewSession**,
antes de executar esses cenários. Eles não foram aprovados no navegador nesta
T7. Uma tentativa intermediária de repetição sem a barreira de rede foi rejeitada
pela revisão automática e não foi executada. A segunda tentativa efetivamente
executada preservou a barreira. A cobertura HTTP desses cenários foi reexecutada
com sucesso nas rodadas acima.

As evidências de Chrome, inspeção visual em 390/1280 px, conteúdo literal e
valores monetários máximos pertencem à T6. São históricas e não constituem uma
nova execução no Chrome nesta auditoria. As mutações dirigidas registradas em
T2–T5 também são históricas e não foram repetidas na T7.

## Rastreabilidade do protocolo v1

As referências de testes abaixo foram reexecutadas na suíte completa da T7.
Os relatórios T2–T6 complementam a origem histórica das decisões e correções.

| Requisito | Implementação | Testes e evidência T7 | Lacuna ou limite |
| --- | --- | --- | --- |
| Contratos estritos e precedência | `recommendations.py`, `eligibility.py` | `test_strict_input_is_sanitized`, `test_duplicate_json_members_are_rejected_before_schema_validation` e validate_plan | Contratos JSON de ferramentas são futuros |
| Persistência, snapshot e perfil autorizado | `catalog_store.py`, `catalog_schema.py`, `sessions.py` | `test_restart_default_snapshot_change_preserves_own_snapshot_and_csrf`, `test_migrated_catalog_and_private_state_survive_http_restart` | Sem teste de carga concorrente arbitrária |
| Elegibilidade, dinheiro e UTC | `eligibility.py`, `pricing.py` | `test_single_rule_boundaries`, testes de overrides e overflow, `test_known_vegetarian_requirement_cannot_be_removed_and_boundaries` | Cotação usa referência simulada do snapshot |
| A sintética e artefato correto | `popularity_fixture.py`, `popularity.py` | Testes de reprodução, cobertura, snapshot/checksum, empate e fixture ausente. Recontagem independente pelo evaluator | Contagens não representam demanda |
| B, pesos, novidade e fallback | `personalization.py` | `test_hand_calculated_components_and_unredistributed_weights`, `test_close_scores_are_not_rounded_before_ordering`, `test_no_usable_preference_falls_back_exactly_to_a` | Pesos heurísticos sem validação empírica |
| Mesmos candidatos/contexto e razões | `recommendations.py` | `test_compare_calls_eligibility_once_and_shares_all_objects_before_projection`, `test_compare_is_deterministic_exact_and_does_not_modify_storage` | Comparação pareada exige uma chamada compare |
| Ranking completo, projeção e até três itens | `popularity.py`, `personalization.py`, `recommendations.py` | Testes de ranking/projeção e sondagem independente 46 → 27 → 3 | HTTP não fornece ranking para avaliação @5 |
| Preferência altera B mantendo A | `personalization.py` | `test_preference_changes_b_but_not_eligible_candidates_or_a_order` e caso independente italiana/japonesa | Demonstra comportamento, sem inferência estatística |
| Origin, cookie, CSRF e limites | `main.py`, `http_security.py`, `sessions.py` | Suíte HTTP dirigida, origens inválidas, CSRF cruzado, expiração, revogação e reautorização | Limites por processo e autorização em instante final |
| Formulário e recuperação | `demo/`, `main.py` | `test_demo_http.py` e teste real Firefox com ambas as ordens e foco | Web Locks cobre abas cooperantes em contexto seguro |
| Vazio, erro e ausência de relaxamento | `eligibility.py`, `recommendations.py`, `main.py` | `test_single_policy_and_empty`, testes de dieta, entrada e fixture incompatível | Cenários adicionais no navegador tiveram timeout |

## Limites aceitos e trabalhos futuros

- Popularidade artificial, cinco categorias e catálogo fictício limitam
  generalização. Os pesos são heurísticos, novidade permanece zero e não há
  evidência de satisfação, demanda ou superioridade estatística.
- Na persona padrão, os três elegíveis têm afinidade de categoria zero. A ordem
  diferente de B deriva do contexto. A evidência de influência das categorias
  vem do caso controlado. `ready/B` não comprova preferência atendida.
- Ranking completo permanece disponível internamente. A futura avaliação deve
  definir unidade, projeção, divisão de dados, relevância, cobertura e análise
  de fallback antes de medir @5. Nenhuma métrica foi antecipada nesta fase.
- Reautorização tem um instante final, sem transação mantida durante envio HTTP.
  Rate limiting é local ao processo. Web Locks coordena abas cooperantes e não
  clientes que chamem a API diretamente. Outros snapshots precisam de fixtures
  locais compatíveis explicitamente provisionadas.
- JavaScript e Web Locks em contexto seguro são necessários para criar sessões
  pelo formulário. Números acima do limite seguro de Number dependem do texto
  original fornecido ao parser JSON pelo navegador, com erro seguro se ausente.
  Leitores de tela, TLS/proxy real, carga, múltiplos processos e outros
  navegadores permanecem fora da verificação atual.
- Conversação, aprendizado, feedback, histórico e avaliação estatística continuam
  nas fases futuras. Acabamento visual amplo fica para a Fase 7. Nenhuma dessas
  melhorias é correção bloqueante desta entrega.

## Encerramento documental

A aprovação oficial aceita os dois pareceres, as evidências e os limites acima,
sem correções bloqueantes pendentes. A Fase 3 e a T7 estão concluídas.
Este encerramento altera somente documentação. A verificação final valida
documentos, links, formatação e diff. Passaram Ruff check, format --check e
validate_plan com 31 Markdown, 7 TOML e 3 contratos JSON. Foram inspecionados
os seis arquivos Markdown da entrega, sem segredos, bancos, caches ou artefatos
privados identificados. Os testes funcionais listados acima são
execuções da auditoria T7 e não novas execuções deste fechamento documental.
Orçamento adicional permanente preservado em **R$ 0**.
