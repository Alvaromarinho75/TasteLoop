# TasteLoop

**Recomendações de refeições com contexto, evidências e feedback.**

Projeto de portfólio em fase de planejamento. A planta está pronta; a aplicação e os experimentos ainda serão construídos. Não há métricas de produto obtidas nesta etapa.

> “Quero jantar por até R$ 40, incluindo a entrega. Prefiro algo vegetariano, em até 35 minutos, e quero variar.”

TasteLoop combinará um agente conversacional com um recomendador testável e regras de back-end. As sugestões terão preço total e razões verificáveis. O feedback permitirá ajustar a personalização e comparar versões.

## O que este projeto pretende demonstrar

- Transformar uma necessidade em contratos e critérios de aceite.
- Integrar catálogo, preferências, histórico e eventos com acesso delimitado.
- Diferenciar interpretação por LLM, ranking e validação determinística.
- Comparar soluções com os mesmos dados e registrar custo, erros e limitações.
- Trabalhar com Codex e agentes especializados, mantendo revisão humana e autoria das decisões.

## Planta de engenharia

| Documento | Decisão principal |
| --- | --- |
| [Auditoria](docs/01-audit-decision.md) | TasteLoop priorizado após comparação com OrderOps |
| [Arquitetura](docs/02-architecture.md) | Um agente, ferramentas limitadas e recomendação de ofertas com preço total |
| [Execução e avaliações](docs/03-roadmap-evaluation.md) | Etapas com critérios de saída e três condições de comparação |
| [Desenvolvimento com Codex](docs/04-codex-workflow.md) | Modelos, esforço, papéis, ferramentas e configuração local |
| [Tokens e orçamento](docs/05-token-budget.md) | Contagem por execução e limites de chamadas |
| [Apresentação](docs/06-portfolio-evidence.md) | Evidências, roteiro de demo e participação do autor |
| [Referências](docs/07-references.md) | Projetos relacionados, dados e documentação oficial |

Prompts estão em [prompts/](prompts/), contratos de exemplo em [contracts/](contracts/) e configurações propostas em [.codex/](.codex/). O [AGENTS.md](AGENTS.md) define o modo de trabalho no repositório.

## Conferir a planta

Com Python 3.12 ou superior:

```sh
python scripts/validate_plan.py
```

O comando valida os arquivos de planejamento e a consistência das configurações. Ele não executa a aplicação, não testa a qualidade dos modelos e não realiza chamadas à API.

## Próxima entrega

Domínio e catálogo reproduzível, seguido de uma recomendação por formulário com filtros de orçamento, disponibilidade e entrega. A camada conversacional entra depois que esse caminho puder ser testado de ponta a ponta.
