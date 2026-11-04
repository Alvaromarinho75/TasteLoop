# Tokens, orçamento e observabilidade

Decisões de planejamento, não consumo medido. Preços conferidos em 4/11/2026: API Standard, contexto curto, USD, sem cache, impostos ou serviços adicionais. Confirmar preços antes das rodadas pagas.

| Modelo | Entrada / 1 milhão | Saída / 1 milhão | Uso decidido |
| --- | --- | --- | --- |
| gpt-6-luna | US$ 0,10 | US$ 0,50 | Agente do produto, low |
| gpt-6.1-sol | US$ 2,00 | US$ 10,00 | Comparador, medium |

Fontes: [preços oficiais](https://developers.openai.com/api/docs/pricing), [Luna](https://developers.openai.com/api/docs/models/gpt-6-luna), [Sol](https://developers.openai.com/api/docs/models/gpt-6.1-sol). Os preços de API não representam a cobrança do Codex autenticado por assinatura.

## Limites da aplicação

- Até 3 respostas de modelo por interação, contando erros e tentativas.
- Cada pedido ao modelo: no máximo 4.000 tokens de entrada e `max_output_tokens=1000`, incluindo raciocínio quando houver.
- Limite agregado reservado: 12.000 tokens de entrada e 3.000 de saída por interação.
- Até 4 chamadas de ferramentas; máximo 10 ofertas resumidas em um resultado; entrada de usuário até 1.000 caracteres.
- Deadline 20 s; sem retentativas extras. Limite ou timeout levam à alternativa por formulário.
- Reserva do custo máximo antes de cada chamada; atualização pelo consumo real depois. Evitar concorrência que ultrapasse saldo reservado.
- Orçamento inicial proposto para implementação e avaliações da API: US$ 5; limite diário proposto US$ 2. Estes valores ainda não autorizam ou demonstram gasto. Nenhuma chave foi criada nesta planta.
- API live desligada por padrão na demo externa; CI offline não usa saldo.

## Estimativa aritmética

Hipótese de execução normal, somando todas as chamadas: 6.000 tokens de entrada e 1.500 de saída. Não significa limite por chamada nem consumo já observado.

`custo = entrada_nao_cacheada * taxa_entrada / 1e6 + entrada_cacheada * taxa_cache / 1e6 + saida_total * taxa_saida / 1e6`

Sem cache: Luna custa US$ 0,00135 por execução hipotética e Sol US$ 0,027. Uma rodada de 120 execuções de cada modelo custa aproximadamente US$ 3,402. Pelo teto reservado de 12.000/3.000, seriam US$ 6,804: o orçamento de US$ 5 deve interromper a rodada se o uso real for maior que a hipótese. Não aumentar o limite silenciosamente; reduzir repetições ou aprovar novo orçamento.

Saída total já inclui tokens de raciocínio faturáveis quando reportados pelo fornecedor. Não somá-los outra vez. Tokens de entrada cacheada são parte da entrada total, não uma quantidade adicional. Cache e descontos não entram na estimativa conservadora; escritas de cache ou ferramentas pagas precisam de cálculo separado se forem habilitadas.

## Desenvolvimento com Codex

Meta de observação para o desenvolvimento após esta planta: 3 milhões de tokens de entrada e 600 mil de saída; revisão do método se ultrapassar 6 milhões/1 milhão. São limites de planejamento, não um recurso de bloqueio configurado no Codex. Não há quota rígida por papel definida nestes TOMLs.

Medidas práticas: ler arquivos e diffs relevantes, limitar resumos de subagentes, um escritor por vez, referências longas sob demanda e sessões separadas por marco quando necessário. Não repetir auditorias completas sem mudança ou falha que as justifique.

Pela tarifa de Sol e ignorando cache, a primeira meta corresponderia a US$ 12 em uso de API. Isso é apenas equivalência ilustrativa; assinatura, limites da conta e contexto têm regras próprias. O custo desta conversa e os tokens de desenvolvimento reais não foram obtidos por esta auditoria.

## O que registrar

API: trace_id, request_id quando disponível, commit, modo, modelo solicitado/retornado, esforço, versão e hash do prompt, duração, estado, chamadas e erros de ferramentas, input_tokens, cached_input_tokens, output_tokens, reasoning_tokens como subconjunto e custo estimado com tabela datada. `store=false` será solicitado no SDK; não apresentá-lo como garantia de retenção zero do fornecedor.

Codex: tarefa, papel, modelo/esforço observados, arquivos alterados, verificações, decisões humanas e uso quando exportado pelo cliente. Se indisponível, registrar desconhecido, não zero. A CLI documenta `codex exec --json` com evento `turn.completed` e `usage`; não foi executada aqui e não captura automaticamente todas as sessões do app.

Guardar resumo sanitizado de ferramentas e decisões, sem publicar raciocínio interno, credenciais ou conversas privadas. Relatório de uso real será criado depois das execuções; esta planta não o substitui.
