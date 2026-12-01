# Ordem, critérios de saída e esforço

Estado em 5/11/2026: Fases 1 e 2 concluídas e aprovadas pelo autor. Critérios
de domínio, banco, dinheiro/cotações e isolamento verificados na
[auditoria T6](../reports/phase-2-integration-audit.md), incluindo correção P2,
223 testes aprovados e revisão independente. T1 documental da Fase 3 aprovada e
encerrada; T2 de elegibilidade encerrada após P3. Planejamento e [protocolo v1](08-phase-3-protocol.md)
aprovados; referência A da T3 aprovada e encerrada após P3. B da T4 aprovada e
encerrada após dois P3, sem formulário; [evidências T4](../reports/phase-3-personalization.md).
T5 de API protegida encerrada após dois P3. Formulário mínimo da T6 aprovado e concluído.
T7 e conclusão técnica da Fase 3 aprovadas em 18/11/2026.
[Auditoria, evidências e limites](../reports/phase-3-integration-audit.md).
O protocolo da Fase 4 está aprovado e o interpretador T2 está disponível localmente.
Os próximos blocos e seus critérios estão no [plano de execução](../PLANS.md).
[Evidências T5](../reports/phase-3-recommendation-http.md).
As regras executáveis da primeira avaliação estão congeladas no
[protocolo 6A v1](10-evaluation-protocol.md). Use-o para o 6B.
Evidências no [relatório T3](../reports/phase-3-popularity.md). As horas
abaixo continuam estimativas de planejamento, não esforço medido.

Restrição vigente desde 5/11/2026: orçamento adicional R$ 0 em desenvolvimento,
testes, demo e operação. Nenhum marco exige API paga, crédito promocional,
trial ou serviço contratado. A interface conversacional terá modo offline
gratuito obrigatório, rotulado com suas limitações. Experimentos live abaixo
ficam opcionais/suspensos até autorização explícita, sem impedir a entrega.

Estimativa de planejamento: 48–64 horas de foco para v1, incluindo 12 horas de margem. Não é tempo medido nem promessa de prazo. A disponibilidade diária e a data de entrega ainda não foram informadas. Primeira fatia demonstrável pretendida: 24–32 horas de foco. O escopo cresce apenas depois de passar o marco anterior.

| Ordem | Trabalho | Horas base | Critério de saída |
| --- | --- | --- | --- |
| 1 | Contratos, ambiente, lock e dados sintéticos | 2–4 | Instalação limpa, fixtures determinísticas e validação dos dados |
| 2 | Domínio, banco e isolamento de sessão | 4–6 | Orçamento em centavos, cotações e acesso entre sessões testados |
| 3 | Popularidade e ranking personalizado por formulário | 4–6 | Mesmos candidatos/filtros e razões verificáveis; caminho sem LLM funcional |
| 4 | Conversação offline, ferramentas e limites | 6–8 | Modo offline gratuito funcional e rotulado; rejeições/contingência testadas; live apenas como exceção autorizada |
| 5 | Exposição, feedback e atualização de perfil | 4–6 | Eventos válidos e idempotentes; efeito reproduzível nas preferências |
| 6 | Benchmark e avaliações do agente | 6–8 | Comandos, splits, custos e resultados reproduzíveis |
| 7 | Interface, teclado e fluxo de demonstração | 4–6 | Fluxo principal conferido em desktop e celular |
| 8 | Apresentação no README e empacotamento | 6–8 | Autor reproduz a demo no Windows e o README explica as decisões e os resultados |

Total base 36–52 h + margem 12 h. Se a margem for consumida, reduzir acabamento, não isolamento, orçamento ou honestidade das métricas. Modelo colaborativo, DHRD e experimentos em tráfego real ficam para v2.

## Três condições de comparação

- A: formulário + popularidade + filtros.
- B: formulário + personalização + mesmos filtros.
- C: linguagem natural + agente + mesmo recomendador de B.

A versus B investiga ranking. B versus C investiga interpretação e esforço de interação. Não atribuir ao LLM o ganho do recomendador. Nenhuma condição tem vantagem artificial de catálogo, horário ou filtros.

Na comparação pareada da Fase 3, A/B recebem exatamente o mesmo contexto efetivo
e os mesmos candidatos elegíveis. Scores são heurísticos, não probabilidades;
novidade permanece zero, sem redistribuição de peso. O ranking interno completo
é separado da projeção por restaurante e das até três ofertas exibidas. Avaliação
@5 do benchmark usa o ranking completo em nível de restaurante conforme o
[protocolo 6A v1](10-evaluation-protocol.md).

## Dados offline

Usar a base UCI Restaurant & consumer data na v1 por ser pequena e documentada. Ingestão com URL, licença CC BY 4.0, checksum e lista de campos utilizados. Descartar atributos pessoais desnecessários antes de formar os artefatos de trabalho. Não versionar o arquivo bruto no Git.

Split fixo por usuário, seed 42, preservando exemplos de treino e teste; proporção inicial 80/20, com usuários sem exemplos suficientes reportados separadamente. Nenhuma transformação baseada em avaliações de teste entra no treino. Não inventar timestamps: a divisão não será descrita como temporal se o arquivo não os fornece.

Avaliações 0/1/2 preservadas como relevância graduada para NDCG@5; Recall@5 usa avaliação 2 como positiva. Candidatos: catálogo conhecido, excluindo itens observados no treino daquele usuário. Interações não observadas são desconhecidas: métricas com holdout esparso são proxies e não significam rejeição ou satisfação no mundo real. Reportar usuários incluídos/excluídos, positivos no teste, cobertura e resultados por usuário. Congelar esse protocolo antes da primeira execução; eventual ajuste deve gerar uma nova versão explícita, sem substituir silenciosamente resultados desfavoráveis.

DHRD é referência para uma extensão com pedidos de delivery. Não está no caminho crítico da v1, nem foi baixado nesta auditoria.

## Avaliação do agente

40 cenários: 20 de desenvolvimento e 20 reservados para avaliação final, separados por família de formulação e congelados antes de ajustar prompts. Acesso do autor aos arquivos impede alegar uma avaliação cega. O agente da aplicação não recebe gabaritos, arquivos do repositório ou shell.

Categorias: orçamento com frete, disponibilidade vencida, preferência vegetariana desconhecida, falta de histórico, resultado vazio, ambiguidade, mudança de preferência, acesso entre sessões, prompt injection, fornecedor indisponível e limite de tokens. Gabaritos estruturados e verificadores determinísticos; avaliação humana apenas para clareza/utilidade.

Proposta histórica, não autorizada sob R$ 0: 2 modelos × 40 cenários × 3 repetições
= 240 execuções live. Não é critério obrigatório de entrega. Se houver autorização
futura específica de gasto, o protocolo deverá ser reconfirmado antes da execução.
Ajustes usam apenas desenvolvimento e a avaliação final exige prompt congelado e
protocolo completo, sem escolher apenas respostas favoráveis. Casos executados no
modo offline medirão suas regras/limitações; não comprovarão qualidade de LLM.

## Portões de qualidade

- Zero violações críticas nos cenários definidos: orçamento, disponibilidade, IDs inexistentes ou isolamento entre sessões. É cobertura de teste, não garantia universal.
- Meta histórica de LLM: pelo menos 90% de interpretação correta no conjunto final, condicionada a experimento autorizado. Para o modo offline, definir e medir separadamente o conjunto de entradas suportadas e rejeições/esclarecimentos; não transportar a meta ou resultados para geração real não executada.
- Recomendação: publicar A/B, NDCG@5, Recall@5, cobertura e diversidade, mesmo sem ganho. Não fixar uma melhoria percentual sem medição.
- Operação: p50/p95 de latência, tokens, custo e taxa de contingência. Meta de latência live p95 de 15 s; deadline de 20 s é limite de execução.
- Testes locais/CI sem API por padrão; rodadas pagas acionadas explicitamente.
- A UI mostra modo determinístico, live ou reprodução; nenhum resultado gravado se apresenta como chamada atual.

## Piloto opcional e limite de conclusão

Se houver pessoas voluntárias, tarefas equivalentes em A/B/C, ordem alternada e registro anônimo de tempo de escolha e utilidade percebida. Um piloto pequeno fornece observações de usabilidade, sem alegação de significância ou conversão comercial. A entrega técnica não depende de fabricar usuários ou depoimentos.

## Marcos de revisão do autor

Após domínio: explicar preço total e isolamento. Após agente: demonstrar uma ferramenta e um limite. Após avaliação: explicar split, erro e comparação. Na Fase 8, rodar a demo no Windows sem ajuda e explicar a escolha pelas regras offline e quando o formulário basta.
