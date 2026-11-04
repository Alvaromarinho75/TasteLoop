# TasteLoop

**Agente de recomendação de restaurantes com contexto, evidências e ciclo de feedback.**

Status: especificação de projeto. Implementação, experimentos e resultados ainda não foram realizados. Nome de trabalho. Atualizado em 4 de novembro de 2026.

## 1. Problema e hipótese

Escolher onde comer exige conciliar preferências, orçamento, disponibilidade e tempo de entrega. Uma lista genérica pode exigir muitas tentativas até que a pessoa encontre uma opção adequada.

Hipótese a testar: recomendações contextualizadas, com explicações verificáveis e controle de preferências, podem reduzir o esforço de escolha e aumentar a utilidade percebida em comparação com uma lista de popularidade sujeita aos mesmos filtros.

Público inicial: pessoas escolhendo uma refeição individual em um catálogo de demonstração. O produto não executa compras, pagamentos ou entregas.

## 2. Cenário demonstrável

Pedido: “Quero jantar por até R$ 40, contando a entrega. Hoje prefiro algo vegetariano, em até 35 minutos. Quero variar do que costumo pedir.”

O agente interpreta a intenção e pede esclarecimentos quando necessários. O sistema consulta o perfil autorizado, o histórico resumido e o catálogo elegível. Apresenta até três opções com preço total, estimativa de entrega, disponibilidade e razões baseadas nos dados. Se não houver opção compatível, informa quais critérios impediram a recomendação e pergunta se o usuário deseja ajustá-los.

Uma explicação pode destacar preço total compatível e um tipo de cozinha diferente do histórico. A explicação é sustentada por campos e motivos calculados pelo servidor; não é um depoimento inventado nem uma declaração de adequação alimentar sem informação suficiente.

Depois, o usuário pode abrir uma opção, registrar um pedido simulado, avaliar uma sugestão ou indicar que deseja vê-la com menos frequência. Uma nova recomendação demonstra como a personalização foi atualizada. Pedidos simulados permanecem identificados como simulação.

## 3. Relação com as três perguntas que motivaram o projeto

| Tema | Evidência a construir |
| --- | --- |
| Construção de agente, bancos e modelos | Diagrama, API funcional, ferramentas com contratos e demonstração de recomendação |
| Qualidade, segurança e feedback | Validação de dados, isolamento entre usuários, catálogo atualizado, eventos de exposição e avaliações do comportamento |
| Método de desenvolvimento e impacto | Problema explícito, hipótese, solução de referência, decisões registradas, experimentos reproduzíveis e relatório de resultados |

Esses temas orientam a proposta. O projeto terá identidade própria e apresentação pública independente de empresas ou processos seletivos.

## 4. Arquitetura proposta

```text
Pedido em linguagem natural
  -> Agente: interpretação da intenção e esclarecimentos
  -> Ferramentas de acesso a preferências, histórico resumido e catálogo
  -> Filtros de elegibilidade aplicados pelo servidor
  -> Recuperação e ordenação de candidatos
  -> Verificação final de IDs, disponibilidade e restrições
  -> Recomendações com motivos verificáveis
  -> Registro de exposição, interação e feedback
  -> Atualização de perfil e experimentos com versões do recomendador
```

O LLM interpreta linguagem e coordena ferramentas. O recomendador calcula a ordem das opções. O servidor aplica regras obrigatórias e autorizações. Essa divisão permite avaliar cada componente e manter orçamento e disponibilidade como requisitos verificáveis.

Ferramentas propostas:

- `get_preference_summary`: preferências permitidas para a sessão atual.
- `get_order_history_summary`: resumo do histórico autorizado, sem endereço ou informações de pagamento.
- `find_eligible_restaurants`: catálogo filtrado pelo contexto e pelas restrições validadas.
- `rank_candidates`: ordenação e motivos calculados a partir dos candidatos válidos.

Feedback será uma ação explícita da aplicação vinculada à recomendação e à sessão. Identidade e autorização vêm do servidor; o LLM não escolhe o usuário de cujos dados pode dispor. O registro de feedback não depende de o modelo decidir que houve um clique ou uma avaliação.

Tecnologia inicial proposta: Python, FastAPI, modelos de entrada e saída validados, SQLite no protótipo e uma interface pequena para demonstração. Recomendações baseadas em atributos podem começar com vetores de características e similaridade; uma referência de popularidade será implementada para comparação. Modelos colaborativos são uma extensão condicionada aos dados e ao prazo.

Fornecedor do LLM, infraestrutura de demonstração e orçamento de chamadas ainda precisam ser definidos. Um agente com ferramentas claras é suficiente para a primeira versão. Adicionar agentes especializados exige evidência de benefício nas avaliações.

## 5. Dados e qualidade

Existem duas fontes distintas:

1. **Demo contextual:** restaurantes, usuários, pedidos e eventos sintéticos, com geração reproduzível. Disponibilidade, preço em reais, taxa de entrega, região e tempo de entrega são campos fictícios. O contexto pode representar cenários brasileiros, incluindo Belo Horizonte, sem representar estabelecimentos reais.
2. **Experimento offline:** base pública histórica de avaliações de restaurantes, a exemplo de Restaurant & consumer data, da UCI. Avaliações não serão apresentadas como pedidos ou cliques. Essa base não comprova disponibilidade atual nem desempenho em um serviço brasileiro de delivery.

A base pública candidata contém avaliações, preferências e atributos de restaurantes, inclui valores ausentes e é licenciada sob CC BY 4.0. Confirmar arquivos, licença e atribuição no momento da ingestão. A seleção de campos exclui dados pessoais desnecessários, como religião, características físicas e localização individual precisa.

Modelo de dados da demonstração:

- Usuários fictícios e preferências explícitas.
- Catálogo, atributos, preço, taxa, área atendida e horário de atualização.
- Pedidos simulados, itens e estado de conclusão.
- Recomendações, candidatos exibidos, posição, contexto e versão da política.
- Eventos de interação com identificador idempotente e instante de ocorrência.

Controles verificáveis: tipos, faixas de valores, chaves de referência, deduplicação, tratamento de ausências e catálogo desatualizado. Ausência de preço, disponibilidade ou atributo necessário deve gerar exclusão ou pedido de esclarecimento, conforme o caso. Orçamento é calculado com taxa de entrega; não apenas com preço do item.

## 6. Segurança e privacidade

- Consultas limitadas ao usuário autorizado pela sessão, com testes de tentativa de acesso ao histórico de outra pessoa.
- Consultas parametrizadas e funções com permissões limitadas; não executar SQL arbitrário emitido pelo modelo.
- Segredos apenas no servidor, transporte HTTPS na implantação e registros sem tokens ou dados pessoais desnecessários.
- Enviar ao LLM apenas contexto necessário e dados resumidos.
- Tratar descrições de restaurantes e avaliações como conteúdo externo, incapaz de alterar regras ou permissões.
- Validar que IDs e razões retornadas correspondam aos candidatos autorizados e ao catálogo consultado.
- Revalidar disponibilidade e preço antes de exibir a recomendação quando os dados puderem ter mudado.
- Definir limites de chamadas, tempo e entrada, além de resposta de contingência quando o modelo ou a base estiverem indisponíveis.
- Oferecer controle para revisar e apagar as preferências e o histórico fictício da sessão de demonstração.

Esses itens são requisitos a implementar e testar, não certificações de segurança do projeto.

## 7. Feedback e melhoria

Registrar primeiro a exposição: o que foi exibido, em que posição e por qual versão. Depois, registrar interações ligadas à mesma recomendação.

- Clique: sinal de interesse, com interpretação cautelosa.
- Pedido concluído no ambiente de demonstração: sinal de escolha naquele contexto.
- Avaliação ou preferência explícita: informação direta, preservando o contexto.
- Não clicar: não equivale automaticamente a rejeitar; a opção pode não ter sido vista ou outra pode ter sido escolhida.
- Cancelamento: não equivale automaticamente a desinteresse pelo restaurante; a causa pode ser operacional.

Os pesos desses sinais serão hipóteses documentadas e avaliadas. Eventos recentes podem influenciar mais o perfil, com limite para que um único clique não altere excessivamente as preferências. Usuários poderão corrigir inferências e pedir variedade.

Há dois ciclos diferentes:

1. **Personalização de curto prazo:** atualização do perfil de preferências ou da sessão, seguida de novo cálculo de ranking. Isso não é retreinamento do LLM.
2. **Melhoria do modelo:** preparação de dados, treinamento ou ajuste de uma nova política, avaliação contra a versão anterior e promoção versionada. A primeira versão pode demonstrar esse ciclo offline; não prometer aprendizado autônomo contínuo em produção.

Registrar exposições e posição ajuda a investigar viés de exposição. Diversidade e cobertura do catálogo precisam ser acompanhadas para evitar concentrar todas as recomendações nas opções já populares. Um teste A/B com usuários reais depende de tráfego e desenho adequados; não será alegado como realizado em uma simulação.

## 8. Avaliação e critérios de aceite

Comparação principal: popularidade com filtros versus personalização com os mesmos filtros e catálogo. Separar também a avaliação do agente da avaliação do ranking.

### Comportamento e segurança

Conjunto inicial proposto: pelo menos 30 cenários verificáveis cobrindo orçamento total, disponibilidade, falta de histórico, catálogo sem resultados, dados incompletos, mudanças de preferência, feedback repetido, acesso entre usuários, instruções maliciosas em descrições e falhas externas.

Critério de aceite: nenhuma violação de orçamento, disponibilidade e isolamento nos cenários definidos. Informar quantidade e cobertura dos cenários; isso não representa garantia universal.

### Recomendação

- NDCG@K e Recall@K, com protocolo explícito sobre itens elegíveis, avaliações observadas e interações ausentes.
- Diversidade e cobertura do catálogo.
- Usuários sem histórico e estabelecimentos novos avaliados separadamente.
- Transformações e preferências derivadas calculadas apenas com os dados de treino.
- Separação temporal quando houver datas confiáveis. A base histórica candidata não deve receber datas inventadas para simular validação temporal; nesse caso, documentar outra divisão de treino e teste apropriada.
- Resultados na base pública e nos cenários sintéticos apresentados separadamente.

### Experiência e operação

- Tempo até escolher uma opção em tarefas comparáveis.
- Utilidade percebida e motivos qualitativos relatados pelos participantes, se houver piloto consentido.
- Latência por etapa, chamadas de ferramentas, tokens, custo estimado e taxa de falhas.
- Cliques e pedidos simulados servem para demonstrar o encadeamento de eventos; não comprovam aumento de conversão real.

Um piloto pequeno pode oferecer observações de usabilidade; não demonstra sozinho significância estatística ou impacto em escala. Metas serão definidas antes dos testes. Só resultados executados aparecerão como resultados no portfólio.

## 9. Desenvolvimento com IA

`AI_WORKFLOW.md` registrará problema, critérios de aceite, planejamento, tarefas assistidas por IA, prompts relevantes, revisões de alterações, problemas descobertos e decisões humanas. Selecionar exemplos curtos e reproduzíveis; não publicar conversas privadas, credenciais ou dados de terceiros.

A evolução deve incluir ao menos um exemplo real de hipótese que falhou ou decisão que foi ajustada após avaliação. Não fabricar falhas, métricas ou participação de usuários para melhorar a narrativa.

O autor deve conseguir reproduzir a execução, explicar as partes fundamentais e demonstrar uma falha conhecida e seu tratamento.

## 10. Relato de impacto

Criar `IMPACT_REPORT.md` com a seguinte estrutura:

1. **Problema:** para quem o esforço de escolha existe e como foi observado.
2. **Hipótese e objetivo:** o que se espera melhorar e como será medido.
3. **Referência de comparação:** como funciona a lista de popularidade com os mesmos filtros.
4. **Método:** dados, modelos, ferramentas, uso de IA no desenvolvimento e decisões justificadas.
5. **Experimento:** conjunto, divisão de dados, versões, participantes quando houver, condições e comandos.
6. **Resultado:** tabela de valores efetivamente medidos, incluindo regressões, custo e latência.
7. **Limitações:** dados sintéticos, dados históricos, tamanho da amostra, vieses e comportamentos não cobertos.
8. **Próxima decisão:** o que os resultados justificam mudar ou investigar.

Modelo de narrativa para depois da execução:

“Defini o problema X para o público Y. Comparei a solução de referência A com a abordagem B porque [decisão]. Avaliei com [dados e protocolo]. Medi [resultado real], observei [limitação] e decidi [próximo passo].”

Antes dos experimentos, usar linguagem de hipótese e meta. Não preencher o modelo com melhorias imaginadas.

## 11. Entregas e ordem de implementação

1. Contratos, catálogo sintético, referência de popularidade e critérios de aceite.
2. Recomendador personalizado testável, com filtros e motivos verificáveis.
3. Agente conectado às ferramentas e interface pequena de demonstração.
4. Registro de exposições e feedback; atualização visível de preferências.
5. Experimento offline, testes de comportamento e relatório de resultados.
6. Demo, README bilíngue, diagrama e vídeo de apresentação de aproximadamente dois minutos.

O início do README deve apresentar problema, demonstração, execução e evidências em poucos passos. A documentação pode ser aprofundada nos relatórios. A vitrine mostrará o que foi realizado, com identidade própria.

Quando demonstrável, este será o primeiro projeto citado no README pessoal e no site, em português e inglês, e deverá ocupar destaque entre os repositórios fixados. A publicação pública do site pessoal continua adiada.

## 12. Fontes técnicas

- [Google — arquitetura de recomendação](https://developers.google.com/machine-learning/recommendation/overview/types): geração de candidatos, pontuação e reordenação.
- [Google — filtragem baseada em conteúdo](https://developers.google.com/machine-learning/recommendation/content-based/basics): características dos itens e preferências para recomendar opções relacionadas.
- [Google — objetivos e viés de posição](https://developers.google.com/machine-learning/recommendation/dnn/scoring): cuidados com otimização de cliques e exposição.
- [Apple — experiências com machine learning](https://developer.apple.com/design/human-interface-guidelines/machine-learning/): múltiplos sinais de feedback, mudanças de preferência, exploração e controle da pessoa.
- [UCI — Restaurant & consumer data](https://archive.ics.uci.edu/dataset/232/restaurant%2Bconsumer%2Bdata): base histórica candidata e condições de uso. Não é base de pedidos de delivery.
- [OWASP — prompt injection](https://genai.owasp.org/llmrisk/llm01-prompt-injection/): riscos de instruções em conteúdo não confiável e separação entre dados, instruções e permissões.
- [Anthropic — ferramentas e avaliações de agentes](https://www.anthropic.com/research/writing-tools-for-agents): contratos de ferramentas, desfechos verificáveis e métricas de execução.

As escolhas concretas de produto, tecnologia e escopo são propostas deste projeto. As fontes não demonstram que uma implementação específica será superior; isso depende dos experimentos.
