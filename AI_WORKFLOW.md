# Como desenvolvemos o TasteLoop com o Codex

Álvaro Marinho dirigiu os blocos e definiu o que cada entrega precisava
demonstrar. O Codex implementou o código e os testes. Um subagente revisor
examinou as mudanças em modo somente leitura e reconferiu as correções.
Na demo, a conversa funciona offline por regras determinísticas.

## Fase 4 — Esclarecer antes de recomendar

- **Pedido do autor.** Reutilizar o recomendador B na conversa e demonstrar
  “Até 30, no Norte” seguido de “30 min”.
- **Implementação e teste.** O Codex fez o primeiro turno guardar Norte e
  pedir esclarecimento entre orçamento e prazo. O segundo confirma 30 minutos
  e herda o teto de R$ 50 do perfil. No teste HTTP com **Rapidez fictícia**,
  C e B direto tiveram 10 candidatas e exibiram `offer-005`, `offer-020` e
  `offer-051` na mesma ordem. [Serviço de conversa](src/tasteloop/conversations.py) · [Teste HTTP](tests/test_conversation_http.py)
- **Revisão.** O revisor encontrou uma janela em que o perfil podia mudar
  entre a leitura final e a publicação do turno. O Codex passou a coordenar
  essas operações no `SessionStore` compartilhado. Um teste verificou que
  a escrita do perfil aguarda a publicação, e o revisor reconferiu a correção.
  [Testes de serviço](tests/test_conversations.py) · [Registro 4A/4B](PLANS.md#plano-de-trabalho-de-30112026)

## Fase 5 — Aplicar o feedback uma única vez

- **Pedido do autor.** Mostrar como o feedback sobre uma oferta exibida muda
  a próxima recomendação e garantir um único efeito em reenvios concorrentes.
- **Implementação.** O Codex vinculou o feedback à oferta da lista e confirmou
  o evento e a atualização do perfil na mesma transação. Com **Rapidez fictícia**,
  Norte e prazo de 30 minutos, um **Gostei** em `offer-051` elevou o peso da
  cozinha brasileira de 0 para +1. B mudou de `005 → 020 → 051` para
  `005 → 051 → 022`. A e as listas da segunda sessão mantiveram a ordem.
  [Serviço de feedback](src/tasteloop/feedback.py)
- **Teste e revisão.** O teste reenviou o mesmo ID por duas conexões SQLite
  concorrentes e confirmou recibos idênticos, um evento persistido e um
  incremento da versão do perfil. O revisor também reproduziu
  a gravação de uma exposição para um turno expirado. O Codex passou a
  validar a reserva e o prazo antes da gravação. O teste de regressão passou
  na revisão de retorno. [Testes de feedback](tests/test_feedback.py) · [Registro da Fase 5](PLANS.md#evidência-da-fase-5--feedback-no-checkout-local)

## Fase 6A — Detectar omissões na comparação B × C

- **Pedido do autor.** Congelar as regras antes de medir, incluindo os
  critérios de paridade e a divisão dos cenários por família de formulação.
- **Achado do revisor.** O verificador conferia se as ofertas devolvidas eram
  elegíveis. Se B e C omitissem a mesma oferta elegível, a paridade poderia
  passar apesar da omissão.
- **Correção e evidência.** O Codex passou a calcular o conjunto completo
  de elegíveis a partir do catálogo e dos filtros, independentemente do
  ranking. Uma inclusão indevida conta como ocorrência insegura e uma
  omissão reprova o caso. O revisor reconferiu a correção e encerrou sem
  bloqueios. Dez testes dirigidos passaram com dados artificiais e cenários
  de desenvolvimento. [Verificador](src/tasteloop/conversation_evaluation.py) · [Testes](tests/test_evaluation.py) · [Protocolo congelado](docs/10-evaluation-protocol.md)

A suíte complementar em processo do 6A teve **545 testes aprovados e dois
testes Firefox pulados**. O comando oficial `python scripts/check.py full`
passou Ruff, formatação, validação documental e checagem do diff. A sondagem
de loopback do asyncio no Windows bloqueou a etapa pytest desse comando.
O Firefox real estava pendente no fechamento do 6A. A validação foi
concluída na [Fase 7](PLANS.md#fase-7--concluída-em-01122026). A medição
com a base UCI e os cenários reservados foi executada no 6B. [Registro do congelamento e das verificações](PLANS.md#fase-6a--protocolo-congelado-em-01122026)

## Fase 6B — Manter o resultado desfavorável à personalização

O autor pediu a primeira medição sob as regras congeladas e solicitou que
uma eventual derrota de B fosse explicada. O Codex preservou o resultado
original e manteve os denominadores predefinidos. A personalização trocou
restaurantes no top 5 de 102 dos 115 usuários. A cobertura subiu de 12 para
69 restaurantes, enquanto NDCG@5, Recall@5 e diversidade por lista caíram.
O revisor recalculou A × B com uma implementação separada e reproduziu o
JSON reservado de B × C. O resultado sustenta uma troca entre cobertura
e acerto observado neste split. [Relatório da primeira medição](reports/phase-6-evaluation.md)
