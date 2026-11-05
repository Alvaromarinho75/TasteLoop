# Evidências e apresentação

## Leitura em 30 segundos

O início do README final terá problema, GIF/vídeo curto, três capacidades verificadas, link para demo e instrução de execução. Somente capacidades concluídas. Depois: arquitetura, resultados, uso de IA e limites. Português na página principal e versão inglesa equivalente.

Proposta de mensagem: “Construí um agente que traduz preferências em recomendações válidas e mensurei qualidade, custo e falhas. Separei o que o modelo interpreta do que o sistema precisa garantir.” Ajustar os verbos ao que tiver sido implementado.

## Artefatos a produzir durante o trabalho

| Artefato | Conteúdo obrigatório |
| --- | --- |
| AI_WORKFLOW.md | Plataforma Codex, papéis realmente usados, tarefas delegadas, revisão do autor e exemplo real de correção |
| ADRs em docs/decisions/ | Contexto, alternativas, decisão, consequência e verificação; criar ao ocorrer decisão relevante |
| DATA_CARD.md | Fonte, licença, checksum, campos, sintético versus histórico, faltantes e splits |
| EVALUATION.md | Condições A/B/C, comandos, métricas, versões, exemplos de erro e limitações |
| IMPACT_REPORT.md | Hipótese, referência, protocolo, resultado medido, custo e próxima decisão |
| reports/usage/ | Consumo sanitizado das execuções da API e desenvolvimento quando disponível |
| docs/evidence/ | Capturas, vídeo, exemplos de ferramentas, commit e resultados reproduzíveis |
| MODEL_CARD.md | Modelo de personalização e LLM usados, dados, usos pretendidos e limitações; sem alegar treino do LLM |

Não criar resultados fictícios para preencher documentos. Cada tabela de resultados indica data, commit, dataset/split, prompt e modelo retornado. Se uma hipótese não melhorar a referência, publicar o resultado e a decisão decorrente.

## Narrativa de demonstração — cerca de dois minutos

1. 0–20 s: problema e contexto de uma refeição com teto incluindo entrega.
2. 20–55 s: pedir sugestões e mostrar preço total, disponibilidade e razões.
3. 55–80 s: registrar preferência explícita e observar nova personalização.
4. 80–105 s: mostrar uma falha tratada, como ausência de opções ou API indisponível.
5. 105–120 s: abrir relatório real de comparação e custo, com uma limitação.

Gravar somente após as etapas funcionarem; “reprodução” e “pedido simulado” ficam
visíveis. Sob a restrição de R$ 0 de 5/11/2026, vídeo/demo devem funcionar sem API
paga, créditos ou trials. Futuro modo conversacional offline é obrigatório e deve
mostrar suas limitações, sem alegar geração real por LLM. Live só pode aparecer
após autorização explícita específica; não é necessário para concluir a entrega.

## O que o autor deve conseguir explicar

- Por que existe um agente e como o mesmo produto funciona por formulário.
- Por que não se confia ao LLM a autorização ou o cálculo do orçamento.
- Como uma preferência mudou e por que isso não é treino do LLM.
- O que mede cada comparação e por que um clique não prova satisfação.
- Qual problema a IA ajudou a resolver no código e como ele foi verificado.
- Quanto custou a avaliação, qual falha ocorreu e qual decisão foi humana.

## Ordem no portfólio

Quando demonstrável, TasteLoop será primeiro nos READMEs pessoais PT/EN e no site pessoal PT/EN, além de destaque nos repositórios fixados. Em seguida fica a API de pedidos como evidência de back-end. Não publicar promessas do planejamento como funcionalidades prontas. A apresentação pública terá identidade própria e dados profissionais verdadeiros, sem referência a candidatura específica.

## Qualidade dos registros

Registrar evidências no momento da execução. Logs de todo o chat são desnecessários: escolher tarefa, alteração, teste, falha e decisão representativos. Preservar licenças e atribuições de qualquer código reutilizado. O projeto será próprio; uma referência arquitetural não implica ter reproduzido ou validado os resultados de seus autores.
