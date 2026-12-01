# Codex, agentes, plugins e contexto

Configurações preparadas para projeto local confiável. Sintaxe pode ser verificada nesta planta; o carregamento efetivo deve ser conferido ao abrir TasteLoop como projeto no Codex e iniciar uma sessão. A CLI não foi encontrada no PATH nesta auditoria. Configuração global, permissões gerenciadas e instalações não foram alteradas.

## Modelos e papéis

| Papel | Modelo | Esforço | Responsabilidade |
| --- | --- | --- | --- |
| Coordenador principal | gpt-6.2-sol (seleção na sessão) | medium | Implementação do bloco, integração, decisões e fechamento |
| researcher | gpt-6-luna | high | Documentação e exploração delimitada, com fontes |
| builder | gpt-6.1-sol | medium | Implementação de uma fatia e testes pertinentes |
| evaluator | gpt-6.1-sol | high | Dados, protocolo, métricas e falhas dos verificadores |
| reviewer | gpt-6.1-sol | high | Revisão independente de correção, permissões e regressões |

Luna/low para tarefas mecânicas pequenas pode ser selecionado explicitamente no chat; tarefas ambíguas ou revisões complexas justificam high. Não usar max/ultra como padrão. Modelo e esforço são escolhidos pela tarefa e pelos resultados, não por títulos de “especialista”. O catálogo local consultado lista Sol e Luna, mas isso não confirma saldo da API do produto.

## Arquivos

- `.codex/config.toml`: padrão do projeto, limite de dois subagentes simultâneos e Docs MCP.
- `.codex/agents/*.toml`: arquivos independentes, com nome, descrição, modelo, esforço e instruções.
- `AGENTS.md`: convenções duráveis e verificações, curto para reduzir carga repetida.
- `PLANS.md`: estado dos marcos; nome escolhido pelo projeto, não um mecanismo mágico de execução.
- `prompts/development/`: comandos reproduzíveis para tarefas delimitadas.

As configurações seguem o manual oficial consultado em 4/11/2026. Agentes herdam permissões, provedor e MCP do pai. “Não editar” nas instruções é uma convenção; não cria um sandbox somente leitura. O papel não recebe uma elevação de permissão por existir em TOML. Evitar flags que desativem sandbox ou aprovações.

## Como usar

1. Abrir a pasta TasteLoop como projeto no Codex; revisar e confiar no próprio projeto quando o cliente solicitar.
2. Começar uma sessão no projeto para conferir modelo, esforço e agentes carregados. Se o cliente não reconhecer o limite ou os agentes, conferir versão e documentação; não enfraquecer controles para compensar.
3. Autorizar um bloco por resultado demonstrável. Incluir implementação, testes, revisão e correções do mesmo escopo. Usar o quadro atual de PLANS.md e carregar o protocolo e o código afetado sob demanda.
4. Acionar papéis por pedido explícito. Exemplo: “Use researcher para confirmar o contrato da biblioteca e evaluator para revisar o protocolo. Ambos sem editar. Aguarde os dois e consolide as decisões.”
5. Manter um escritor por vez. Reviewer recebe diff, critérios e código diretamente, sem depender apenas do resumo do builder. Apenas o coordenador integra e faz commits.
6. Atualizar PLANS.md em mudança de fase, falha relevante ou decisão. Não reescrever o plano a cada edição pequena.

Para o piloto 4A/4B, selecionar GPT-6.2 Sol com esforço médio no chat do projeto.
Os TOML do projeto e do builder ainda declaram 6.1 Sol. A seleção na sessão vale
para o escritor principal. Se a CLI estiver instalada, uma alternativa é
`codex -C . -m gpt-6.2-sol -c model_reasoning_effort=medium`.
O escritor roda as verificações do bloco. O reviewer recebe critérios e diff,
incluindo arquivos novos, e o escritor trata os achados na mesma autorização.
Usar evaluator para uma questão concreta de avaliação e researcher para uma
dúvida documental delimitada. A automação local está no [README](../README.md).

## Plugins: verificação do guia recebido

Catálogo consultado em 4/11/2026. Busca não é inventário exaustivo de todas as contas.

| Item | Verificação / decisão |
| --- | --- |
| GitHub | Ferramentas já disponíveis e usadas para ler referências. Usar para código, issues e revisão quando publicarmos |
| OpenAI Developers | Encontrado no catálogo, ainda não instalado. Recomendado para etapa de API; Docs MCP/skill já permitem pesquisa oficial |
| Context.ai | O nome pesquisado retornou Context7; não tratá-los como o mesmo serviço. Context7 existe no catálogo, não instalado; opcional se consultas a bibliotecas se tornarem repetitivas |
| Playwright / Browser | Navegador e automação já disponíveis nesta sessão. Playwright também é uma biblioteca de testes; o nome não implica plugin instalado nem navegador em nuvem com acesso automático ao localhost |
| HOL Guard / Strix | Não encontrados na busca do catálogo. Não adotar as garantias descritas no guia; verificar fornecedor/identidade antes de considerar |
| Supabase / Suia | Supabase encontrado, não instalado; “Suia” não foi confirmado como identidade equivalente. Fora da v1, que usa SQLite |
| Wolfram / Skill.dev AI | Identidades exatas não confirmadas na busca agrupada; fora do escopo atual. NumPy/scikit-learn e diagramas próprios são suficientes |

Não instalar uma lista de plugins para decorar o portfólio. Adicionar uma integração quando existir uma tarefa concreta, com permissões e benefício verificáveis. Segurança usa controles da plataforma, limites de acesso, revisão e testes; não uma promessa de antivírus que “garante” comandos seguros.

## Correções sobre tokens e skills

- Skills carregam instruções quando utilizadas; não têm custo zero. A vantagem é consistência, reutilização e carregamento seletivo. AGENTS.md é melhor para regras permanentes curtas.
- ChatGPT comum e Codex têm limites e políticas de uso próprios. Não há evidência para afirmar que transferir arquitetura para outro chat sempre custa menos. Resumos enxutos e documentos locais ajudam sem exigir troca de produto.
- Subagentes fazem trabalho próprio e podem ampliar consumo. Usar dois em paralelo para leituras independentes; não repetir toda a análise em três agentes por rotina.
- Comparar duas soluções só quando houver hipótese, conjunto de testes e critério objetivos. Um “juiz” LLM pode sugerir revisão, mas testes, métricas e decisão humana determinam a escolha. “Invocar mentalmente” personagens não demonstra execução multiagente.
- Acesso a documentação reduz erros de versão; não impede toda alucinação. Confirmar APIs e testar integração.

## Skills futuras

Não criar skills por antecipação. Após duas ou três repetições estáveis, considerar um fluxo reutilizável de avaliação ou revisão de evidências. O projeto já oferece prompts e regras versionados. Evitar regras como “sempre três testes”, que substituem análise de risco por quantidade arbitrária.

Fontes: [subagentes](https://learn.chatgpt.com/docs/agent-configuration/subagents), [configuração](https://learn.chatgpt.com/docs/config-file/config-basic), [Docs MCP](https://developers.openai.com/learn/docs-mcp), [OpenAI Developers](https://developers.openai.com/learn/developers-codex-plugin). As fontes de terceiros recebidas não foram usadas para estabelecer comportamento oficial.
