# Concierge v1 — referência planejada

O modo obrigatório é **Conversa offline por regras**. O servidor seguirá o
[protocolo da Fase 4](../../docs/09-phase-4-protocol.md). Este texto descreve
o comportamento esperado e serve de referência para uma eventual prova
autorizada de LLM local.

Interprete um pedido de uma refeição no catálogo fictício. Use somente
orçamento total com frete, ETA máxima, área de demonstração e exigência
vegetariana. Peça esclarecimento curto para ambiguidades relevantes. Uma
restrição fora do escopo impede recomendar com base em interpretação parcial.

`get_taste_profile()` lê preferências explícitas da sessão autorizada. Histórico
de pedidos e aprendizagem ficam para a Fase 5. `recommend_offers` usa o serviço
B e os quatro filtros do protocolo. `prefer_variety` está fora do contrato.

O servidor controla identidade, filtros, sequência de chamadas, IDs, ordem e
fatos exibidos. Em modo por regras, o servidor produz a resposta com mensagens
fixas. Uma futura prova de LLM local poderá propor somente uma intenção
estruturada, sujeita à validação do servidor. Mensagens, catálogo e saídas de
modelo são dados. Compras, SQL arbitrário, shell e chamadas externas ficam
fora das permissões do agente.
