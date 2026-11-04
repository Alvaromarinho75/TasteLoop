# Referências verificadas e limites

Consulta em 4 de novembro de 2026. READMEs e arquivos selecionados foram lidos; aplicações externas não foram executadas. Disponibilidade no GitHub não prova correção, segurança ou manutenção. Sem cópia de implementação nesta planta.

| Referência | O que já faz | O que aproveitar | Limite da inspeção |
| --- | --- | --- | --- |
| [Microsoft RecAI / InteRecAgent](https://github.com/microsoft/RecAI/tree/main/InteRecAgent) | Conversação com ferramentas de consulta, recuperação e ranking | Separação entre LLM e recomendador especializado | README e descrição dos módulos; exemplos antigos de SDK precisam de revisão |
| [Photon backend](https://github.com/oladimeji-balogun/photon-backend) | Recomendações explicadas sobre Yelp, FastAPI e LangGraph | Estratégias de falta de histórico e referência de organização | README e `src/agents/B/graph.py`; não foram reproduzidas suas métricas; licença de reutilização não verificada |
| [Recommenders](https://github.com/recommenders-team/recommenders) | Preparação, modelos, métricas e exemplos de recomendação | Protocolos e avaliação, sem incorporar todo o framework | README e trecho de `recommenders/evaluation/python_evaluation.py` |
| [HolmesGPT](https://github.com/HolmesGPT/holmesgpt) | Investigação de incidentes usando ferramentas de observabilidade | Referência para a alternativa OrderOps e controle do contexto | README; não há comparação experimental com nosso projeto |
| [Delivery Hero DHRD](https://github.com/deliveryhero/dh-reco-dataset) | Dataset de pedidos de delivery para pesquisa | Extensão mais próxima de eventos reais na v2 | README; dados não baixados; descrição informa MIT, arquivos e condições devem ser confirmados na ingestão |

Leituras rastreáveis: [InteRecAgent README](https://github.com/microsoft/RecAI/blob/main/InteRecAgent/README.md), [Photon graph](https://github.com/oladimeji-balogun/photon-backend/blob/main/src/agents/B/graph.py), [métricas de Recommenders](https://github.com/recommenders-team/recommenders/blob/main/recommenders/evaluation/python_evaluation.py). Blobs observados respectivamente: não registrado nesta planta; `63acecb499f53a1906f4a1356e59adb3163935e4`; `1c2a9337d777f53dfd4fa78b328480dc186d2c3e`. Para o primeiro, usar a URL e registrar o commit efetivo se houver reutilização.

## Dados e método

- [UCI Restaurant & consumer data](https://archive.ics.uci.edu/dataset/232/restaurant%2Bconsumer%2Bdata): base histórica pequena, avaliações e atributos, ausências e licença CC BY 4.0. Não fornece o catálogo brasileiro da demo.
- [Google: arquitetura de recomendação](https://developers.google.com/machine-learning/recommendation/overview/types): candidatos, pontuação e reordenação.
- [Google: conteúdo](https://developers.google.com/machine-learning/recommendation/content-based/basics): recomendação por atributos e preferências.
- [Google: scoring](https://developers.google.com/machine-learning/recommendation/dnn/scoring): objetivos de otimização e posição.
- [Apple: machine learning](https://developer.apple.com/design/human-interface-guidelines/machine-learning/): feedback indireto, variedade e controle.
- [OWASP: prompt injection](https://genai.owasp.org/llmrisk/llm01-prompt-injection/): conteúdo externo não deve alterar instruções ou permissões.
- [Anthropic: ferramentas para agentes](https://www.anthropic.com/research/writing-tools-for-agents): contratos, avaliação e métricas.

## Codex, API e implantação

- [Subagentes](https://learn.chatgpt.com/docs/agent-configuration/subagents): TOMLs independentes, herança de permissões, modelos e consumo adicional.
- [Configuração](https://learn.chatgpt.com/docs/config-file/config-basic): escopo local e confiança no projeto.
- [Referência de configuração](https://learn.chatgpt.com/docs/config-file/config-reference): campos e precedência.
- [Comandos](https://learn.chatgpt.com/docs/developer-commands?surface=cli): `exec --json` e consumo exportável.
- [Docs MCP](https://developers.openai.com/learn/docs-mcp): documentação somente leitura.
- [OpenAI Developers](https://developers.openai.com/learn/developers-codex-plugin): plugin oficial de desenvolvimento com API.
- [Modelos](https://developers.openai.com/api/docs/models), [Luna](https://developers.openai.com/api/docs/models/gpt-6-luna), [Sol](https://developers.openai.com/api/docs/models/gpt-6.1-sol), [preços](https://developers.openai.com/api/docs/pricing): seleção e orçamento datados.
- [Function calling](https://developers.openai.com/api/docs/guides/function-calling), [Structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs): contratos estritos; ainda exigir validação de negócio.
- [Docker Spaces](https://huggingface.co/docs/hub/spaces-sdks-docker): alternativa de implantação de demo; conta e capacidade ainda não verificadas.

## Guia de plugins recebido

O guia é material de terceiros, não documentação normativa. A verificação do catálogo encontrou OpenAI Developers, Context7 e Supabase como disponíveis e não instalados; GitHub e navegador já têm ferramentas disponíveis na sessão. HOL Guard e Strix não foram encontrados na busca. Buscas são limitadas: ausência de resultado não prova inexistência universal.

Não foi confirmado que “Context.ai” seja Context7, que “Suia” seja a identidade do plugin Supabase ou que os plugins descritos garantam segurança e ausência de alucinação. Os links de vídeos e listas recebidos não fundamentam as configurações técnicas desta planta. A decisão de seleção está no [fluxo de Codex](04-codex-workflow.md).
