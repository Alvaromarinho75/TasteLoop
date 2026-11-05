# Fase 3 — T3: referência A sintética

Data: 5/11/2026. Base aprovada: T2,
`76f9b8a666a6a08b57b1c6979f2752eaaa6050e5`, branch
`codex/phase-3-contracts-protocol`, árvore inicialmente limpa. Implementação
inicialmente preparada para aprovação. Após revisão independente, o autor
aprovou tecnicamente a T3 condicionada ao P3 de testes, autorizando commit local
de encerramento após correção/verificações. Sem push, merge, T4 ou chamada paga.

## Origem artificial e reprodução

`data/synthetic/popularity-seed-42.json` é uma fixture agregada separada do
catálogo histórico. Não contém pessoas, sessões, pedidos, cliques ou avaliações
reais. Contagens são números artificiais para testar uma referência de ordenação,
não estimativas de demanda, satisfação, confiança ou superioridade estatística.

Gerador `sha256-counts-v1`: SHA-256 do JSON compacto ASCII
`["sha256-counts-v1", seed, offer_id]`, convertido em inteiro big-endian módulo
1001. Produz valores inteiros entre 0 e 1000, inclusive. Seed padrão 42.
Não consulta preço, categoria, perfil, relevância, relógio ou rede. IDs iguais
com a mesma seed produzem contagens iguais entre snapshots, mas cada artefato
continua vinculado ao seu próprio snapshot e checksum de catálogo.

A fixture declara origem `artificial-counts-no-user-data`, versão
`synthetic-popularity-v1`, gerador/seed, snapshot, checksum do catálogo e checksum
canônico do payload (todos os campos exceto checksum, chaves ordenadas, JSON
compacto ASCII). IDs das ofertas são únicos, completos e em ordem crescente.
Verificar o arquivo não exige confiança na representação de um modelo Pydantic
previamente construído: valores Python aninhados são revalidados sem coerção JSON.

Artefato padrão medido:

- Snapshot: `55bc598b41ead61102b59df924b64180c3eab30fdb0aba17a155f136613b065a`.
- Checksum catálogo preservado: `c88ee5a0e9dc5bc6558f3732b5f23a23953c1c2fb7c3290d839ff52918199b08`.
- Checksum payload da fixture: `7f91d263556b5f6b095a6a945890ce67cfbc0d116acd1e6e8e4af7286c5a6c28`.
- SHA-256 dos bytes exportados UTF-8/LF: `3bf8c5d6019becd25f586bb2b5637b9700e0128e5a0493fc8973bb9a3aa23777`.

Reprodução local com o ambiente já instalado, a partir da raiz:

```powershell
.venv/Scripts/python.exe -m tasteloop.fixtures --seed 42 --output artifacts/private/catalog-seed-42.json
.venv/Scripts/python.exe -m tasteloop.popularity_fixture --catalog artifacts/private/catalog-seed-42.json --seed 42 --output artifacts/private/popularity-seed-42.json
```

A CLI escreve apenas o caminho explícito de saída; repetir substitui esse
arquivo. Rejeita saída que resolva para o catálogo de entrada ou aponte ao mesmo
arquivo existente. Nenhuma geração ocorre implicitamente ao carregar ou ordenar.
Mudança intencional do gerador/contrato exige versionamento e revisão da fixture,
não atualização silenciosa dos checksums históricos para encobrir regressão.

## Implementação e fronteiras

`popularity_fixture.py`: modelos congelados, geração, CLI e carregamento/vínculo.
`bind_popularity` confere ID/checksum do catálogo e cobertura de todas as ofertas,
inclusive inelegíveis. Duplicatas, ordem não canônica, campos extras, tipos
inválidos, contagens incompatíveis com o gerador, checksum e cobertura incorretos
são erros. Alterar contagens e recalcular apenas checksum não basta para validá-las.

`popularity.py`: `rank_popularity` recebe somente o resultado da elegibilidade
comum e o artefato preparado por `bind_popularity`/`load_popularity`. A política
não recebe catálogo bruto ou ID-alvo, não busca ofertas, não filtra nem relaxa
restrições, não faz IO e não muda perfil/expiração. Confere vínculo do artefato
ao contexto da elegibilidade antes de ordenar, inclusive em resultado vazio.

Política `popularity-a-v1`: contagem decrescente, total em centavos crescente e
ID da oferta crescente. Mantém exatamente os mesmos objetos candidatos,
preservando preço, frete, total, ETA, IDs e cotação. Motivos são textos fixos do
servidor com contagem artificial, orçamento/total, ETA/limite e referência/área;
quando obrigatório, incluem o status vegetariano declarado. Não são texto de LLM
nem alegações de alergias, demanda real ou garantia de prazo.

Ranking completo imutável é separado de `distinct_restaurants`, que mantém a
primeira oferta de cada restaurante na ordem calculada, e de `select_display`,
que devolve até três dessa projeção. Ambas as seleções preservam o ranking
original; não se antecipa implementação de métricas @5.

Ausência/erro de arquivo, checksum, geração, cobertura ou snapshot causa erro
explícito. Zero legítimo é aceito; ausência não vira zero. Vazio elegível válido
produz ranking/projeção vazios, sem trocar snapshot ou relaxar limites.

Exemplo realmente executado com Economia/seed42: ranking
`offer-059` (978, 2750 centavos), `offer-005` (586, 2900), `offer-017` (88, 2850).
Exibição contém as mesmas três ofertas em restaurantes distintos. Isso demonstra
comportamento determinístico, sem medir qualidade ou ganho de recomendação.

## Testes e resultados

- `.venv/Scripts/python.exe -m pytest tests/test_popularity.py --basetemp artifacts/private/pytest-phase3-t3 -q`:
  27 passaram, sem avisos, em 7,12 s, antes da proteção adicional da CLI.
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-phase3-t3-full -q`:
  321 passaram, sem avisos, em 43,23 s, antes da proteção adicional da CLI. Rodada
  fora do sandbox autorizada para ASGI Windows; testes HTTP preservam bloqueio
  de rede externa, sem chamadas pagas.
- Ruff check e format --check passaram (24 arquivos).
- `.venv/Scripts/python.exe -B scripts/validate_plan.py`: passou (27 Markdown,
  7 TOML, 3 contratos JSON). Não avalia qualidade de recomendação.
- `git diff --check`: passou. Diff e arquivos novos inspecionados; nenhum segredo
  ou arquivo indevido identificado. Código da elegibilidade, persistência,
  fixtures históricas, schema e lock não alterados.
- `.venv/Scripts/python.exe -m pytest tests/test_popularity.py --basetemp artifacts/private/pytest-phase3-t3-final -q`:
  28 passaram, sem avisos, em 10,83 s, incluindo rejeição de saída sobre catálogo.
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-phase3-t3-full-final -q`:
  322 passaram, sem avisos, em 48,39 s. Mesmas condições offline/ASGI da primeira
  rodada; inclui os 294 testes anteriores e os 28 novos finais.

Na inspeção final foi identificado que a CLI inicialmente permitia escolher o
catálogo de entrada como saída. Corrigido antes da entrega, com teste que exige
erro de argumentos e bytes do catálogo intactos. Nenhum catálogo histórico foi
sobrescrito; reprodução/testes usaram artefatos temporários privados.

Testes cobrem reprodução byte a byte do arquivo/CLI e checksum fixo, seed,
contagem zero legítima, tipos estritos, dados adulterados por model_copy,
metadados inválidos, contagens erradas mesmo com checksum recalculado, cobertura
completa, duplicatas, ausência de arquivo/popularidade e JSON inválido.
Dois snapshots com IDs iguais são rejeitados quando trocados; alteração do
conteúdo preservando identidade também é rejeitada pelo checksum do catálogo.

Oráculos de empate usam duas contagens iguais a 320, seed 1246, e exigem IDs
exatos tanto para menor total quanto para empate de preço. Inversão da entrada
não muda o ranking. Coleção com mais de cinco, ofertas do mesmo restaurante,
projeção completa e corte em três são verificados separadamente. Uma propriedade
Hypothesis com 25 exemplos varia orçamento/ETA/dieta e exige preservação do
conjunto elegível, sem inclusão ou alteração de candidatos.
Integração SQLite usa sessões de snapshots distintos e confirma preservação de
perfil e catálogo. A suíte da T2 continua responsável pelas regras obrigatórias.

## Limitações e escopo

Objetos Python do núcleo e `BoundPopularity` são dados internos do servidor,
não credenciais nem prova criptográfica de autoria. Consumidores devem obter
elegibilidade pelo serviço autenticado e preparar a fixture contra o catálogo
correto; acesso malicioso ao processo/arquivos não é protegido por checksum.
Futura resposta HTTP ainda deverá revalidar autorização e fatos no seu fluxo.

Fixture incluída é arquivo do repositório, carregado por caminho explícito; não
houve integração de distribuição da fixture no wheel ou carregamento no FastAPI.
Sem personalização B, HTTP novo, formulário, feedback/histórico, dados reais,
benchmark ou teste de carga/concorrência. Implementação inicial sem reviewer;
revisão independente posterior registrada abaixo.
Nenhuma dependência nova, instalação, serviço externo, LLM ou custo adicional.
Schema SQLite v2, catálogo/fixtures históricos e implementação da T2 preservados.

## Revisão independente e correção P3 autorizada

Reviewer realmente executado como `/root/reviewer_phase3_t3`, somente leitura,
examinando diff contra T2, arquivos novos, fixture completa, contratos e protocolo.
Parecer favorável com P3 de cobertura, sem defeito funcional P0/P1/P2 demonstrado.
Recalculou 60 contagens/checksums e verificou isolamento entre dois snapshots
com IDs iguais, preservação das tabelas em SQLite em memória e fatos corretos
nas razões atuais. Executou 35 casos diretos, sem executor pytest/Hypothesis.
Mutações de ordenação/desempates, truncamento, unicidade, corte em duas ofertas
e vínculo de snapshot/checksum foram detectadas nos casos exercitados.

P3 em tests/test_popularity.py (antes da correção, linhas 216–222): expectativas
verificavam apenas fragmentos das razões. Cinco mutantes sobreviveram:
contagem textual +1, orçamento +1, ETA máxima +1, área `demo-wrong` e referência
`1900-01-01T00:00:00+00:00`. Código atual produzia os fatos corretos; a fragilidade
era contra regressões futuras. O reviewer não executou suíte completa, CLI com
escrita, disco/restart, HTTP, carga ou concorrência. Os 11 arquivos da T3 foram
comparados por hash pelo coordenador e permaneceram inalterados na revisão.

Correção limitada aos testes: cenário parametrizado com/sem exigência vegetariana,
oráculos conhecidos para IDs, total 4000, ETA35, limites efetivos 4300/36, área
norte e referência explícita `2026-11-04T18:00:00+00:00`. Os limites/área são
overrides de um perfil central/3999/34. Contagens são lidas da fixture JSON e
ancoradas em valores conhecidos: offer-001=120, offer-002=165, sem usar a função
que gera razões para construir expectativas. IDs exatos são verificados.

Testes extraem fatos por rótulos semânticos/unidades, sem exigir frase completa
ou posição na tupla. Isso ainda depende dos rótulos do formato textual atual,
pois não há contrato de razões estruturadas. Timestamp é interpretado como
datetime aware, exige offset UTC zero e instante correto; vegetariana obrigatória
exige motivo presente com status yes, e ausência de exigência não pode alegar
que ela existe. Valores esperados não são derivados da função de renderização.

Coordenador executou os dois corpos diretamente com Python -B: baseline passou.
Em cópias em memória de inspect.getsource(rank_popularity), compiladas com os
globais originais, aplicou cada um dos cinco mutantes citados: ambos os cenários
falharam por AssertionError para cada mutante. Mutante adicional trocando status
declarado yes por no falhou no cenário vegetariano. Restaurou a função em memória
e a baseline voltou a passar. Nenhum arquivo de produção foi modificado.

Hashes SHA-256 preservados antes/depois da sondagem:

- popularity.py: `d84b272088ec62a2ba3771540ee3930391518fd0095dbb87c5d18720533f078c`.
- popularity_fixture.py: `bd4a2cef4931c968a69fa64710a66aa042889bcfdb25bfa1dc00ef4904d3e436`.
- Fixture: `3bf8c5d6019becd25f586bb2b5637b9700e0128e5a0493fc8973bb9a3aa23777`.

Verificação pós-correção:

- `.venv/Scripts/python.exe -m pytest tests/test_popularity.py -k reason_facts --basetemp artifacts/private/pytest-phase3-t3-p3-targeted -q`:
  2 passaram, 28 desmarcados, em 3,25 s.
- `.venv/Scripts/python.exe -m pytest tests/test_popularity.py --basetemp artifacts/private/pytest-phase3-t3-p3-popularity -q`:
  30 passaram, sem avisos, em 10,16 s.
- `.venv/Scripts/python.exe -m pytest --basetemp artifacts/private/pytest-phase3-t3-p3-full -q`:
  324 passaram, sem avisos, em 40,70 s. Execução fora do sandbox autorizada para
  ASGI Windows, com bloqueio externo dos testes HTTP e sem chamadas pagas.
- Ruff check e format --check passaram (24 arquivos); validate_plan passou
  (27 Markdown, 7 TOML, 3 contratos JSON); diff --check passou. Diff final e
  arquivos novos inspecionados, sem segredos ou arquivos indevidos identificados.

Sem novo subagente na correção; nenhum defeito funcional encontrado e implementação
preservada. Sensibilidade às mutações específicas não é prova universal de testes.
P3 corrigido no escopo demonstrado; T3 encerrada conforme autorização condicionada
do autor, com commit local. Sem push, merge, T4, instalação ou chamada paga;
orçamento permanente R$ 0 preservado. Permanecem as limitações de carga/concorrência,
distribuição da fixture no wheel e integração HTTP futura descritas acima.

Na preparação do commit, core.autocrlf=true e ausência de atributo eol foram
confirmados. A sondagem git cat-file --filters do blob preparado produziu 251
sequências CRLF, diferentes dos bytes LF exigidos pelos testes de reprodução.
Adicionado .gitattributes somente para fixar LF nesta fixture. Nenhum byte da
fixture ou código de produção foi alterado. A mesma sondagem após o atributo
reproduziu exatamente o arquivo LF e seu SHA-256; isso corrige empacotamento Git,
sem alterar contrato, contagens ou lógica das razões.
`.venv/Scripts/python.exe -m pytest tests/test_popularity.py -k 'bundled_fixture or cli_reproduces' --basetemp artifacts/private/pytest-phase3-t3-lf -q`:
2 passaram, 28 desmarcados, em 6,49 s. A suíte de 324 casos antecede apenas essa
alteração de atributo Git/documentação; não houve nova alteração de Python.
