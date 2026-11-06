# Fase 3 — T4: personalização B

Implementação inicial: 5/11/2026. Encerramento: 6/11/2026. Base aprovada/publicada: T3,
`5ea7f7e05f1eb1653d82fd37d201a449988e768d`, branch
`codex/phase-3-contracts-protocol`, árvore inicialmente limpa. T4 implementada
inicialmente para aprovação. Após as duas revisões independentes, o autor aprovou
tecnicamente a T4 condicionada aos dois P3 e autorizou commit local de encerramento
após correção/verificações. Sem push, T5, instalação ou chamada paga. R$ 0 preservado.

## Decisões e fronteiras

`src/tasteloop/personalization.py` recebe o mesmo EligibilityResult de A, a mesma
BoundPopularity e um CategoryVocabulary preparado no servidor por bind_categories.
O vocabulário contém categorias de todos os restaurantes do snapshot, em ordem
estável, e seu ID/checksum. É preparado antes de ordenar, sem recuperar ofertas
para B. Essa separação é necessária: uma preferência reconhecida, presente apenas
em restaurante inelegível, continua utilizável e produz afinidade zero, sem
fallback artificial. Vínculos incompatíveis são rejeitados inclusive no vazio ou
sem preferência; artefato inválido não vira fallback.

A correspondência de categorias é exata; duplicatas são removidas para vetores
binários. Categorias desconhecidas são ignoradas; não se inferem sinônimos,
capitalização ou preferências. Pesos derivados não são usados. Afinidade é
cosseno binário calculado diretamente com interseção e normas usando math.sqrt.
Não há treinamento, download de modelo ou pacote novo.

Componentes imutáveis registram afinidade, folgas de preço/ETA, contexto, novidade,
score e categorias coincidentes. Contexto usa a média das folgas aprovadas do
total com entrega e ETA, com razões Fraction antes de converter para float.
Dinheiro continua inteiro; a representação float é somente para pontuação.
Orçamento zero exige total zero e define folga de preço 1.

Score: `0.70 * afinidade + 0.20 * contexto + 0.10 * 0`. Novidade é sempre zero,
sem renormalização. Valores são heurísticos e não probabilidades; não demonstram
superioridade estatística. O limite superior é 0.90, não 1. Sem arredondamento
antes de ordenar; representação binária pode exibir 0.7999999999999999 para 0.8.
Empates do score calculado usam popularidade decrescente, total crescente e ID
crescente. Nenhum ajuste de peso foi feito para obter ganho.

B reutiliza A para validar popularidade e obter fatos básicos: preço/frete/total,
ETA/limites, área/referência e vegetarianismo. Acrescenta razões com os componentes,
categorias coincidentes, pesos e rótulo heurístico. Reutiliza os objetos candidatos
originais, sem inserir, remover, modificar ou buscar ofertas.

Sem preferência utilizável e com candidatos: requested_policy B, applied_policy A,
status fallback, fallback_reason no_usable_preferences, versão efetiva de A, itens
e razões exatamente iguais aos de A. Esses itens não recebem scores fictícios
de B. Sem candidatos: empty, sem relaxamento nem fallback de preferência.
Respostas de B incluem versão de protocolo e categorias reconhecidas usadas.

PersonalizedRanking estende o resultado imutável de A. distinct_restaurants e
select_display existentes aceitam esse resultado; não foi necessário alterar
essas funções. Ranking completo, projeção e corte até três continuam separados.

## Demonstração controlada realmente executada

Quatro ofertas elegíveis, restaurantes distintos: categorias italiana, japonesa,
ambas e mexicana. Todas têm total 2000, ETA20, orçamento4000 e ETA máxima40.
O contexto é 0.5 para todas. Mesmos IDs elegíveis: 001/002/003/004.

| Preferência explícita | Ordem A | Ordem B |
| --- | --- | --- |
| italiana | 004, 003, 002, 001 | 001, 003, 004, 002 |
| japonesa | 004, 003, 002, 001 | 002, 003, 004, 001 |

IDs da tabela têm prefixo offer-. Em cada linha, A e B receberam exatamente o
mesmo objeto de elegibilidade/contexto. Entre linhas, só a preferência explícita
mudou; candidatos, cotação, valores, orçamento/ETA e fixture permaneceram iguais.
Score do primeiro item de B: aproximadamente 0.8; categoria dupla: aproximadamente
0.5949747468305832; afinidade zero: 0.1. Isso demonstra comportamento, não qualidade
de recomendação ou experimento com usuários.

## Verificações executadas

- `.venv/Scripts/python.exe -m pytest tests/test_personalization.py --basetemp artifacts/private/pytest-phase3-t4-verified -q`:
  20 passaram, sem avisos, em 6,24 s.
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-phase3-t4-full -q`:
  344 passaram, sem avisos, em 110,19 s, incluindo os 324 anteriores. Execução
  fora do sandbox autorizada para ASGI Windows; testes HTTP preservam bloqueio
  externo. Não houve chamada paga ou instalação.
- Ruff check e format --check passaram (26 arquivos).
- `.venv/Scripts/python.exe -B scripts/validate_plan.py`: passou (28 Markdown,
  7 TOML, 3 contratos JSON). Não valida qualidade de personalização.
- `git diff --check`: passou. Diff e arquivos novos inspecionados; sem segredos
  ou arquivos indevidos identificados. Implementações anteriores, dados, schema,
  dependências e contratos JSON não alterados.

Oráculos analíticos fixos verificam afinidades 0, 0.5, 1/sqrt(2), 1 e scores
0.1, 0.45, aproximadamente 0.5949747468305832, 0.8 e 0.85. Testes cobrem pesos,
novidade zerada, orçamento zero, frete não zero, limites efetivos, ausência de
normalização por conjunto, todos os desempates e inversão da entrada.
Duplicatas/desconhecidas, preferência conhecida somente fora dos elegíveis,
fallback exato, vazio e vínculo de artefatos também são cobertos.

Razões numéricas são interpretadas por fatos/rótulos, com expectativas fora do
renderizador; fatos básicos devem ser idênticos aos de A. Componentes/resultados
são congelados. Propriedade Hypothesis com 30 exemplos varia orçamento, ETA,
dieta e preferência ausente: igualdade dos candidatos A/B, preservação das
restrições, determinismo e limites dos componentes/score.
Integração SQLite verifica troca explícita de preferência via serviço existente,
versão do perfil, mudança de B sem mudança de A/candidatos, outra sessão intacta
e revogação; B não atualiza perfil nem renova sessão.

Sondagem Python -B do coordenador: dez casos dirigidos passaram na baseline.
Doze mutantes exclusivamente em memória foram detectados: pesos de afinidade e
contexto alterados, novidade 1, redistribuição do peso, cosseno sem normas, uso de
preço sem frete, folga zero para orçamento zero, score crescente, popularidade
crescente, total decrescente, ID decrescente e vocabulário só dos elegíveis.
Restauração em memória voltou a passar; arquivo de produção não foi alterado.
Isso verifica sensibilidade específica, não prova universal de testes.

Nas rodadas iniciais, um teste das razões falhou por capturar pontuação após
0.5 e depois por confundir o rótulo novidade com o caminho dos pesos. Corrigido
somente o extrator do teste, sem mudar os fatos de B. A preparação de modelo
adulterado gera aviso esperado, capturado pelo teste que exige rejeição estrita.
Uma linha longa e um import não usado foram corrigidos antes da rodada final.
Nenhum defeito funcional demonstrado nas políticas anteriores.

## Limites e próximos portões

Entradas são dados internos preparados pelo servidor, não credenciais. Vínculo
de vocabulário não é assinatura contra código malicioso dentro do processo.
O futuro HTTP deverá obter elegibilidade por token e revalidar os fatos no seu
fluxo. Categorias continuam atributos dos restaurantes, sem tags por refeição.
Precisão float limita a distinção entre scores extremamente próximos; não há
promessa de ordenação matemática exata para diferenças abaixo dessa precisão.

Sem avaliação estatística/@5, tráfego real, aprendizagem, feedback/histórico,
nova API ou formulário ou testes de carga/concorrência. Implementação inicial
sem delegação; revisões independentes posteriores registradas abaixo.
Schema v2, catálogo/fixture de popularidade,
lock, contratos JSON e implementações de elegibilidade/A preservados.
T5 não iniciada.

## Revisões independentes, executadas sequencialmente

Reviewer realmente executado como `/root/reviewer_phase3_t4`, somente leitura,
com diff contra T3, código/testes novos, protocolo, contratos e componentes
anteriores. Parecer técnico favorável com P3 de cobertura, sem defeito funcional
P0/P1/P2 demonstrado. Executou 18 casos diretos e 24 combinações do corpo da
propriedade, além de oito scores com oráculo Decimal de 60 dígitos: concordância
dentro de 2e-16 nos casos examinados, sem garantia universal de precisão.

P3 técnico: inserir `score = round(score, 6)` antes do retorno de componentes
sobreviveu aos testes exercitados. Duas ofertas italianas de totais2000/2001,
ETA20, orçamento1.000.000/ETA40 têm scores0.8498/0.8497999. A produção ordena
001,002; o mutante empata e inverte pela popularidade165>120. A diferença de
aproximadamente 1e-7 supera amplamente a precisão float; era ausência de teste
contra arredondamento prematuro, não erro atual ou o limite numérico documentado.

Depois da conclusão técnica, evaluator realmente executado como
`/root/evaluator_phase3_t4`, com nova análise direta, somente leitura. Parecer
metodológico favorável com outro P3 de cobertura, sem defeito funcional P0/P1/P2.
Mutante que ordena por afinidade em vez do score passou nos 18 casos puros
exercitados. Contraexemplo: ofertas italianas de total1000/ETA10 e total3000/ETA30,
orçamento4000/ETA40, scores0.85/0.75; produção ordena001,002, mutante002,001 por
popularidade. Componentes numéricos corretos não garantiam teste da ordem correta.

Ambos trabalharam em Python -B/memória, sem editar arquivos. Nenhum reexecutou
pytest completo, disco/restart, HTTP, carga ou benchmarks; resultados da suíte
completa são do coordenador. Nove arquivos foram comparados por hash antes/depois
das revisões e permaneceram iguais. Mutantes só existiram em memória.

## Ressalvas metodológicas registradas, sem antecipar a Fase 6

- Popularidade por hash é referência artificial, não demanda observada. Não foi
  encontrado uso de relevância/preferências para favorecer B. O catálogo padrão
  tem cinco categorias, uma por restaurante e seis restaurantes por categoria;
  categorias duplas são casos controlados de teste. Isso limita conclusões externas.
- Os pesos aprovados são heurísticos, sem validação empírica demonstrada.
  Novidade zero não comprova variedade; não ajustar pesos para obter vitória.
- A/B compara a política completa: B adiciona afinidade e contexto, enquanto A
  usa preço só no desempate. Atribuir ganho futuro especificamente à afinidade
  exigiria comparação adicional com contexto sem afinidade. Não implementada.
- Na futura análise, separar fallback, preferência utilizável sem correspondência
  elegível e personalização com correspondência. `ready/B` não implica gosto
  atendido: com afinidades zero, o contexto ainda pode ordenar. Não remover casos
  difíceis depois de observar resultados.
- Preservar ranking completo para @5; congelar unidade/projeção, candidatos e
  protocolo antes de executar. Popularidade/perfil só com treino; reportar
  insuficiência de candidatos/usuários e cobertura, sem tratar ausência como
  rejeição. Não transportar preço/frete sintéticos para UCI. Vocabulário de
  metadados conhecidos não é, por si só, vazamento de avaliações.
- Mudança de preferência demonstra comportamento, não superioridade estatística.
  A/B estuda ranking; B/C estudará interpretação/interação. Satisfação e utilidade
  requerem evidência própria de usuários. Nenhuma dessas métricas foi inventada.

## Correção autorizada dos dois P3

Adicionados somente dois testes, preservando produção:

- `test_close_scores_are_not_rounded_before_ordering`: fatos indicados pelo
  reviewer, scores esperados independentes 0.8498/0.8497999 com tolerância absoluta
  1e-15 e relativa zero; desigualdade estrita, IDs001,002 e entrada invertida.
- `test_context_changes_order_when_affinity_is_equal`: fatos indicados pelo
  evaluator, afinidade1 em ambas, contexto0.75/0.25, scores independentes0.85/0.75,
  IDs001,002 e preservação por identidade dos dois candidatos elegíveis.

Ambos verificam limites efetivos e popularidade120/165, que favoreceria002.
Coordenador executou dois corpos diretamente: baseline passou. Compilou cópias
em memória de inspect.getsource: arredondamento a seis casas foi detectado pelo
primeiro teste; ordenação somente por afinidade foi detectada pelos dois. Cada
detecção ocorreu por AssertionError nas expectativas, sem xfail. Após restaurar
funções em memória, baseline passou novamente. Hash SHA-256 do arquivo de produção
preservado: `03a278e7f73f2363cd56313f75bca81763b7985ed8ae5742d02e553ec00f428b`.

Verificações pós-correção:

- `.venv/Scripts/python.exe -m pytest tests/test_personalization.py -k 'close_scores or context_changes_order' --basetemp artifacts/private/pytest-phase3-t4-p3-targeted -q`:
  2 passaram, 20 desmarcados, em 5,29 s.
- `.venv/Scripts/python.exe -m pytest tests/test_personalization.py --basetemp artifacts/private/pytest-phase3-t4-p3-personalization -q`:
  22 passaram, sem avisos, em 6,75 s.
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-phase3-t4-p3-full -q`:
  346 passaram, sem avisos, em 75,32 s. Execução fora do sandbox autorizada para
  ASGI Windows; testes HTTP preservam bloqueio externo, sem chamadas pagas.
- Ruff check e format --check passaram (26 arquivos), validate_plan passou
  (28 Markdown, 7 TOML, 3 contratos JSON) e diff --check passou. Diff e arquivos
  novos inspecionados, sem segredos ou arquivos indevidos identificados.

Nenhum novo subagente na correção e nenhum defeito funcional encontrado.
Dois P3 corrigidos no escopo reproduzido; T4 encerrada conforme a aprovação técnica
condicionada e a autorização do autor para commit local. Sem push, merge ou T5;
R$ 0 preservado. Permanecem os limites metodológicos/numéricos acima, sem alegação
de ganho estatístico ou satisfação dos usuários.
