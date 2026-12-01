# Evidências e apresentação

## Leitura em 30 segundos

O [README](../README.md) apresenta o fluxo da demo local com conversa em
português, comparação A/B e feedback. O [relato de desenvolvimento](../AI_WORKFLOW.md)
liga três decisões do autor às mudanças do Codex, aos achados do revisor e
aos testes. O [protocolo de avaliação](10-evaluation-protocol.md) está congelado
como `tasteloop-6a-v1`. A primeira medição pertence ao 6B.

## Artefatos a produzir durante o trabalho

| Artefato | Conteúdo obrigatório |
| --- | --- |
| [AI_WORKFLOW.md](../AI_WORKFLOW.md) | Plataforma Codex, papéis realmente usados, tarefas delegadas, revisão do autor e exemplo real de correção |
| ADRs em docs/decisions/ | Contexto, alternativas, decisão, consequência e verificação; criar ao ocorrer decisão relevante |
| DATA_CARD.md | Fonte, licença, checksum, campos, sintético versus histórico, faltantes e splits |
| EVALUATION.md | Condições A/B/C, comandos, métricas, versões, exemplos de erro e limitações |
| IMPACT_REPORT.md | Hipótese, referência, protocolo, resultado medido, custo e próxima decisão |
| reports/usage/ | Consumo sanitizado das execuções da API e desenvolvimento quando disponível |
| docs/evidence/ | Capturas, exemplos de ferramentas, commit e resultados reproduzíveis |
| MODEL_CARD.md | Modelo de personalização e LLM usados, dados, usos pretendidos e limitações; sem alegar treino do LLM |

Não criar resultados fictícios para preencher documentos. Cada tabela de resultados indica data, commit, dataset/split, prompt e modelo retornado. Se uma hipótese não melhorar a referência, publicar o resultado e a decisão decorrente.

## Apresentação escrita

O README é a apresentação principal. Ele abre com o pedido ambíguo
“Até 30, no Norte”, mostra o efeito de um **Gostei** e aponta para os
comandos da demo, o relato de desenvolvimento e o relatório do 6B.
A Fase 8 fecha após a reprodução pessoal no Windows pelo autor.
O vídeo foi dispensado. O orçamento adicional continua em R$ 0.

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
