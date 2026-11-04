# Auditoria de concepção e escolha

Data: 4 de novembro de 2026. Escopo: especificações locais de TasteLoop e OrderOps, referências públicas e configuração documentada do Codex. Não há implementação das aplicações para avaliar, nem benchmark executado. A leitura de projetos externos ficou em READMEs e arquivos selecionados; nenhum deles foi instalado ou executado.

## Decisão de engenharia

**Construir TasteLoop primeiro.** A proposta reúne recomendação, dados, feedback e demonstração de impacto em um produto que pode ser apresentado em poucos minutos. A escolha é julgamento de engenharia orientado ao objetivo do portfólio, não uma informação sobre critérios internos de contratação.

OrderOps é uma boa segunda opção: permite maior reaproveitamento da API pessoal e uma primeira integração potencialmente mais curta. Na comparação atual, sua principal evidência seria investigação de incidentes; personalização e melhoria por feedback exigiriam outro recorte de produto.

## Comparação sem pontuação artificial

| Critério | TasteLoop | OrderOps | Consequência |
| --- | --- | --- | --- |
| Recomendação, histórico e catálogo | Parte central | Não é o problema principal | Vantagem de TasteLoop para a demonstração desejada |
| Feedback e avaliação de preferência | Fluxo natural | Exigiria rótulos de diagnóstico e revisão de chamados | TasteLoop demonstra o ciclo completo com mais clareza |
| Reaproveitamento da API atual | Baixo; o modelo de dados é novo | Alto para consultar pedidos e interpretar erros | Vantagem de OrderOps em reaproveitamento |
| Necessidade de dados para medir qualidade | Alta; recomendação é subjetiva e esparsa | Média; alguns erros têm resposta conhecida | OrderOps tem referência correta mais fácil de estabelecer |
| Resultado visual e interação | Escolha, justificativa e mudança de preferências | Diagnóstico, evidências e próxima ação | TasteLoop permite uma demo compreensível a público técnico e não técnico |
| Exigência operacional | Catálogo, sessões e eventos | Logs, eventos e ambiente com falhas reproduzíveis | Ambos precisam de dados que ainda não existem nos repositórios |
| Evidência de ML | Ranking, representação de preferências e benchmark | Classificação e diagnóstico se acrescentados | TasteLoop permite um experimento mais direto de recomendação |
| Risco de escopo | Crescer para um marketplace | Crescer para uma plataforma de observabilidade | Recorte de v1 obrigatório em ambos |

## Achados da especificação anterior

| Prioridade | Lacuna encontrada | Correção adotada | Evidência de conclusão futura |
| --- | --- | --- | --- |
| P0 | Faixa de preço do restaurante não garante refeição dentro do orçamento | Recomendar oferta de uma refeição com preço e cotação de entrega | Teste com item barato e frete que ultrapassa o teto |
| P0 | Restrições não tinham autoridade técnica definida | Aplicadas no servidor e revalidadas na saída | Propriedades de orçamento, disponibilidade e IDs |
| P0 | A avaliação poderia atribuir ao LLM um ganho produzido pelo ranker | Três condições: popularidade, personalização e agente sobre a mesma personalização | Resultados separados por componente |
| P0 | O cliente poderia registrar eventos e pedidos como se fossem fatos comerciais | Eventos vinculados à sessão e à exposição; pedidos sempre simulados | Deduplicação e distinção explícita entre simulação e uso real |
| P0 | Identidade autorizada para ferramentas não estava fechada | Contexto de sessão injetado pelo servidor, fora dos argumentos do modelo | Tentativa de acesso a outra sessão bloqueada |
| P1 | Base histórica não tem preço em reais, frete e disponibilidade atuais | Base pública offline separada do catálogo sintético | Manifestos e resultados sem mistura das duas fontes |
| P1 | “Aprender” poderia significar atualização de perfil ou treino do modelo | Dois processos nomeados e versionados separadamente | Feedback muda perfil; relatório não alega retreinamento do LLM |
| P1 | Quantidade de chamadas e custo eram indefinidos | Limites agregados e orçamento reservado antes de chamadas | Contador, teste de interrupção e consumo real registrado |
| P1 | Exposição e viés de posição careciam de protocolo | Registrar lista exibida, posição e versão; sem inferir rejeição por ausência de clique | Eventos associados a recommendation_id |
| P1 | Agentes de desenvolvimento e da aplicação poderiam se confundir | Quatro papéis no Codex; um agente de produto | Configuração e diagramas separados |
| P1 | “Impacto” estava descrito apenas como intenção | Comparação, protocolo, comandos e relatório obrigatório | Resultado real ou ausência de ganho documentada |
| P2 | Arquitetura de implantação, versões e documentação estavam abertas | Um processo FastAPI, Docker e demo em CPU; versões resolvidas no primeiro lock | Instalação limpa e inicialização reproduzível |

P0 bloqueia a primeira demo; P1 bloqueia uma apresentação técnica completa; P2 precisa estar resolvido antes da entrega pública. Essas prioridades não são vulnerabilidades encontradas em código executável.

## Diferencial a construir

Não alegar novidade científica. Sistemas conversacionais de recomendação e agentes de investigação já existem. O valor próprio será reunir, em um recorte pequeno, orçamento com frete, catálogo consistente, explicações verificáveis, ciclo de eventos, avaliação por componente e registro de desenvolvimento assistido por IA.

## Propósito e mensagem

Propósito do portfólio: dar ao avaliador uma forma rápida de verificar o que o autor constrói, como pensa as decisões, como usa IA e como verifica o resultado.

Mensagem desejada: **“Consigo construir um produto de IA com integração de dados, limites de execução, comparação experimental e explicações técnicas que consigo defender.”**

Evidências dessa mensagem: execução reproduzível, uma decisão alterada por resultado observado, uma falha real tratada, consumo registrado e demonstração pelo próprio autor. Configurar agentes é parte do método; a competência será demonstrada pelo uso e pela revisão do trabalho.

## Limites e decisões adiadas de forma explícita

- Sem compras, pagamentos, múltiplos itens de carrinho ou integrações comerciais na v1.
- Sem RAG, banco vetorial, ajuste fino ou múltiplos agentes no produto na v1.
- Sem ranking pago ou publicidade; diversidade é medida, sem alegação de justiça comercial em escala.
- Acesso e saldo da API ainda não foram verificados. Não houve chamadas pagas nesta auditoria.
- Prazo de candidatura e disponibilidade diária não foram informados. O roteiro usa horas de foco e um limite de escopo.
- Publicação em GitHub e demo externa somente quando solicitada; esta entrega é local.

As [referências](07-references.md) mostram as fontes e o nível de inspeção de cada uma.
