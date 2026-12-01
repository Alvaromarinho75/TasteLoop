# Arquitetura e contratos da v1

Estado em 5/11/2026: Fases 1 e 2 concluídas e aprovadas, incluindo auditoria T6
e correção P2 da importação programática. Persistência, dinheiro,
cotações, sessões/perfis e API de sessão estão disponíveis. Referência A por
popularidade artificial aprovada e encerrada na T3 após P3; B aprovada e encerrada
na T4 após dois P3 de testes. T5 de recomendações HTTP encerrada após dois P3.
A T6 do formulário local está aprovada e concluída. Agente e feedback continuam planejados.
Planejamento da Fase 3 aprovado; T1 documental aprovada e encerrada conforme
o [protocolo específico](08-phase-3-protocol.md), que detalha os contratos desta
fase e prevalece sobre descrições gerais de novidade/tags/variedade abaixo.
T2 implementa somente elegibilidade comum e leitura autenticada coerente;
aprovada e encerrada após P3, sem ranking/API de recomendações ou UI. Evidências em
[relatório T2](../reports/phase-3-eligibility.md).
T3 acrescenta fixture separada, vínculo verificável e ordenação por popularidade,
com projeção por restaurante/corte em três separados do ranking completo;
[relatório T3](../reports/phase-3-popularity.md). Sem novo HTTP ou UI.
T4 usa categorias declaradas e contexto, novidade zero e fallback para A, sobre
a mesma elegibilidade; [relatório T4](../reports/phase-3-personalization.md).
T5 expõe as políticas pelo serviço autorizado, sem formulário ou interações
persistidas; [contrato/evidências](../reports/phase-3-recommendation-http.md).

Restrição vigente de 5/11/2026: R$ 0 de gastos adicionais em todo o ciclo do
projeto. Fluxo obrigatório local/offline, sem APIs pagas, créditos, trials ou
contratação de serviços. Integrações live descritas abaixo ficam opcionais,
desabilitadas por padrão e dependentes de autorização explícita de gasto.

## Produto e caminho principal

Uma refeição para uma pessoa. Ofertas fictícias combinam prato, restaurante e cotação de entrega. Uma faixa de preço do restaurante não é suficiente para validar orçamento.

```mermaid
flowchart LR
  U[Pedido ou formulário] --> A[Agente conversacional]
  A --> T[Ferramentas autorizadas]
  T --> P[Perfil e histórico resumido]
  T --> F[Filtros obrigatórios]
  F --> R[Ranking de ofertas]
  R --> V[Validação final]
  V --> S[Até três sugestões]
  S --> E[Exposição e feedback]
  E --> P
```

O formulário chama o mesmo serviço de recomendação diretamente. O fluxo obrigatório
funciona sem API de IA. A camada conversacional terá modo offline gratuito para
entradas delimitadas/esclarecimentos, identificado como determinístico e limitado,
sem simular geração real por LLM ou prometer interpretação aberta equivalente.
Esse modo permanece planejado, não implementado na T5. Seu benefício será avaliado
separadamente do ranking; eventual modo live não será necessário para concluir a demo.

## Stack fechada

- Python 3.12; FastAPI e Pydantic para contratos e serviço.
- SQLite e SQLAlchemy, em um processo/container na v1. Sem Redis ou microsserviços.
- NumPy/scikit-learn para representação por atributos e similaridade.
- OpenAI Python SDK, Responses API, funções com schema estrito e saída estruturada. Sem framework de agentes adicional na v1.
- Jinja2, HTML, CSS e JavaScript pequeno, servidos na mesma origem.
- pytest, Hypothesis e HTTPX para invariantes, testes de domínio e integração.
- `uv` e `uv.lock`; resolver versões exatas compatíveis na instalação inicial e versionar o lock. Não inventar versões não instaladas.
- Docker para execução reproduzível; GitHub Actions para verificações offline quando o repositório for publicado.

## Domínio

| Entidade | Campos essenciais e regras |
| --- | --- |
| Restaurant | ID, nome fictício, categorias; não contém dados individuais de usuários |
| MealOffer | ID, restaurant_id, meal_name, price_cents, vegetarian_status: yes/no/unknown, available |
| DeliveryQuote | offer_id, area_id, fee_cents, eta_minutes, updated_at, valid_until |
| DemoSession | ID opaco gerado no servidor, persona copiada, expiração |
| PreferenceProfile | sessão, preferências explícitas, pesos derivados, versão |
| SimulatedOrder | sessão, offer_id, instante, status; sempre identificado como simulado |
| RecommendationExposure | sessão, contexto, origem, listas e posições entregues, versões de catálogo, perfil, fixture e políticas |
| FeedbackEvent | event_id por sessão, exposure_id, coluna A/B, offer_id, tipo, peso aplicado, versão do perfil e instante do servidor |
| ModelRun | trace_id, modelo solicitado e retornado, prompt_version, consumo, duração, estado |

Dinheiro em centavos inteiros. Timestamps em UTC; exibição na região de demonstração. Histórico e preferências por sessão. Selecionar uma persona copia os dados fictícios para o espaço da própria sessão; não dá acesso a sessões de outros visitantes.

## Elegibilidade e ranking

Primeiro excluir ofertas indisponíveis, fora da área, com cotação vencida, acima do orçamento total ou acima da estimativa máxima de entrega. Preferência vegetariana obrigatória exclui valores `no` e `unknown`. Não declarar adequação para alergias.

Inicialização implementada: 30 restaurantes e 60 refeições sintéticas, seed 42;
cinco personas e duas áreas fictícias. O gerador `tasteloop.fixtures` cria 90
cotações por snapshot. Validade e cenários são relativos ao instante UTC fixo
de referência do catálogo; geração e validação não executam elegibilidade ou ranking.

Referência A: popularidade calculada exclusivamente a partir do histórico de treino/fixture, depois dos mesmos filtros.

Personalização B: atributos de cozinha/tags, perfil explícito e histórico permitido. Score inicial de produto: `0.70 * afinidade + 0.20 * adequacao_ao_contexto + 0.10 * novidade`, componentes normalizados em [0,1]. São pesos heurísticos versionados, não pesos aprendidos nem uma fórmula universal. Sem histórico, usar preferências declaradas e popularidade como desempate. Empates são resolvidos por preço total e ID estável. Agrupar por restaurante e retornar até três ofertas de restaurantes diferentes.

Experimento offline UCI: perfil por atributos calculado com avaliações de treino; ranking comparado à popularidade. Não transportar preço em reais, frete ou disponibilidade fictícia para essa base histórica.

## Agente de produto

Nome: `concierge`. Modo offline gratuito obrigatório; geração real por LLM somente
em integração opcional autorizada. Os candidatos `gpt-6-luna/low` e
`gpt-6.1-sol/medium` ficam como hipóteses históricas de comparação, sem chamada
ou gasto autorizado. Um agente e duas ferramentas limitadas no desenho:

1. `get_taste_profile()`: resumo autorizado de preferências e histórico. Nenhum argumento user_id.
2. `recommend_offers(constraints)`: valida contexto, aplica filtros e ranking e retorna IDs, valores e motivos calculados. A sessão é injetada pelo servidor, nunca escolhida pelo modelo.

Até três respostas do modelo por interação, quatro chamadas de ferramentas e um prazo total de 20 segundos. Sem retentativa automática adicional. Recusa, timeout, JSON inválido ou orçamento esgotado acionam formulário/serviço determinístico com aviso. O modelo maior só participa de experimento explícito; não há escalada automática de custo.

O LLM retorna status, pedido de esclarecimento e IDs de ofertas. O servidor preserva a ordem calculada, revalida catálogo e cotação e renderiza preços e motivos a partir dos dados. Texto livre do modelo não cria fatos de preço, disponibilidade ou segurança alimentar.

## API implementada e planejada

Implementados na Fase 2: GET/POST/DELETE /api/session e GET /health.
POST /api/recommendations concluído na T5 da Fase 3.
GET / serve o formulário e a conversa offline. A Fase 5 entrega
`POST /api/feedback` com os mesmos controles de sessão, origem e cota.
`POST /api/simulated-orders` e `GET /api/traces/{id}` permanecem previstos.

| Rota | Comportamento |
| --- | --- |
| POST /api/session | Cria sessão fictícia própria |
| GET /api/session | Consulta perfil próprio, expiração e CSRF, sem renovar sessão |
| POST /api/recommendations | Formulário estruturado: filtros e ranking |
| POST /api/conversations | Modo offline gratuito; eventual live opcional explicitamente autorizado |
| POST /api/feedback | Valida sessão, exposição e idempotência |
| POST /api/simulated-orders | Registra escolha fictícia e evento correspondente |
| DELETE /api/session | Apaga dados da própria sessão |
| GET /api/traces/{id} | Resumo sanitizado da própria execução |
| GET /health | Estado do serviço, sem segredos |

Cookies HttpOnly e SameSite; Secure na implantação HTTPS. Proteção CSRF para mutações com cookie. SQL parametrizado e filtro obrigatório de sessão. Limites de entrada e taxa por sessão. Descrições do catálogo são dados não confiáveis; não alteram permissões. O agente não recebe shell, web, banco arbitrário ou conectores pessoais.

## Feedback

O servidor registra a projeção de uma resposta com recomendações antes de
enviá-la e retorna `X-TasteLoop-Exposure`. A projeção contém exatamente as
ofertas e posições entregues para exibição. Um envio bem-sucedido no servidor
é uma exposição servida. O registro pode existir se a conexão for interrompida
ou se a aba descartar uma resposta atrasada. A Fase 5 não mede visualização
real. A coluna é a política solicitada. A mesma oferta em A e B é endereçada
por duas chaves diferentes dentro da exposição. C registra a origem
conversacional e usa a coluna B, inclusive no fallback.

`POST /api/feedback` recebe `event_id`, `exposure_id`, `offer_id`,
`policy` e `kind`. Os tipos são `click` (+0,1), `simulated_choice` (+0,8),
`like` (+1) e `dislike` (−1). A escolha é fictícia e não cria um pedido.
O servidor atribui o instante e permite um efeito por sessão, oferta, tipo e
dia UTC, mesmo com novas exposições ou outra coluna. A tentativa excedente
é registrada com peso zero e versão preservada. Reenviar o mesmo ID e conteúdo
retorna o recibo original. Reusar o ID com conteúdo diferente retorna 409.
Alvo ausente ou de outra sessão retorna 404. A exclusão da sessão apaga suas
exposições e eventos.

Evento e atualização do perfil são atômicos. O peso se soma a cada categoria
do restaurante fictício. Preferências explícitas e filtros obrigatórios
continuam independentes dos pesos derivados. B usa a afinidade anterior mais
metade do peso médio das categorias da candidata, limitada a [0,1]. Com
feedback reconhecido e nenhuma categoria explícita reconhecida, a afinidade
de partida é 0,5. O sinal altera só B (ou C com B) e a política identifica
o uso do feedback como `categories-feedback-b-v2`. A mantém popularidade,
elegibilidade permanece idêntica e a novidade continua zero. Em C, o
próximo turno de uma conversa aberta durante a versão anterior requer
reinício com o perfil atualizado. Ausência de clique e cancelamento não
geram sinais. A avaliação de qualidade fica para a Fase 6.

## Execução e hospedagem decididas

Desenvolvimento, testes, demonstração e operação obrigatória: local, com os
recursos já disponíveis e sem gasto adicional. Hospedagem externa, incluindo a
opção de Docker Space antes proposta, não é requisito e só será considerada se
não exigir contratação, crédito ou trial e houver autorização de publicação.
Formulário e futuro modo conversacional offline não exigirão chave OpenAI.
Reprodução gravada será rotulada como tal, sem representar chamada atual ou
substituir evidência de um modo offline realmente funcional. Live exige
autorização explícita e limitada, nunca ativação automática por chave no ambiente.

Na execução local implementada, sessões e perfis persistem no arquivo SQLite
entre reinicializações, sem renovar a expiração absoluta. Uma futura execução
em container sem volume persistente poderá perder esse arquivo; não depender
dele para resultados científicos. Relatórios e manifestos ficam versionados.
Publicação permanece reservada à fase de entrega, sem provisionamento nesta auditoria.
