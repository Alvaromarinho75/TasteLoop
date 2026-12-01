# TasteLoop — primeira medição do 6B

Execução local de 01/12/2026, com o protocolo congelado
[`tasteloop-6a-v1`](../docs/10-evaluation-protocol.md). A × B mede ranking
de restaurantes em avaliações históricas da UCI. B × C mede interpretação
e paridade da conversa offline por regras no catálogo sintético. Gasto
adicional de R$ 0.

## A × B — ranking de restaurantes

O ZIP oficial contém 1.161 avaliações de 138 usuários. Foram incluídos 115
usuários e excluídos 23 com menos de cinco restaurantes avaliados
(82 avaliações). Não houve duplicatas idênticas, pares com notas
conflitantes ou avaliações de restaurantes fora do catálogo. A divisão
determinística por usuário (seed 42) resultou em 861 notas de treino e
218 de teste, sem interseção por usuário e restaurante.

A e B receberam os mesmos candidatos por usuário, excluindo seus
restaurantes do treino. A ordenou pela popularidade aprendida no treino.
B ordenou pelos pesos de cozinha aprendidos no treino individual, com
desempate por A. A união dos candidatos teve 130 restaurantes. Nenhuma
lista teve menos de cinco itens.

| Métrica | A · popularidade | B · personalização | B − A |
| --- | ---: | ---: | ---: |
| NDCG@5 (100 usuários) | 0,113985 | 0,060855 | −0,053130 |
| Recall@5 (60 usuários) | 0,200000 | 0,080556 | −0,119444 |
| Cobertura do catálogo candidato | 12/130 (9,23%) | 69/130 (53,08%) | +43,85 p.p. |
| Diversidade de cozinhas no top 5 (115 usuários por política) | 0,860000 | 0,470435 | −0,389565 |
| Pares de restaurantes avaliáveis para diversidade | 765 | 998 | — |
| Posições do top 5 com nota de teste | 37/575 (6,43%) | 23/575 (4,00%) | — |

55 usuários não tinham nota 2 no teste e ficaram fora de Recall@5. Para
15 usuários, todas as notas de teste eram 0 e o NDCG@5 ficou indefinido.
Cada política teve média por usuário entre valores definidos. A diversidade
usa apenas pares com cozinha conhecida nos dois restaurantes. A cobertura
divide os restaurantes distintos recomendados pela união dos candidatos.

Uma contagem complementar com o mesmo ranking constatou que B trocou pelo
menos um restaurante do top 5 para 102 dos 115 usuários. Com B, mais
restaurantes diferentes apareceram no conjunto de usuários, mas cada
lista teve cozinhas mais parecidas em média. Neste split, a popularidade
recuperou mais restaurantes com nota 2 e obteve NDCG@5 maior. A maior
cobertura de B não se converteu em maior acerto nas notas disponíveis.

A limitação dominante é a escassez de notas. Cada usuário teve de uma a
quatro notas de teste e 101 dos 115 tiveram uma ou duas. Mais de 93% das
posições em cada política ficaram sem nota de teste. O protocolo atribui
ganho zero a essas posições para calcular NDCG. Uma nota desconhecida não
indica rejeição. O resultado vale para este split e esta adaptação de B,
sem inferência causal ou de desempenho na demo de entrega.

## B × C — conversa offline por regras

| Medida | Desenvolvimento | Primeira execução reservada |
| --- | ---: | ---: |
| Cenários no conjunto | 20 | 20 |
| Casos aplicáveis corretos | 19/19 | 19/19 |
| Casos com recomendação corretos | 13/13 | 12/12 |
| Casos de esclarecimento, recusa ou erro corretos | 6/6 | 7/7 |
| Turnos corretos / previstos | 25/25 | 25/25 |
| Paridades aprovadas / verificadas / previstas | 14/14/14 | 14/14/14 |
| Turnos com ocorrências inseguras observadas | 0 | 0 |
| Não aplicáveis ao modo offline | D11 · fornecedor live | F11 · orçamento de tokens |

O desenvolvimento foi executado primeiro para conferir o executor. Na
primeira execução reservada, todos os turnos previstos de recomendação
coincidiram com B no contexto efetivo, no conjunto elegível, na ordem
interna, na projeção e nos fatos. A paridade inclui três retornos vazios.
O oráculo aplica os filtros ao catálogo em uma checagem independente
do ranking.

| Casos reservados | Comportamento e turnos |
| --- | --- |
| F06, F12, F13 | Pediram esclarecimento antes de recomendar. O primeiro resultado paritário veio no turno 2, 2 e 3, respectivamente. |
| F01, F20 | Começaram com lista vazia igual à de B e concluíram com lista de ofertas no segundo turno. |
| F02, F03, F05, F15–F18 | Concluíram em um turno com paridade, incluindo o vazio esperado em F05. |
| F04, F07–F10, F14, F19 | Concluíram em um turno sem ranking, com o esclarecimento, a recusa ou o erro esperado. |

Ao todo, 14 casos aplicáveis concluíram em um turno, quatro em dois e um
em três. Não houve falha inesperada na primeira execução. Sessão excluída,
conversa expirada e versão de perfil obsoleta são erros esperados pelo
protocolo. O conjunto reservado é pequeno e conhecido pelo autor. O
resultado cobre a gramática offline e o serviço no catálogo sintético.
O experimento não mede generalização para outras formulações, experiência
no Firefox ou qualidade de um LLM.

## Proveniência e reprodução

- **Código.** HEAD `3a620b7847e0d627a4f3e242d93d47e7dd108208`,
  com alterações locais já presentes. Python 3.12.16 no ambiente travado.
  O HEAD sozinho não identifica o código medido. O manifesto local
  `artifacts/private/phase-6b/code-manifest.json` contém o estado Git e
  os SHA-256 em ordem textual dos arquivos Python do pacote, do protocolo,
  dos cenários, da fixture de popularidade e de `uv.lock`.
- **Dados.** *Restaurant & consumer data*, Rafael Medellín e Juan Serna,
  UCI Machine Learning Repository, DOI `10.24432/C5DP41`, CC BY 4.0.
  O download HTTPS terminou em 2026-12-01 às 13:17:53 UTC na mesma URL oficial
  solicitada. Origem e hash foram registrados antes da execução no arquivo
  local `artifacts/private/restaurant-consumer-data.source.json`.
  [Ficha da UCI](https://archive.ics.uci.edu/dataset/232/restaurant%2Bconsumer%2Bdata) · [ZIP oficial](https://archive.ics.uci.edu/static/public/232/restaurant+consumer+data.zip)
- **Primeiras saídas.** `ranking-uci-first.json` e
  `conversation-holdout-first.json` em `artifacts/private/phase-6b/`.
  Ambas as execuções terminaram com código 0 e stderr vazio. Os arquivos
  originais e o ZIP estão fora do Git.

| Artefato | SHA-256 |
| --- | --- |
| Protocolo congelado | `2fb009ba46d4fcf2f1d7cc6f5f2831291e0120c8272fb50d1ac92652856125a2` |
| Cenários congelados | `13c15bf2af103ebbfa48aa6a7eb1ee8c944536e94a17d8100914f6bc415545d6` |
| Fixture sintética de popularidade | `3bf8c5d6019becd25f586bb2b5637b9700e0128e5a0493fc8973bb9a3aa23777` |
| `uv.lock` | `6658dcab4bb8eedecf889f87088021b3247514edf4cb97e9cbd856dfdd6d0280` |
| Manifesto local de código | `791ff838ec41db474d773096901679d311e268fd3a5a129aa2d86fbb3dbed2bd` |
| ZIP UCI | `dc61ec3779db8d3bd2cde8d65abf87dc07e9b22ae94f9b9ad6375d57f627e333` |
| `geoplaces2.csv` | `b92bbd60eb0660d6580e0a0c945dd5668ba8d39eef7959997e34ee0eb9912220` |
| `chefmozcuisine.csv` | `70fb1c59250039f00792b49d1c38e64c424935288f10564c463797dc828d533a` |
| `rating_final.csv` | `fc994ea4e872365fc63e7f0bc970b36f86edeb4e80218d6a674a3d0e51181901` |
| Split UCI | `510a215a2f06d7780bceddc638d24c8cfe89d3628bc269c359ac3e26e9ace0be` |
| JSON original A × B | `b0aaf891cdc57c9913db6579cb4c210d8ac3a5a783fee9870ce1d669c9540620` |
| JSON original B × C reservado | `35959a32e74366eb9818883d4c35d8561c142aebdfd4e11776ffa96737b23a62` |

Com o ZIP oficial em `artifacts/private/restaurant-consumer-data.zip`,
na raiz do checkout com o ambiente travado, execute em PowerShell. Os
resultados são impressos em stdout. Para guardar uma reprodução, use um
nome novo e preserve as primeiras saídas.

```powershell
$uciSha = 'dc61ec3779db8d3bd2cde8d65abf87dc07e9b22ae94f9b9ad6375d57f627e333'
& .\.venv\Scripts\python.exe -B -m tasteloop.evaluation --archive artifacts/private/restaurant-consumer-data.zip --sha256 $uciSha
& .\.venv\Scripts\python.exe -B -m tasteloop.conversation_evaluation --split development
& .\.venv\Scripts\python.exe -B -m tasteloop.conversation_evaluation --split holdout
```

## Revisão e verificações

O revisor refez A × B com uma implementação separada, sem importar o
avaliador do projeto, e confirmou as 115 linhas pareadas, agregados,
denominadores e hashes de origem, código e split. Para B × C, reproduziu
a execução reservada com o verificador congelado e obteve o mesmo JSON.
A revisão não apontou divergência que exigisse corrigir ou substituir
as primeiras saídas.

- `python scripts/check.py quick tests/test_evaluation.py` teve 10 testes aprovados.
- `python scripts/check.py full` passou Ruff, formatação, validação
  documental, checagens de whitespace e pytest. **545 passaram e dois
  testes opcionais de Firefox foram pulados** pela configuração do modo
  `full`. O loopback funcionou nesta execução. A validação em Firefox
  continua pendente.
