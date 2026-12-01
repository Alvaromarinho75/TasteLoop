# TasteLoop — roteiro de gravação

**Duração prevista: 2 minutos.** Abra a demo local com um
[banco descartável](../README.md#iniciar-a-demo-no-windows). Prepare o
[relatório do 6B](../reports/phase-6-evaluation.md#a--b--ranking-de-restaurantes)
na tabela A × B. Comece em uma janela privativa do Firefox. Para o corte
de 0:55, feche todas as janelas privativas e abra outra para limpar a sessão.

| Tempo | Ação na tela | Fala sugerida |
| --- | --- | --- |
| 0:00–0:15 | Selecione **Rapidez ficticia**, clique em **Iniciar sessão** e abra **Conversa offline por regras**. | “Esta é a demo local do TasteLoop, com um catálogo fictício. Dá para buscar refeições por formulário ou por conversa.” |
| 0:15–0:35 | Envie **Até 30, no Norte**. Pause na pergunta. Responda **30 min**. Mostre **Norte**, **R$ 50,00** com entrega e as ofertas **05, 20, 51**. | “Trinta pode ser preço ou prazo. O sistema pede esclarecimento. Quando digo ‘30 min’, ele mantém o Norte e o orçamento de cinquenta reais do perfil.” |
| 0:35–0:55 | Clique em **Voltar ao formulário A/B**. Use **Norte**, prazo **30**, orçamento em branco e **Comparar A e B**. Clique em **Consultar ofertas** e mostre a lista **B · Personalização**. | “Com os mesmos filtros, B devolve as mesmas refeições 05, 20 e 51, na mesma ordem. A conversa chama o mesmo recomendador de B.” |
| 0:55–1:25 | Corte para a **sessão nova**, com o mesmo perfil e filtros. Em B, mostre **Refeicao individual ficticia 51**, **B · 3º lugar**. Clique em **Gostei**, pause no recibo **Peso por categoria: +1** e clique em **Consultar novamente**. Mostre a mensagem **passou do 3º para o 2º lugar**. | “Em uma sessão nova, a refeição 51 começa em terceiro. O recibo confirma o ‘Gostei’ e o peso mais um. Na nova consulta, B passa a mostrar 05, 51 e 22. A ordem da lista A ficou igual.” |
| 1:25–1:42 | Mantenha o resultado B na tela ou mostre o título **Conversa offline por regras**. | “Eu decidi usar regras offline e reutilizar o recomendador B. O Codex ajudou a implementar o fluxo e a escrever o teste de paridade. A conversa funciona por regras e roda sem chamadas a uma API de IA.” |
| 1:42–2:00 | Mostre a tabela **A × B — ranking de restaurantes**. Destaque cobertura, NDCG@5 e Recall@5. | “Na avaliação offline do 6B com a UCI, a personalização ampliou a cobertura de 12 para 69 restaurantes, entre 130. A popularidade pontuou melhor em NDCG e Recall no top 5. Mais cobertura, neste teste, veio com menor acerto nas notas observadas.” |

Os nomes sem acento na tabela são os do catálogo sintético mostrado na
interface. Para citar os valores do relatório, use A **0,114 / 0,200**
e B **0,061 / 0,081**, respectivamente para NDCG@5 e Recall@5.
A medição do 6B compara políticas na base UCI. O movimento da oferta 51
demonstra o feedback no catálogo fictício.

A Fase 7 registrou **549 testes aprovados** no PowerShell do autor com
`python scripts/check.py ui`, incluindo os fluxos no Firefox desktop e
em viewport emulada de 390 × 844 px CSS. Na preparação da Fase 8, o Codex
subiu a aplicação em uma cópia limpa com banco temporário e reproduziu os
resultados por HTTP. O ensaio pessoal do autor no Windows e a gravação
aguardam confirmação.
