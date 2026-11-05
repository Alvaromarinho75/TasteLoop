# Tokens, orçamento e observabilidade

## Restrição vigente — R$ 0

Desde 5/11/2026, o orçamento de gastos adicionais de desenvolvimento, testes,
demo e operação é R$ 0. O produto obrigatório não pode depender de APIs pagas,
créditos promocionais, trials ou serviços contratados. Não habilitar faturamento
ou contratar serviços. Toda exceção exige autorização explícita do autor para
ação, escopo e teto; possuir chave/saldo não constitui autorização.

Chamadas pagas OpenAI ficam desabilitadas por padrão em todos os ambientes.
O futuro modo conversacional deve incluir caminho offline gratuito, com entradas
e limitações declaradas, sem apresentar regras/reprodução como geração real por
LLM. Esse caminho ainda não está implementado na T5.

`config/runtime-plan.toml` registra live desligado e tetos propostos zerados.
É configuração de planejamento, ainda não carregada pela aplicação, e não um
bloqueio de faturamento do provedor. Atualmente não há integração de chamadas
LLM no serviço. Uma integração futura deverá impor opt-in explícito e orçamento
autorizado no servidor; não basta detectar OPENAI_API_KEY.

As tarifas e contas abaixo são histórico ilustrativo do blueprint, não consumo
medido, preço revalidado nesta alteração ou autorização de gasto. Preços foram
consultados na planta em 4/11/2026: API Standard, contexto curto, USD, sem cache,
impostos ou serviços adicionais. Revalidar apenas se uma exceção for autorizada.

| Modelo | Entrada / 1 milhão | Saída / 1 milhão | Uso histórico proposto, não obrigatório |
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
- Tetos vigentes: R$ 0 adicional e US$ 0 para projeto/dia de API. As propostas anteriores de US$ 5/US$ 2 foram substituídas e não autorizam gasto.
- API live desligada por padrão no desenvolvimento, testes, demo e operação; CI offline não usa saldo.

## Estimativa aritmética

Hipótese de execução normal, somando todas as chamadas: 6.000 tokens de entrada e 1.500 de saída. Não significa limite por chamada nem consumo já observado.

`custo = entrada_nao_cacheada * taxa_entrada / 1e6 + entrada_cacheada * taxa_cache / 1e6 + saida_total * taxa_saida / 1e6`

Com as tarifas históricas e sem cache: Luna corresponderia a US$ 0,00135 por
execução hipotética e Sol a US$ 0,027. A antiga rodada de 120 execuções de cada
modelo corresponderia a US$ 3,402; pelo teto 12.000/3.000, US$ 6,804. Nenhuma
dessas rodadas cabe no orçamento vigente de R$ 0; não executá-las nem usar
créditos/trials para contornar a restrição. As contas não relatam consumo real.

Saída total já inclui tokens de raciocínio faturáveis quando reportados pelo fornecedor. Não somá-los outra vez. Tokens de entrada cacheada são parte da entrada total, não uma quantidade adicional. Cache e descontos não entram na estimativa conservadora; escritas de cache ou ferramentas pagas precisam de cálculo separado se forem habilitadas.

## Desenvolvimento com Codex

Meta de observação para o desenvolvimento após esta planta: 3 milhões de tokens de entrada e 600 mil de saída; revisão do método se ultrapassar 6 milhões/1 milhão. São limites de planejamento, não um recurso de bloqueio configurado no Codex. Não há quota rígida por papel definida nestes TOMLs.

Medidas práticas: ler arquivos e diffs relevantes, limitar resumos de subagentes, um escritor por vez, referências longas sob demanda e sessões separadas por marco quando necessário. Não repetir auditorias completas sem mudança ou falha que as justifique.

Pela tarifa de Sol e ignorando cache, a primeira meta corresponderia a US$ 12 em uso de API. Isso é apenas equivalência ilustrativa; assinatura, limites da conta e contexto têm regras próprias. O custo desta conversa e os tokens de desenvolvimento reais não foram obtidos por esta auditoria.

## O que registrar

API: trace_id, request_id quando disponível, commit, modo, modelo solicitado/retornado, esforço, versão e hash do prompt, duração, estado, chamadas e erros de ferramentas, input_tokens, cached_input_tokens, output_tokens, reasoning_tokens como subconjunto e custo estimado com tabela datada. `store=false` será solicitado no SDK; não apresentá-lo como garantia de retenção zero do fornecedor.

Codex: tarefa, papel, modelo/esforço observados, arquivos alterados, verificações, decisões humanas e uso quando exportado pelo cliente. Se indisponível, registrar desconhecido, não zero. A CLI documenta `codex exec --json` com evento `turn.completed` e `usage`; não foi executada aqui e não captura automaticamente todas as sessões do app.

Guardar resumo sanitizado de ferramentas e decisões, sem publicar raciocínio interno, credenciais ou conversas privadas. Relatório de uso real será criado depois das execuções; esta planta não o substitui.
