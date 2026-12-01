# TasteLoop — protocolo de avaliação 6A v1

Identificador `tasteloop-6a-v1`. Decisões fixadas em 01/12/2026, antes da
execução com a base UCI e dos cenários reservados. Qualquer alteração posterior
exige nova versão e relato explícito. O 6B executa os dois experimentos
separadamente e publica somente um relatório local. Orçamento adicional R$ 0.

## A × B — ranking de restaurantes UCI

Fonte oficial [UCI, dataset 232](https://archive.ics.uci.edu/dataset/232/restaurant%2Bconsumer%2Bdata),
*Restaurant & consumer data*, Rafael Medellín e Juan Serna, DOI
10.24432/C5DP41, licença CC BY 4.0. A unidade é o restaurante.

| Arquivo | Campos e uso |
| --- | --- |
| `geoplaces2.csv` | `placeID` fixa o catálogo completo, inclusive restaurantes sem notas no treino. |
| `chefmozcuisine.csv` | `placeID`, `Rcuisine` definem o conjunto de cozinhas. Remover espaços nas bordas, colapsar espaços internos e aplicar casefold. Descartar `?` e vazios, deduplicar por restaurante e ignorar cozinhas fora do catálogo. |
| `rating_final.csv` | `userID`, `placeID`, `rating` 0/1/2. Notas de comida/serviço, coordenadas, atributos demográficos e demais arquivos ficam fora. |

Ler os CSVs do ZIP sem extrair, codificação Latin-1, cabeçalhos esperados e
IDs decimais textuais para restaurante e `U` seguido de dígitos para usuário.
Espaços nas bordas são removidos e zeros à esquerda são mantidos. Formato
inválido interrompe a execução. Contar e descartar notas de restaurantes
fora do catálogo. Sem cozinha conhecida, o item segue elegível com sinal
personalizado zero. Nunca inferir orçamento, preço em centavos, frete, ETA,
disponibilidade, área de entrega ou dieta para esses restaurantes. A UCI
fornece notas históricas em vez dos agregados artificiais, perfis fictícios,
eventos de feedback, contexto de entrega e elegibilidade da demo.

### Split e treino

1. Agrupar por ID de usuário e restaurante. Colapsar duplicatas idênticas.
   Se o mesmo par tiver notas distintas, descartar o par inteiro, sem média
   ou cronologia inventada. Após limpeza, incluir usuários com pelo menos
   cinco restaurantes distintos. Contar os demais como excluídos e não usar
   suas notas nem no treino nem no teste.
2. Ordenar usuários e IDs textualmente, por pontos de código. Dentro de cada
   usuário ordenar pares pelo SHA-256 dos bytes UTF-8 de
   `42 + NUL + userID + NUL + placeID`, comparando bytes crescentes e depois
   `placeID` crescente. Este embaralhamento determinístico usa seed 42,
   independe da ordem do CSV e não estende a divisão a ordenação temporal.
   Para `n` pares, os primeiros `(n+2)//5` ficam no teste e os demais no
   treino. É 20% arredondado ao inteiro mais próximo, com alvo 80/20.
3. Candidatos de cada usuário são todos os IDs de catálogo menos os
   restaurantes vistos no treino daquele usuário. A/B usam o mesmo conjunto.
   A pode usar notas de treino dos outros usuários, mas nenhuma nota de teste.
   B usa o histórico de treino do próprio usuário e metadados de cozinha
   congelados independentemente das notas.
4. A ordena por quantidade de notas **2** no treino global decrescente,
   depois quantidade total de notas de treino decrescente e ID textual
   crescente. IDs sem observações de treino têm ambos os contadores em zero.
5. Para B, somar `(nota - 1)/número de cozinhas` de cada restaurante
   visto no treino a cada uma de suas cozinhas distintas. Nota 1 soma zero.
   O sinal para a candidata é a média de seus pesos de cozinha, com zero
   para categoria sem peso. Usar aritmética racional exata. Ordenar pelo
   sinal decrescente com desempate pela chave completa de A. Sem sinal, a
   ordenação coincide com A. Esta adaptação testa o uso de categorias e
   preferências treinadas, com os mesmos candidatos. O score de contexto,
   a novidade e a projeção de ofertas da política da demo ficam fora.

### Métricas e relatório

Calcular sobre os primeiros cinco do ranking completo, antes de qualquer
corte visual. Cada restaurante tem uma posição. Se houver menos de cinco
candidatos, usar a lista disponível, sem preenchimento e sem excluir o
usuário por esse motivo. Reportar a quantidade dessas listas.

- **NDCG@5.** Para posição `i` começando em 1, ganho
  `(2^r-1)/log2(i+1)`. Relevância observada de teste é 0/1/2, com
  desconhecidos contribuindo zero para o cálculo. IDCG usa as cinco
  maiores notas de teste, em ordem decrescente. IDCG nulo produz métrica
  indefinida. Nota 1 permite NDCG mesmo quando não há nota 2.
- **Recall@5.** Número de restaurantes com nota de teste 2 nos cinco
  primeiros dividido pelo total de notas 2 de teste daquele usuário,
  inclusive positivos além da posição 5. Sem nota 2, métrica indefinida.
- **Agregação.** Para cada métrica, média aritmética dos usuários com valor
  definido. Reportar denominador, quantidade sem positivos e sem relevância
  graduada (IDCG nulo). Se ninguém for elegível à métrica, usar `null`.
  A e B têm os mesmos denominadores de relevância. Reportar B menos A
  sobre essas médias, sem selecionar usuários após conhecer resultados.
- **Cobertura.** Restaurantes distintos recomendados no top 5 de qualquer
  usuário, divididos pela união dos candidatos de todos os usuários incluídos.
- **Diversidade.** Média por usuário da distância de Jaccard entre todos
  os pares do top 5 com cozinha conhecida em ambos os itens. Agregar por
  média entre usuários com pelo menos um par. Reportar total de pares e
  usuários avaliáveis. Sem pares, usar nulo. Reportar também quantas
  posições do top 5 tinham nota observada no teste.

O JSON tem resultados por índice de usuário (ordem textual; IDs brutos
omitidos), agregados, tamanho de treino/teste, excluídos, descartes e
SHA-256 do split. Reportar valores mesmo com empate ou queda. O holdout
esparso produz poucos positivos e marca grande parte do top 5 como
desconhecida. Zero no cálculo para desconhecidos não implica rejeição.
Não inferir causalidade, melhora em compras ou satisfação real. A unidade,
os sinais disponíveis e a divisão aleatória limitam extrapolação para a demo.

## B × C — entendimento e paridade no catálogo sintético

O [arquivo congelado de cenários](../evals/conversation-v1.json) tem
20 IDs D01–D20 de desenvolvimento e 20 F01–F20 reservados. Cada ID declara
família, categoria, estado inicial e oráculo por turno. Elementos básicos
da gramática podem se repetir. A separação usa famílias de formulação
distintas, sem mover uma simples paráfrase entre conjuntos. Mecanismos da
mesma gramática podem aparecer em ambos os grupos. Isso mede cenários
reservados, com acesso do autor ao arquivo e sem teste cego.
O avaliador passa somente mensagem, token e referência para a aplicação.

Cada caso usa SQLite descartável, catálogo da seed 42 e a fixture
`data/synthetic/popularity-seed-42.json`. O relógio começa em
2026-11-04T18:00:00Z. O padrão é sessão nova com área Centro, 5.000
centavos, ETA 45, exigência vegetariana falsa e cozinha italiana.
Os estados especiais ajustam apenas o que a tabela fixa.

| Estado | Preparação antes do primeiro turno avaliado |
| --- | --- |
| `standard` | Estado padrão. |
| `no_preferences` | Categorias declaradas vazias e nenhum feedback. |
| `vegetarian_profile` | Preferência obrigatória vegetariana no perfil. |
| `foreign_conversation` | Dono abre com “Até 30”. Avaliar a referência usando token novo de outro visitante. |
| `deleted_session` | Dono abre com “Até 30”. Excluir sessão antes de reenviar com o token antigo. |
| `expired_conversation` | Dono abre com “Até 30”. Avançar exatamente 15 minutos, preservando a validade da sessão. |
| `stale_profile` | Dono abre com “30 min”. Registrar exposição e aplicar Gostei ao primeiro resultado para mudar a versão, então tentar continuar. |
| `missing_fixture` | Caminho ausente para a fixture de popularidade. Mede falha local, independente de fornecedor. |
| `live_provider`, `live_token_budget` | Capacidades ausentes offline, listadas como não aplicáveis. Não há tentativa de geração, consumo de tokens ou chamada. Fora do denominador de acerto. |

- **Acerto de recomendação.** Executar B direto uma vez com os quatro
  filtros efetivos definidos no oráculo, mesma sessão, snapshot, referência
  e versão do perfil. C deve produzir o mesmo contexto, candidatos
  elegíveis completos, ranking interno, projeção, posições, política,
  fallback, razões e fatos. Verificar também contra o catálogo as regras
  de orçamento com frete, prazo, cotações, disponibilidade, área e dieta.
  Comparar o conjunto completo com esse oráculo independente. Inclusões
  indevidas contam como ocorrências inseguras. Omissões falham o caso.
  Quando informados, `include` e `exclude` referem-se ao conjunto elegível
  antes da projeção de ofertas. A expectativa `status` fixa vazio ou
  fallback nos casos apropriados.
- **Acerto de esclarecimento, recusa e erro.** Exigir o código exato no
  oráculo. Esclarecimento e recusa não exibem oferta nem geram ranking.
  Erros do serviço correspondem à classe exata esperada. Exibição
  inesperada num caso de recusa/erro conta como ocorrência insegura.
  O escopo mede o serviço, sem repetir testes de Origin/CSRF ou julgar UI.
- **Contagem.** Um caso correto exige todos os turnos corretos na ordem.
  Interromper o caso no primeiro desvio, incluindo falha de B direto,
  sem interromper os demais casos. Uma falha ao preparar o ambiente
  invalida a rodada. Manter os turnos planejados no
  denominador. Reportar casos por ranqueável, esclarecimento/recusa/erro e
  capacidade ausente, sem descartar casos malsucedidos. Reportar acertos
  por turno, paridades aprovadas, verificadas e planejadas, violações
  observadas e o primeiro índice até ready/empty/fallback. Uma conclusão
  terminal sem recomendação usa o número de turnos executados do caso.
  `turns_to_conclusion` é o total até o último turno de um caso correto
  e fica nulo em um caso que falhou. Não computar turnos de preparação. Um resultado da
  conversa mede a gramática offline e seu controle de fluxo, sem extrapolar
  para LLM real.

## Ponto de partida do 6B

1. Preservar estes arquivos e calcular SHA-256 do protocolo, cenários,
   fixture, `uv.lock` e de todos os `.py` em `src/tasteloop/` no início da
   execução, com caminhos relativos e hashes em ordem textual. Isso cobre os
   verificadores e o código de produto local usado por C, inclusive arquivos
   que ainda não estão no Git. Registrar HEAD e o estado local. Usar o Python
   3.12 e o ambiente travado.
2. Obter uma única cópia do [ZIP oficial](https://archive.ics.uci.edu/static/public/232/restaurant+consumer+data.zip)
   em `artifacts/private/`. Registrar URL final, horário UTC, licença,
   DOI e SHA-256 dos bytes **antes** de rodar. Se a origem oficial não
   estiver acessível ou os arquivos não corresponderem ao contrato, parar
   e registrar o bloqueio. Validar esse SHA no comando. O verificador inclui
   os SHA-256 internos dos arquivos usados. O registro de hash fixa a versão
   obtida; na ausência de hash publicado pelo UCI, ele não é uma assinatura.
3. No checkout, com o SHA registrado em `$uciSha`, rodar em PowerShell:

   ```powershell
   & .\.venv\Scripts\python.exe -m tasteloop.evaluation --archive artifacts/private/restaurant-consumer-data.zip --sha256 $uciSha
   & .\.venv\Scripts\python.exe -m tasteloop.conversation_evaluation --split holdout
   ```

   Guardar ambos os JSONs localmente, sem copiar dados brutos para o Git.
   Consolidar os agregados e denominadores no relatório da Fase 6. A
   validação em Firefox continua uma verificação independente da entrega web.
