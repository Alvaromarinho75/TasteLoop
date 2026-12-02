# Prompts e histórico de trabalho

Esta pasta registra modelos de trabalho, instruções de um bloco executado
e uma referência de design da conversa. Os exemplos históricos abaixo
ligam pedidos do autor a decisões, código e testes.

| Arquivo | Tipo | Finalidade |
| --- | --- | --- |
| [implement-slice.md](development/implement-slice.md) | Modelo reutilizável | Delimita uma entrega, seus critérios de aceite e verificações. |
| [review-and-evaluate.md](development/review-and-evaluate.md) | Modelo reutilizável | Orienta revisões em leitura e avaliação de protocolo, testes e métricas. |
| [report-results.md](development/report-results.md) | Modelo reutilizável | Separa método, resultados, falhas, custos e limitações. |
| [phase-4a.md](development/phase-4a.md) | Instruções usadas no bloco 4A | Especifica a conversa em vários turnos, a paridade com B e as verificações do serviço. |
| [concierge.v1.md](runtime/concierge.v1.md) | Design do produto | Descreve o comportamento pretendido e serve de referência para uma eventual prova autorizada com LLM local. |

A demo executa o [interpretador determinístico em Python](../src/tasteloop/conversation_intent.py)
e o [serviço de conversa](../src/tasteloop/conversations.py). O arquivo
`runtime/concierge.v1.md` não é carregado pela aplicação. O comportamento
implementado e seus limites estão no [protocolo da Fase 4](../docs/09-phase-4-protocol.md).

## Fase 5 — Feedback que altera a próxima lista

**Excerto literal do pedido do autor**, com o restante omitido:

> O resultado que quero demonstrar é simples: recebo uma lista, dou feedback sobre uma oferta que apareceu e consigo observar e explicar o efeito na próxima recomendação. Se a mesma interação for reenviada, seu efeito ocorre uma única vez.

O aceite exigia feedback observável e idempotente. O serviço registra o
evento e atualiza o perfil na mesma transação. O teste concorrente
verifica um único efeito, e o exemplo com a oferta 51 demonstra a mudança
da terceira para a segunda posição em B.
[Implementação](../src/tasteloop/feedback.py) · [Testes](../tests/test_feedback.py) ·
[Relato com revisão](../AI_WORKFLOW.md#fase-5--aplicar-o-feedback-uma-única-vez)

## Fase 6A — Congelar os critérios antes de medir

**Excerto literal do pedido do autor**, com o restante omitido:

> Quero sair do 6A com as regras da avaliação congeladas antes de conhecer os resultados. Outra pessoa deve conseguir executar o 6B sem precisar decidir como dividir os dados, quais candidatos entram no ranking, como calcular as métricas ou o que conta como acerto da conversa.

O aceite fixou split, candidatos, métricas e critérios da conversa.
O protocolo congelado e o verificador separam desenvolvimento de cenários
reservados. A revisão encontrou o risco de B e C omitirem a mesma oferta.
O verificador passou a confrontar os resultados com os candidatos esperados,
calculados a partir do catálogo e dos filtros.
[Protocolo](../docs/10-evaluation-protocol.md) ·
[Testes](../tests/test_evaluation.py) ·
[Relato da revisão](../AI_WORKFLOW.md#fase-6a--detectar-omissões-na-comparação-b--c)
