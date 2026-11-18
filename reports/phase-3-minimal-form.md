# Fase 3 — T6 · Formulário mínimo

Implementação em 17/11/2026. Aprovação definitiva e encerramento local em
18/11/2026 após as correções e o parecer independente. Base T5 aprovada e publicada em
`63b0c653244d79dcc60de17aade12792f92cf6e7`. A T7 ainda não foi iniciada.

## Interface e decisões

- `GET /` serve HTML em português, CSS e JavaScript locais. O visitante escolhe
  um perfil fictício para uma nova sessão ou recupera o perfil e o CSRF por
  `GET /api/session`. O cookie HttpOnly fica a cargo do navegador. O token CSRF
  permanece em memória. A navegação não escreve cookies. O formulário recupera
  uma credencial inválida somente quando o visitante inicia uma nova sessão.
- A área da sessão vem do snapshot vinculado. Orçamento e ETA em branco herdam
  os limites do perfil. O orçamento em reais vira centavos inteiros exatos e a
  dieta obrigatória do perfil fica marcada e travada. As categorias declaradas
  são exibidas a partir do perfil. Os controles afetam apenas a consulta.
- Comparar usa um único `POST /api/recommendations` com `policy=compare`.
  A API continua responsável pela elegibilidade, contexto, ordenação, projeção,
  fallback e razões. A página exibe o contexto efetivo, o estado de cada
  política, até três ofertas servidas por política, item, frete, total, ETA e
  razões. A popularidade artificial e os scores heurísticos são identificados.
- O HTML usa escape automático. O JavaScript cria elementos e usa `textContent`
  para texto vindo do servidor. A política de conteúdo permite recursos da
  mesma origem e bloqueia scripts inline, enquadramento e envios nativos de
  formulário. As rotas e regras da API T5 continuam as mesmas.

## Verificações da implementação inicial

- A rodada dirigida de interface, recomendações e sessão passou com **86
  testes**. A suíte completa passou com **397 testes**.
- Na primeira versão, três testes ASGI verificaram escape de nome fictício e
  recursos locais, recuperação de sessão ligada a outro snapshot e o tratamento
  do cookie vencido. A seção de recuperação registra o comportamento atual.
- Fluxo real em **Chrome 157.0.8103.79**, sem janela, com Uvicorn e SQLite
  temporários em loopback. Confirmou criação e recuperação após recarga,
  carregamento, cookie HttpOnly, CSRF e uma única requisição para A/B, três
  ofertas por política, ordem personalizada de B e texto de catálogo literal.
  Com teclado, o foco ficou visível e Espaço abriu as razões. O layout foi
  inspecionado a 1280 e 390 px, sem rolagem horizontal a 390 px.
- O mesmo fluxo confirmou campo inválido sem envio, orçamento zero com resultado
  vazio, valor de 64 bits preservado até a exibição, falha sanitizada de fixture,
  expiração seguida de nova sessão e fallback de B com uma categoria fictícia
  não reconhecida. Os pedidos observados na página ficaram no servidor local.
- Ruff check e formatação, verificação sintática do JavaScript, validação do
  plano e verificações do diff Git passaram.

## Correção de criação de sessão no Firefox 160

Antes de editar, reproduzimos a falha no Firefox **160.0** com perfil temporário,
Uvicorn e SQLite em `127.0.0.1` com porta efêmera. Ao clicar em **Iniciar sessão**,
o `POST /api/session` enviou `Origin: null`, `Sec-Fetch-Site: same-origin` e
`Sec-Fetch-Mode: same-origin`. A API retornou `403 Origin rejected`.

O `fetch` do formulário usa `mode: "same-origin"` e herda a política do
documento. Para mutações nesse modo, `no-referrer` pode serializar `Origin`
como `null`. No mesmo servidor, ainda antes da edição, a troca isolada do
cabeçalho de `GET /` fez o Firefox enviar a origem exata configurada. A sessão
retornou `201` e a comparação A/B retornou `200`.
[Regra de serialização de Origin do Fetch](https://fetch.spec.whatwg.org/#origin-header).

A correção aplica `Referrer-Policy: same-origin` ao HTML de `GET /`, permitindo
referência apenas na própria origem. As respostas da API continuam com
`no-referrer` e `no-store`. A origem exata continua obrigatória em mutações,
assim como autenticação e CSRF nos fluxos que os exigem. Com o código corrigido,
o Firefox repetiu a criação (`201`) e a comparação (`200`) sem sobrescrever
cabeçalhos no servidor de teste. Os testes ASGI verificam
a diferença de cabeçalhos e a rejeição de origem ausente, `null` ou divergente
em criação, recomendação e encerramento, mesmo com metadados de mesma origem
e, para a sessão já criada, cookie e CSRF válidos.

Após a correção, passaram 89 testes dirigidos e 400 na suíte completa. Ruff,
formatação, sintaxe JavaScript, validação do plano e verificações Git passaram.

## Recuperação entre abas e foco

O reviewer demonstrou que uma resposta atrasada de `GET /` com `Max-Age=0`
podia remover o cookie de uma sessão recém-criada em outra aba. Antes da
correção, os dois testes HTTP que exigem navegação sem `Set-Cookie` falharam.
O Firefox também reproduziu o foco em `body` depois de concluir uma consulta.

- `GET /` deixa o cookie intacto, mesmo com credencial vencida ou revogada. O
  formulário inicia ou recupera a sessão explicitamente no endpoint interno
  `POST /api/session/recover`. A rota exige Origin exato, compartilha o limite
  de criação e recusa substituição quando há sessão válida. Com uma sessão
  válida, as verificações de autenticação e HMAC/CSRF antecedem o conflito.
  Um cookie ausente, inválido ou revogado não autoriza acesso a nenhum perfil.
  A nova sessão recebe um cookie HttpOnly próprio. O contrato público da T5
  permanece igual.
- Web Locks serializa os envios do formulário entre abas cooperantes da mesma
  origem. A segunda aba relê a sessão dentro do lock e reutiliza a credencial
  que encontrou. Para criar uma sessão, a interface requer um contexto seguro
  com Web Locks. A coordenação não cobre clientes que chamem a API diretamente.
  [Web Locks API](https://w3c.github.io/web-locks/).
- Uma consulta bem-sucedida encaminha o foco perdido para o título de
  resultados. Em falha recuperável ele volta ao botão, e em expiração vai para
  o link de recarga. Se o foco foi movido para outro controle enquanto a
  requisição estava pendente, o formulário preserva essa escolha no fluxo de
  sucesso ou erro recuperável.

O teste opcional em Firefox 160 usa o navegador instalado, um perfil temporário
e um servidor local. Exercita duas abas tentando recuperar antes de a primeira
resposta chegar e uma navegação cujo cabeçalho é retido até a emissão do novo
cookie. Em ambos os casos, uma única recuperação cria a sessão. O teste
confere a recarga e a abertura de outra aba, uma única requisição `compare`, a
ordem visível de B (`17`, `05`, `59`) e o foco após sucesso e falha recuperável.
O reviewer reexecutou esse teste em Firefox real e deu parecer favorável ao
encerramento. O autor aprovou definitivamente a T6 em 18/11/2026.

Resultado final da correção: **9 testes dirigidos passaram**, incluindo o
Firefox opt-in. Na suíte habitual, **402 passaram e 1 foi pulado**, o próprio
teste que requer opt-in. Ruff, formatação, sintaxe JavaScript, validação do
plano e verificações Git passaram.

No encerramento formal, a suíte foi repetida com **402 aprovados e 1 opt-in
pulado**, seguida dos **9 testes dirigidos aprovados**, incluindo Firefox real.
A inspeção dos 13 arquivos da entrega não identificou segredos, bancos de dados,
caches ou arquivos privados. A conclusão foi registrada em commit local na
branch `codex/phase-3-contracts-protocol`.

## Reprodução e limites

Use o [guia local](../README.md#fase-3--t6-formulário-local) com o catálogo
seed 42. Os testes automatizados ASGI estão em `tests/test_demo_http.py`.

O formulário requer JavaScript. Para exibir números acima do limite seguro de
`Number`, o navegador precisa fornecer o texto original dos números ao parser
JSON. Se esse recurso estiver ausente, a página apresenta erro em vez de mostrar
um valor arredondado. A verificação incluiu Chrome e o fluxo principal no
Firefox 160. Leitor de tela, outros navegadores e TLS real ficaram fora da
verificação. Sem novas dependências ou serviços obrigatórios. Gasto adicional
de R$ 0.
