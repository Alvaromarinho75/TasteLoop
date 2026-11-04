# Revisão delimitada

Use reviewer para examinar o diff e evaluator para examinar o protocolo de avaliação, se essas duas tarefas forem independentes. Ambos sem editar. Aguarde os resultados antes de integrar.

Reviewer: priorize falhas reproduzíveis de autorização, dinheiro, disponibilidade, idempotência e limites. Evaluator: confira split, referências A/B/C, vazamento, verificadores e interpretação das métricas.

Cada agente retorna até cinco achados relevantes com caminho, reprodução e consequência; pode retornar nenhum achado. O coordenador decide com base no código e nas verificações. Não executar uma “competição” de implementações sem hipótese e orçamento.
