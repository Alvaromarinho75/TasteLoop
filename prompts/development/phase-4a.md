# TasteLoop — execução do bloco 4A

Entregue uma conversa determinística de vários turnos **na camada de serviço**.
Esta é a retomada da antiga Fase 4. As fases 1–3 e o protocolo T1 estão aprovados.
A T2 já implementa `interpret_turn` em `src/tasteloop/conversation_intent.py`.
O checkout de preparação estava em `codex/phase-4-protocol` no commit `3a620b7`,
com o interpretador, seus testes e mudanças em PLANS.md ainda locais. Use a
mesma pasta. Confira branch, HEAD e arquivos novos com `git status --short --branch`;
preserve o trabalho encontrado. Os 494 testes registrados em 19/11 são históricos.

Use GPT-6.2 Sol / médio como escritor principal. Leia PROJECT_SPEC.md, o quadro
atual de PLANS.md e, em [docs/09](../../docs/09-phase-4-protocol.md), as seções
de precedência/estado, contratos internos, paridade/oráculos e critérios de aceite.
Consulte a gramática em caso de dúvida. Comece pelo interpretador e seus testes,
por `recommendations.py` e `sessions.py`. Abra os contratos e dependências
relacionados à medida que precisar. A documentação histórica das fases anteriores
fica disponível para dúvidas pontuais.

1. Confira a T2 existente com `python scripts/check.py quick tests/test_conversation_intent.py`.
   Reutilize-a e registre seu fechamento técnico ao integrar o bloco.
2. Implemente estado efêmero por sessão/conversa, com rascunho, confirmação,
   revisão, TTL, capacidade, reinício e reserva de turno conforme o protocolo.
   Reutilize o RecommendationService com política B e os filtros validados
   no servidor. Respeite a identidade, a versão do perfil e o snapshot no
   ponto de publicação do resultado. Preserve o estado em recusa ou falha.
3. Demonstre “Até 30, no Norte” → esclarecimento sem chamar B → “30 min”,
   mantendo Norte. Compare elegíveis, ranking interno, projeção e fatos
   com B direto na mesma visão. Cubra os oráculos aplicáveis de vazio,
   fallback, conflito, isolamento, expiração, capacidade e reservas concorrentes.
4. Rode testes dirigidos durante o trabalho e `python scripts/check.py full`
   no fechamento. Solicite uma revisão independente ao reviewer em leitura,
   sobre o diff e os arquivos novos. Corrija os achados pertinentes e repita
   as verificações afetadas e o fechamento sobre a versão final.
5. Atualize PLANS.md com os resultados atuais. Entregue a conversa de exemplo,
   arquivos alterados, verificações, bloqueios e os três indicadores do piloto.
   Diante de bloqueio de ambiente, conclua o trabalho independente e identifique
   o comando e a evidência que faltam.

Uma autorização cobre implementação, revisão e correções do 4A. HTTP, integração
com DELETE de sessão e navegador pertencem ao 4B. Feedback pertence à Fase 5.
Mantenha SQLite v2 e orçamento adicional de R$ 0. A integração é local, sem
push, publicação, modelos baixados ou API paga. Leve ao autor decisões que mudem
o contrato, escopo ou orçamento.
