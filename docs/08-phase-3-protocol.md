# Fase 3 — contratos e protocolo v1

Data: 5/11/2026. Planejamento e T1 documental oficialmente aprovados pelo autor;
T1 encerrada no commit `a2d3994ad82c7180ca3fd12fec9eae8bd0b963a6`. T2 de
elegibilidade comum aprovada e encerrada após correção P3; [evidências T2](../reports/phase-3-eligibility.md).
Este documento permanece o contrato normativo. T3 de referência A aprovada e
encerrada após P3; [evidências T3](../reports/phase-3-popularity.md). T4 de B
aprovada e encerrada após dois P3, com [evidências](../reports/phase-3-personalization.md).
T5 de recomendações HTTP aprovada tecnicamente e encerrada após dois P3.
[Evidências e configuração](../reports/phase-3-recommendation-http.md).
O formulário mínimo da T6 está aprovado e concluído. T7 e conclusão técnica
da Fase 3 aprovadas em 18/11/2026. [Auditoria final](../reports/phase-3-integration-audit.md).

Base: `0ab862399a9e601c30fbf6c03392f273a89c6dbc`, encerramento aprovado da Fase 2.
Antes de editar arquivos, o coordenador confirmou pelo conector GitHub que
`Alvaromarinho75/TasteLoop` tem visibilidade privada e que esse SHA está
disponível remotamente. Branch local: `codex/phase-3-contracts-protocol`.

## Decisões aprovadas e limites

- Popularidade sintética separada do catálogo. Preservar snapshots/checksums
  históricos e schema SQLite v2; sem migração nesta fase.
- Personalização inicial por categorias dos restaurantes e contexto explícito.
  Sem tags de refeições, inferência de preferências ou histórico inventado.
- Novidade igual a zero, sem redistribuir seu peso. `prefer_variety` adiado;
  não oferecer controle inoperante nem aceitar silenciosamente esse campo no
  novo contrato HTTP. A exigência de restaurantes distintos permanece comum.
- Formulário mínimo local nesta fase. Feedback, histórico, exposições
  persistidas e avaliação estatística permanecem posteriores.
- R$ 0 adicionais em desenvolvimento, testes, demo e operação. Nenhuma chave,
  chamada paga, crédito/trial, download de modelo ou serviço externo obrigatório.
- Codex decide organização interna, módulos e detalhes técnicos dentro destes
  contratos. Mudanças de escopo/comportamento aprovado voltam ao autor.

## Contexto efetivo e precedência

A sessão é autorizada pelo token/cookie; corpo e query não escolhem identidade,
snapshot, versão de perfil ou instante. Ler sessão, perfil e catálogo de maneira
coerente, respeitando o snapshot vinculado à sessão, inclusive após restart com
outro snapshot padrão. Não renovar a expiração nem alterar o perfil ao recomendar.

| Campo | Regra |
| --- | --- |
| Área | Ausente/null herda perfil; valor informado substitui só nesta consulta e deve pertencer ao snapshot |
| Orçamento total | Ausente/null herda perfil; inteiro informado substitui só nesta consulta, inclusive podendo aumentar o valor inicial da persona |
| ETA máxima | Ausente/null herda perfil; inteiro informado substitui só nesta consulta |
| Vegetariana obrigatória | Efetiva se perfil ou consulta exigir `true`; `false`/null/ausência nunca remove um `true` conhecido |
| Categorias preferidas | Copiadas do perfil autorizado; consulta não atualiza preferências |
| Tempo de cotação | Referência UTC do snapshot sintético, controlada pelo servidor e identificada como simulação |
| Tempo de sessão | Relógio real UTC/injetável, com expiração absoluta de 24 h da Fase 2 |

`false` vegetariano significa ausência de exigência, não exigência de carne.
Alterar uma exigência persistida requer fluxo explícito de preferências fora
desta tarefa; nunca inferência, fallback ou relaxamento automático.

Dinheiro: somente inteiros não negativos até `2**63-1`, inclusive na soma.
ETA: inteiro positivo até `2**63-1`. Rejeitar bool, float e string nos campos
inteiros, campos desconhecidos e área inválida. Revalidar valores Python sem
normalização prévia por JSON, inclusive em entradas programáticas adulteradas.

## Elegibilidade comum, anterior ao score

Construir uma coleção imutável de candidatos para o contexto efetivo. Cada
candidato associa oferta, restaurante e cotação da mesma área/snapshot, total
exato e atributos verificados. Aplicar conjuntamente:

1. Oferta disponível e cotação existente na área efetiva.
2. `updated_at <= reference_at < valid_until`.
3. Item + frete sem overflow e total menor ou igual ao orçamento.
4. ETA menor ou igual à máxima.
5. Se vegetariana obrigatória, somente status `yes`; excluir `no` e `unknown`.

Erro de integridade/overflow é falha controlada, não candidato barateado ou
fallback. Não afirmar adequação para alergias nem prazo garantido.

## Contratos de serviço e HTTP

Os contratos abaixo são normativos desde a T1. Na T5, modelos Pydantic e rota
foram implementados em recommendations.py/main.py. Nos itens de
saída, nomes são meal_name/restaurant_name; categories pertence ao restaurante.

O serviço recebe contexto autorizado e candidatos comuns; políticas não fazem
IO, não mudam filtros/contexto e não escolhem identidade. Retorna ordenação
completa das ofertas elegíveis, componentes e versão da política.

`POST /api/recommendations`: objeto JSON fechado, com `policy` obrigatório
(`A`, `B` ou `compare`); opcionais/null `area_id`, `max_total_cents`,
`max_eta_minutes`, `vegetarian_required`, com regras da tabela acima.
Todo objeto do corpo deve ter chaves únicas, inclusive objetos aninhados.
Chaves repetidas após decodificar escapes JSON retornam 422 sanitizado,
antes da validação de schema e sem ecoar nomes ou valores do corpo.
`compare` resolve contexto e elegibilidade uma única vez e executa A e B sobre
exatamente a mesma coleção. Duas consultas independentes não constituem por si
só comparação pareada. Não aceitar IDs de ofertas, tempo, pesos, limite de
exibição, identidade ou `prefer_variety` do cliente.

Resposta de sucesso: objeto com `protocol_version`, `snapshot_id`,
`catalog_version`, `profile_version`, `reference_at`, `effective_context`,
`eligible_count`, `eligible_restaurant_count`, `popularity_fixture_version` e
`results`. `effective_context` contém os limites resolvidos e categorias usadas,
sem token, hash ou ID interno de sessão. `results` tem uma entrada para cada
política solicitada (A/B), contendo:

- `requested_policy`, `applied_policy`, `policy_version`, `status`
  (`ready`, `empty` ou `fallback`) e `fallback_reason` (null ou
  `no_usable_preferences`). Versão identifica a política efetivamente aplicada;
  protocolo identifica a regra de fallback.
- `items`: zero a três itens em ordem, com `position` iniciando em 1,
  `offer_id`, `restaurant_id`, nomes fictícios, categorias, `vegetarian_status`,
  `price_cents`, `fee_cents`, `total_cents`, `eta_minutes`, `valid_until` e
  `reasons` calculados pelo servidor. Nunca confiar em texto do cliente/modelo.

Ranking completo e componentes ficam no resultado interno, sem limite três e
sem expor perfil privado em logs. A resposta HTTP exibe sua projeção por
restaurante e o corte até três. Nenhum registro de exposição persistido ou
`recommendation_id` fictício será criado para antecipar a Fase 5.

Sucesso/empty/fallback válido retorna 200. Preservar erros sanitizados: 401 para
sessão ausente/inválida/expirada; 403 para Origin/CSRF rejeitado; 400 para origem
de transporte divergente; 413 body acima de 4096 bytes; 415 fora de JSON;
422 entrada inválida/query não aceita; 429 limite local; 500 falha interna ou
artefato necessário inválido/ausente. Sem detalhes SQL ou valores privados.
Origin, autenticação e CSRF precedem processamento do body. Reutilizar controles
de sessão sem aplicar o 409 de criação à recomendação. Respostas privadas
no-store; limite por sessão existente, sem renovação de cookie.

Os JSON em [contracts](../contracts/recommend-offers.tool.json) continuam sendo
contratos futuros de ferramentas/conversação, não schemas HTTP da Fase 3.
O adaptador futuro deverá resolver a diferença de `prefer_variety` antes de ser
ativado; rejeitar uso não suportado em vez de fingir variedade implementada.

## Políticas determinísticas propostas para implementação

A: ordenar por contagem sintética da oferta decrescente, total crescente e ID
estável crescente. A fixture agregada separada cobrirá todas as ofertas do
snapshot com contagens inteiras não negativas, identificação de gerador/seed,
versão, checksum e vínculo ao snapshot/checksum do catálogo. Zero é válido;
ausência ou divergência não vira zero silencioso. Sem contagens derivadas de
preferência de teste ou escolhidas para favorecer B. Esses números não são
usuários, pedidos ou eventos reais e não entram no perfil privado.

B: `0.70 * afinidade + 0.20 * contexto + 0.10 * 0`.
Afinidade é cosseno entre vetores binários não negativos de categorias do
restaurante e categorias explícitas reconhecidas do perfil. Vocabulário estável
derivado do catálogo; categorias desconhecidas não criam atributos novos. Se
nenhuma categoria do perfil for reconhecida, aplicar A com fallback declarado.
Se existir preferência utilizável, afinidade zero de uma oferta não aciona
fallback individual nem a exclui.

Contexto é a média de `1 - total/orcamento` e `1 - eta/eta_maxima`, calculada
somente sobre elegíveis. Orçamento zero admite apenas total zero, cuja folga
de preço é definida como 1. Não normalizar por min/max dos candidatos.
Desempatar B por popularidade decrescente, total crescente e ID crescente.

Scores/componentes são heurísticos, não probabilidades, confiança ou evidência
de superioridade estatística. Com novidade zero, o score B chega no máximo a
0.90; não renormalizar para 1. Arredondamento de exibição não decide empates.
Não aprender ou ajustar pesos para obter vitória nesta fase.

## Comparação justa e profundidade

Para cada comparação A/B, congelar exatamente o mesmo snapshot/checksum,
contexto efetivo, versão/categorias do perfil, instante, coleção de candidatos
e fixture de popularidade. Só a ordenação muda. Registrar essas identidades nas
evidências sanitizadas; comparar também os IDs completos dos candidatos, não
apenas suas contagens. Entrada inválida ou falha de integridade interrompe o par.

Separar três etapas conceituais:

1. Ranking interno completo de todas as ofertas elegíveis, antes do corte.
2. Projeção comum: percorrer a ordem e manter a primeira oferta de cada restaurante.
3. Exibição: prefixo de até três dessa projeção; menos se faltarem restaurantes.

Não fixar `top_k=3` no núcleo nem descartar posições posteriores. A futura
avaliação @5 poderá consumir ranking com pelo menos cinco itens quando houver
candidatos; ausência de cinco deve ser reportada. O protocolo da Fase 6 definirá
unidade avaliada e uso da projeção. UCI avalia restaurantes históricos, não
ofertas com dinheiro/frete sintéticos. Não calcular @5 sobre a resposta cortada
em três, misturar unidades ou implementar métricas/dataset nesta T1.

## Fallback e estados vazios

Sem candidatos: `empty`, lista vazia e nenhuma restrição relaxada. Com candidatos
e B sem preferências utilizáveis: aplicar exatamente A, `fallback` com razão
explícita. A sem histórico real funciona com a fixture declaradamente sintética;
fixture ausente/corrompida é erro, não fallback para uma referência diferente.
Não usar API, alterar snapshot, aumentar orçamento/ETA, retirar vegetarianismo
ou preencher a lista com inelegíveis. `clarify` da conversação futura não é
estado de sucesso do formulário estruturado.

## Critérios de aceitação e evidências futuras

| Critério | Evidência exigida ao implementar |
| --- | --- |
| Elegibilidade independente de score | Oráculos pequenos independentes, fronteiras 4000/4001, ETA, UTC, área, disponibilidade, dieta e overflow |
| Igualdade A/B | Mesmo contexto e IDs completos de candidatos, inclusive sob filtros restritivos e mudança de snapshot padrão |
| Determinismo e explicação | Empates, componentes, zero de novidade, fallback e mudança controlada de preferência; sem teste que apenas copie a fórmula |
| Ranking e exibição separados | Caso com mais de cinco elegíveis e restaurantes suficientes; ranking preservado e somente até três exibidos |
| Isolamento e HTTP | Duas sessões/snapshots, expiração/revogação, CSRF cruzado, limites e reabertura; regressões da Fase 2 preservadas |
| Formulário R$ 0 | Fluxo local real sem chave/serviço externo e texto não confiável escapado; sem alegar que ASGI comprova browser |
| Honestidade | Popularidade fictícia e heurísticas rotuladas; sem ganho estatístico ou qualidade de LLM não medidos |

Sequência aprovada: T1 contratos; T2 elegibilidade; T3 referência A; T4 B;
T5 HTTP; T6 formulário mínimo; T7 auditoria. Esta T1 não autoriza avanço automático.
Cada fatia exige checks pertinentes, diff e evidências reais. Antes de fechar a
fase: pytest offline, Ruff check/format, validate_plan e diff --check.
A/B funcional nesta fase não substitui benchmark, piloto ou avaliação estatística.

## Pendências delimitadas

Sem ambiguidade bloqueante para T2 sob estas regras. O adaptador conversacional
e a unidade/projeção da avaliação histórica são decisões futuras explícitas.
Na T1, código, schemas executáveis, fixture e testes comportamentais estavam por
implementar. A T2 acrescenta somente o serviço de elegibilidade e seus testes;
os resultados executados são registrados separadamente no relatório T2.
T3 acrescenta exclusivamente popularidade sintética e referência A, com
resultados e limites no relatório T3. T4 implementa somente B determinística e
seus testes; resultados/limites no relatório T4. T5 integra HTTP e encerra a
revisão dos dois P3. Resultados e limites no relatório T5. A T6 usa a API
existente no formulário local e reúne evidências no [relatório T6](../reports/phase-3-minimal-form.md).
