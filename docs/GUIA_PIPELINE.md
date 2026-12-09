# Guia completo da pipeline

*Enriching a Movie Knowledge Graph with LLM-Extracted Plot Facts* — Knowledge and Language 2026/27

Este guia explica cada passo do projeto: o que faz, o ficheiro a correr, o que entra e o que sai. Os comandos
estão escritos para Windows (PowerShell ou Git Bash), a partir da pasta do repositório `CL`. Em Linux/macOS troca-se
`.venv/Scripts/python.exe` por `.venv/bin/python`.

## Organização do código

Cada passo é uma pasta em `src/`, numerada pela ordem da pipeline. O código partilhado por vários passos está em
`p0_commons`.

```
src/
  p0_commons/          configuração, leitura do snapshot, vocabulário SKOS, validação SHACL (passos 4 e 7)
  p1_collect_tmdb/     passo 1  collect_movies.py  (+ tmdb_client.py)
  p2_align_wikidata/   passo 2  wikidata_alignment.py
  p3_prepare_mapping/  passo 3  prepare_mapping_input.py
  p4_base_kg/          passo 4  build_base_kg.py
  p5_fuseki/           passo 5  fuseki_loader.py
  p6_extraction/       passo 6  run_extraction.py  (+ llm_client.py, throughput_pilot.py)
  p7_enriched_kg/      passo 7  build_enriched_kg.py
  p8_evaluation/       passo 8  annotation.py, extraction_metrics.py
  p9_questions/        passos 9–10  template_questions.py, mixed_questions.py
  p10_qa/              passo 11  run_qa.py, run_matrix.py, qa_metrics.py (+ systems.py, llm.py)
```

Os nomes não podem ser "0 - Commons" ou "1 - Recolher" porque o Python só importa pastas cujo nome é um
identificador válido: sem espaços nem hífenes, e sem começar por um algarismo. Por isso ficam `p0_…` a `p10_…`.

Cada passo corre-se chamando o seu ficheiro com o Python do ambiente virtual:

```bash
.venv/Scripts/python.exe src/p6_extraction/run_extraction.py
```

Para não escrever `.venv/Scripts/python.exe` de cada vez, ativa-se o ambiente uma vez por terminal com
`.venv\Scripts\Activate.ps1` (PowerShell) ou `source .venv/Scripts/activate` (Git Bash), e a partir daí basta
`python src/p6_extraction/run_extraction.py`. No VS Code, escolhendo o Python do `.venv` (canto inferior direito),
o botão ▶ corre o ficheiro aberto. Os ficheiros encontram o `config/settings.yaml` sozinhos, seja qual for a pasta
de onde são chamados.

## Visão geral

```
TMDB (API) ──► 1 recolher ──► 2 alinhar com Wikidata ──► 3 preparar JSON ──► 4 grafo base + SHACL ──► 5 Fuseki
                                                                                     │
sinopses ──► 6 extração com o LLM (5 amostras) ──► 7 grafo enriquecido + SHACL ──────┘ (grafos nomeados)
                         │
                         └──► 8 folhas de anotação ──► (anotação manual) ──► precisão, calibração, recall, κ

grafo base ──► 9 perguntas de template (1–3 saltos) com respostas certas por SPARQL
grafo base + anotação do enredo ──► 10 perguntas mistas ──► 11 sistemas B0–B2, S1–S3 nos dois grafos ──► métricas
```

| Passo | Ficheiro(s) a correr | Produz | Precisa de |
|---|---|---|---|
| 1 | `src/p1_collect_tmdb/collect_movies.py` | `data/raw/tmdb/` | chave TMDB |
| 2 | `src/p2_align_wikidata/wikidata_alignment.py` | `data/raw/wikidata/` | internet |
| 3 | `src/p3_prepare_mapping/prepare_mapping_input.py` | `data/interim/` | — |
| 4 | `src/p4_base_kg/build_base_kg.py`, `src/p0_commons/validate_shacl.py` | `data/rdf/base.ttl`, `reports/shacl/` | — |
| 5 | `docker compose …`, `src/p5_fuseki/fuseki_loader.py` | grafos no Fuseki | Docker |
| 6 | `src/p6_extraction/run_extraction.py` | `data/extraction/facts.json`, `reports/extraction/` | LLM (Ollama ou vLLM) |
| 7 | `src/p7_enriched_kg/build_enriched_kg.py`, `src/p0_commons/validate_shacl.py --enriched`, `src/p5_fuseki/fuseki_loader.py enriched` | `data/rdf/enriched.ttl` | passo 6 |
| 8 | `src/p8_evaluation/annotation.py`, anotação, `src/p8_evaluation/extraction_metrics.py` | `data/annotation/`, `reports/calibration/` | vocês os dois |
| 9 | `src/p9_questions/template_questions.py --verify-fuseki` | `data/benchmark/template_questions.json` | passo 4 (e 5 para verificar) |
| 10 | `src/p9_questions/mixed_questions.py` | `data/benchmark/mixed_questions.json` | passo 4 + anotação do enredo |
| 11 | `src/p10_qa/run_matrix.py`, `src/p10_qa/qa_metrics.py` | `data/qa/runs/`, `reports/qa/` | passos 7, 9, 10 + LLM |

Os passos 1 a 5, 9 e 10 correm em minutos. Os passos 6 e 11 são os demorados (horas neste PC). O passo 8 tem uma parte manual.

---

## 0. Preparar o ambiente (uma vez)

```bash
cd "C:/Users/rodri/OneDrive/Desktop/CLProject/CL"
```

**Python.** O ambiente virtual `.venv` já existe. Num computador novo:

```bash
python -m venv .venv
```
```bash
.venv/Scripts/python.exe -m pip install -e ".[dev]"
```

Isto instala as bibliotecas (rdflib, pyshacl, morph-kgc…) no `.venv`. O `-e` ("modo editável") regista também a
pasta `src/`, para as pastas dos passos se poderem importar umas às outras (por exemplo, o passo 6 usa
`p0_commons.config`). Não copia nem gera nada: o código corre sempre a partir de `src/`.

**`.env`.** Copiar `.env.example` para `.env` e preencher:

| Variável | Para quê |
|---|---|
| `TMDB_API_KEY` | chave v3 ou token v4 do TMDB (passo 1) |
| `LLM_BASE_URL`, `LLM_MODEL`, `LLM_SUPPORTS_N` | onde está o LLM (passo 6) |
| `WIKIDATA_CONTACT`, `FUSEKI_URL`, … | opcionais; substituem o `config/settings.yaml` |

Todos os outros parâmetros estão em `config/settings.yaml` (tamanho do dataset, temperatura, número de amostras,
tamanho das amostras para anotar, número de perguntas…).

**Docker Desktop** tem de estar aberto para o passo 5.

**LLM.** Há duas formas de servir o modelo; o código fala com as duas da mesma maneira (API compatível com a da
OpenAI):

| | Ollama (este PC, GPU de 4 GB) | vLLM (GPU de 8–24 GB, Linux/WSL) |
|---|---|---|
| Modelo | `gemma3:12b` (o melhor na comparação; o `qwen2.5:3b` é o mais rápido) | `Qwen/Qwen2.5-7B-Instruct(-AWQ)`, o da proposta |
| `.env` | `LLM_BASE_URL=http://localhost:11434/v1`<br>`LLM_MODEL=gemma3:12b`<br>`LLM_SUPPORTS_N=false` | deixar vazio (usa o `settings.yaml`) |
| Arrancar | a aplicação Ollama arranca sozinha com o Windows | `vllm serve …` (ver README, secção 2) |
| Velocidade | ~97 s por filme com o 12B, ~18 s com o 3B (5 amostras) | muito mais rápido (pede as 5 amostras de uma vez) |

Na comparação de modelos (ver "Estado atual", no fim) o `gemma3:12b` foi claramente o melhor, mais do que o 7B da
proposta; é o que está no `.env` e no grafo enriquecido. A proposta fala do Qwen2.5-7B, por isso a troca deve ser
referida na checkpoint. Mudar de modelo cria automaticamente um "run" novo, sem misturar resultados.

**Testes** (sem internet nem GPU, ~10 s):

```bash
.venv/Scripts/python.exe -m pytest
```

---

## 1. Recolher os filmes do TMDB

```bash
.venv/Scripts/python.exe src/p1_collect_tmdb/collect_movies.py --pool-size 100
```

Pede ao TMDB os filmes mais votados entre 1980 e 2025 (`/discover/movie`), guarda a lista em
`data/raw/tmdb/manifest.json` e descarrega para cada filme um JSON com elenco, equipa, keywords e IDs externos.
Correr outra vez só descarrega o que falta; `--refresh` começa um snapshot novo. Sem `--pool-size` usa os 3000 do
`settings.yaml` (~500 MB).

## 2. Ligar ao Wikidata

```bash
.venv/Scripts/python.exe src/p2_align_wikidata/wikidata_alignment.py
```

Encontra o item do Wikidata de cada filme, pessoa, país e língua com consultas SPARQL em lote (propriedades P4947,
P4985, P297, P218), e guarda também os locais da narrativa (P840) para comparar com a extração. Resultado em
`data/raw/wikidata/` e o resumo em `alignment_report.json`. `--refresh` volta a perguntar.

## 3. Preparar o JSON para o mapeamento

```bash
.venv/Scripts/python.exe src/p3_prepare_mapping/prepare_mapping_input.py
```

Transforma os JSON do TMDB em ficheiros simples em `data/interim/` (um por tipo: filmes, pessoas, créditos,
keywords…), cada registo com o `movie_id` do filme. Gera também `keyword_frequencies.json`, as keywords mais comuns,
para afinar o vocabulário SKOS. `--final-size N` fica só com os primeiros N filmes.

## 4. Construir e validar o grafo base

```bash
.venv/Scripts/python.exe src/p4_base_kg/build_base_kg.py
```
```bash
.venv/Scripts/python.exe src/p0_commons/validate_shacl.py
```

O mapeamento declarativo `mappings/base.yarrrml.yml` (YARRRML) é convertido em RML e executado pelo morph-kgc, que
produz `data/rdf/base.ttl` (triplos RDF em Turtle) e `base_stats.json`. O SHACL (`ontology/shapes/base_shapes.ttl`)
verifica a forma do grafo, por exemplo "cada filme tem exatamente um nome e um ID do TMDB". O relatório fica em
`reports/shacl/base_*`, e o comando falha se houver violações.

## 5. Carregar no Fuseki

```bash
docker compose -f fuseki/docker-compose.yml up -d --build
```
```bash
.venv/Scripts/python.exe src/p5_fuseki/fuseki_loader.py
```

Liga o servidor Fuseki (base de dados de grafos) em http://localhost:3030 e carrega dois grafos nomeados:
`http://example.org/graph/ontology` (ontologia + vocabulário SKOS) e `http://example.org/graph/base`. Uma consulta
sem `GRAPH`/`FROM` vê todos juntos. Para desligar: `docker compose -f fuseki/docker-compose.yml stop` (os dados
ficam guardados).

Experimentar em http://localhost:3030 → dataset `kl` → query:

```sparql
PREFIX schema: <http://schema.org/>
SELECT ?titulo WHERE {
  ?nolan schema:name "Christopher Nolan" .
  ?f schema:director ?nolan ; schema:name ?titulo .
}
```

---

## 6. Extrair os factos do enredo com o LLM

```bash
.venv/Scripts/python.exe src/p6_extraction/run_extraction.py --concurrency 2
```

Para cada filme:

1. Constrói o prompt (`config/prompts/extraction_prompt.txt`) com o título, o ano, a sinopse e, para cada uma das
   9 relações, a lista de valores permitidos, tirada do vocabulário SKOS (`ontology/plot_vocabulary.ttl`).
2. Pede ao LLM 5 respostas (`samples_per_synopsis`) com temperatura 0.7. Um JSON schema obriga cada resposta a ser
   um JSON só com valores da lista (no máximo 3 por relação).
3. Guarda as 5 respostas cruas em `data/extraction/runs/samples_<run>.jsonl` logo que chegam. Se o comando for
   interrompido, volta a correr-se e continua onde parou.

No fim junta as respostas: um facto (filme, relação, valor) tem **confiança = nº de respostas que o contêm / 5**
(self-consistency). Exemplo: se 4 das 5 respostas dizem que o protagonista é `spy`, o facto tem confiança 0.8.

| Ficheiro | Conteúdo |
|---|---|
| `data/extraction/facts.json` | todos os factos com `support` (1–5) e `confidence` (0.2–1.0) |
| `reports/extraction/extraction_report.json` | nº de factos por relação e por confiança, % de JSON válido, segundos por filme, horas projetadas para 2000/2500/3000 filmes |

Cada corrida fica também guardada com o seu nome (`facts_<run>.json`, `extraction_report_<run>.json`), para se
poderem comparar modelos. O `facts.json` é sempre o da última corrida, e é o que os passos 7 e 8 leem.

Opções:

| Opção | Para quê |
|---|---|
| `--limit N` | só os primeiros N filmes, para testar |
| `--concurrency N` | pedidos em paralelo (no Ollama deste PC, 2 chega) |
| `--prompt config/prompts/extraction_prompt_v2.txt` | prompt mais exigente: deixar as relações vazias quando a sinopse não as suporta, não adivinhar local, época ou profissão |
| `--shuffle` | baralha a ordem dos valores permitidos em cada uma das 5 respostas (ver abaixo) |
| `--label nome` | o nome da corrida nas comparações |

Para mudar de modelo numa corrida, põe-se a variável antes do comando:

```bash
LLM_MODEL=gemma3:12b .venv/Scripts/python.exe src/p6_extraction/run_extraction.py --concurrency 2
```

**Porquê o `--shuffle`.** Os modelos pequenos, quando a sinopse não diz nada, escolhem os primeiros valores da
lista (Australia, France, Germany para o local; at sea, desert para o ambiente). Como fazem isso nas 5 respostas,
o erro sai com confiança 5/5 e a self-consistency não o apanha. Com a ordem baralhada em cada resposta, esses
palpites deixam de coincidir e a confiança deles cai.

**Piloto de throughput** (opcional): `.venv/Scripts/python.exe src/p6_extraction/throughput_pilot.py` corre a extração nas primeiras 100 sinopses e
projeta o tempo para escolher o N final. O relatório da extração já dá a mesma projeção.

## 7. Construir, validar e carregar o grafo enriquecido

```bash
.venv/Scripts/python.exe src/p7_enriched_kg/build_enriched_kg.py
```
```bash
.venv/Scripts/python.exe src/p0_commons/validate_shacl.py --enriched
```
```bash
.venv/Scripts/python.exe src/p5_fuseki/fuseki_loader.py enriched
```

Cada facto entra no grafo de duas formas:

```text
# (IRIs abreviados para caber; no ficheiro estão completos)
# 1. o triplo direto, para as consultas de vários saltos serem curtas
res:film/27205  kl:protagonistOccupation  klc:occupation/spy .

# 2. um nó kl:PlotFact (reificação RDF padrão) que guarda a confiança do triplo
res:fact/27205/protagonistOccupation/spy  a kl:PlotFact ;
    rdf:subject res:film/27205 ; rdf:predicate kl:protagonistOccupation ; rdf:object klc:occupation/spy ;
    kl:confidence 0.8 ; kl:support 4 ; kl:sampleCount 5 ; kl:extractionModel "qwen2.5:3b" .
```

Um triplo RDF só tem sujeito, predicado e objeto; para lhe "colar" uma confiança usa-se a **reificação**: um nó que
descreve o triplo (`rdf:subject`, `rdf:predicate`, `rdf:object`) e ao qual se juntam propriedades. É o mesmo padrão
dos nós `CastCredit` do grafo base.

`enrichment.min_confidence` no `settings.yaml` (por defeito 0, ou seja, ficam todos) permite deixar de fora os
factos com pouca confiança. Mantêm-se todos para o limiar poder ser variado mais tarde (H3).

O SHACL do grafo enriquecido (`ontology/shapes/enriched_shapes.ttl`) verifica, com regras SHACL-SPARQL, que:
o predicado é uma das 9 relações do enredo; o valor pertence ao esquema SKOS dessa relação (por exemplo, a profissão
não pode ser um tema); o triplo direto existe; e confiança = support / 5.

O grafo vai para `http://example.org/graph/enriched` no Fuseki. Exemplo de consulta que usa a confiança:

```sparql
PREFIX schema: <http://schema.org/>
PREFIX kl: <http://example.org/kl/ontology#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
SELECT ?filme ?profissao ?confianca WHERE {
  ?f schema:name ?filme ; kl:protagonistOccupation ?c .
  ?facto rdf:subject ?f ; rdf:predicate kl:protagonistOccupation ; rdf:object ?c ; kl:confidence ?confianca .
  ?c <http://www.w3.org/2004/02/skos/core#prefLabel> ?profissao .
} ORDER BY DESC(?confianca)
```

Para comparar com e sem enriquecimento, escolhe-se o grafo com `FROM <http://example.org/graph/base>` ou
`FROM <http://example.org/graph/enriched>`.

## 8. Avaliar a extração (precisão, calibração, recall, κ)

### 8.1 Gerar as folhas

```bash
.venv/Scripts/python.exe src/p8_evaluation/annotation.py
```

Cria em `data/annotation/`:

| Ficheiro | O que é |
|---|---|
| `precision_sheet.csv` | ~200 factos extraídos para marcar certo/errado |
| `precision_key.json` | a confiança de cada item, **escondida** de quem anota (para não influenciar) |
| `recall_sheet.csv` | 50 sinopses × 9 relações para anotar do zero, sem ver o que o LLM disse |

Os 200 factos são sorteados **por nível de confiança** (o mesmo número de factos com 1/5, 2/5, … 5/5). Assim todos
os níveis têm exemplos suficientes para o diagrama de fiabilidade. O script não apaga folhas que já existem (podem
ter anotações); para as refazer usa-se `--force`.

### 8.2 Anotar (manual, vocês os dois)

Abrir os CSV no Excel, LibreOffice ou Google Sheets (vírgula ou ponto e vírgula funcionam).

**`precision_sheet.csv`**: ler a `overview` e a `statement` (ex. "protagonist occupation: spy") e escrever na coluna
do anotador `1` se a sinopse diz isso (explicitamente ou por implicação direta) ou `0` se não diz. Rodrigo usa
`annotator_1`, Ivan usa `annotator_2`. Quando discordarem, decidem juntos e escrevem o resultado em `final`.
A regra é a mesma que o prompt dá ao LLM: só conta o que a sinopse suporta, não o que se sabe do filme.

**`recall_sheet.csv`**: para cada sinopse e relação, escrever os valores que a sinopse suporta, escolhidos de
`allowed_values` e separados por `;` (ex. `journey; time travel`). Escrever `-` se nenhum valor se aplica. Cada um
anota sozinho, para medir a concordância (κ).

Estimativa: ~1 h para os 200 factos e ~1 h para as 50 sinopses, por pessoa.

**Ferramenta de anotação** (`docs/anotar.html`, alternativa ao Excel): abrir o ficheiro no browser (duplo clique; não
precisa de internet nem de servidor), carregar a folha (`precision_sheet.csv`, `recall_sheet.csv` ou
`mixed_audit_sheet.csv`) e escolher a coluna: `annotator_1` (Rodrigo), `annotator_2` (Ivan) ou `final` (só mostra as
linhas em que discordam). A coluna do outro anotador não aparece.
- Folhas sim/não: tecla `1` (a sinopse suporta) ou `0` (não suporta); avança sozinha.
- Folha de recall: clicar nos valores que a sinopse suporta (ou "nenhum", que grava `-`) e `Enter` para confirmar.
- `←`/`→` para andar, `N` para escrever uma nota.
- O progresso fica guardado no browser; "Guardar CSV" descarrega a folha preenchida com o mesmo formato (`;`, UTF-8),
  que se põe por cima da original em `data/annotation/`. Cada um anota a sua coluna e depois juntam as duas no mesmo
  ficheiro (ou um anota a seguir ao outro no mesmo CSV).

### 8.3 Calcular as métricas

```bash
.venv/Scripts/python.exe src/p8_evaluation/extraction_metrics.py
```

Escreve `reports/calibration/extraction_eval.json` e `reports/calibration/reliability_diagram.png`:

| Métrica | Significado |
|---|---|
| `precision_weighted` | % de factos certos no grafo inteiro. Como a amostra foi sorteada por nível, cada nível pesa o que pesa no total de factos |
| `levels` | precisão em cada nível de confiança, com intervalo de Wilson a 95% (barras do diagrama) |
| `ece` | Expected Calibration Error: distância média entre a confiança e a precisão real (0 = perfeito) |
| `precision_at_min_confidence` | precisão e cobertura se só se guardarem os factos com confiança ≥ x (primeira pista para H3) |
| `agreement` | κ de Cohen entre os dois anotadores |
| `recall.by_min_confidence` | das coisas que a sinopse diz, quantas o LLM encontrou, para cada limiar |

Pode correr-se a meio da anotação: usa só as linhas preenchidas. Se existir a anotação do Claude (8.4), o relatório
inclui também `claude_vs_humans`: em quantos factos a anotação do Claude concorda com a vossa, e o κ.

### 8.4 Comparar modelos (anotação completa feita pelo Claude)

```bash
.venv/Scripts/python.exe src/p8_evaluation/compare_models.py data/extraction/facts_<run1>.json data/extraction/facts_<run2>.json
```

Para comparar modelos sem anotar uma amostra de cada um, há uma anotação dos 100 filmes inteiros em
`data/annotation/claude/gold_claude.json`. **Foi feita pelo Claude (um modelo de IA), não por vocês**, e o ficheiro
di-lo. Para cada filme e relação lista os valores que a sinopse suporta:

- `core`: dito na sinopse ou implicação inevitável (conta para o recall);
- `acceptable`: implicação defensável.

Um facto conta como certo se o valor estiver numa das duas listas. Quando um modelo propõe um valor que o anotador
nunca viu, vai para `to_review_<run>.txt`; o veredicto fica em `reviewed_additions`, para todos os modelos serem
julgados da mesma forma. Os rótulos de cada facto ficam em `fact_labels_claude_<run>.csv`.

Saídas em `reports/calibration/`: `model_comparison.md` (a tabela), `model_comparison.json` e
`model_comparison_calibration.png` (precisão por nível de confiança, um traço por modelo).

## 9. Perguntas de template

```bash
.venv/Scripts/python.exe src/p9_questions/template_questions.py --verify-fuseki
```

Gera 300 perguntas (100 de 1 salto, 100 de 2, 100 de 3) a partir de 16 modelos sobre realizadores, atores,
argumentistas, géneros e filmes. Exemplos:

| Saltos | Pergunta | Caminho no grafo |
|---|---|---|
| 1 | Who directed The Avengers? | filme → realizador |
| 2 | Which other films were directed by the director of Batman Begins? | filme → realizador → filmes |
| 3 | Which actors starred in the other films by the director of Guardians of the Galaxy Vol. 2? | filme → realizador → filmes → atores |

Cada pergunta guarda a entidade de partida (só se usam nomes que não se repetem no grafo), a consulta SPARQL e as
respostas certas (entre 1 e 25). `--verify-fuseki` volta a correr cada consulta no Fuseki e confirma que dá o mesmo.
Resultado em `data/benchmark/template_questions.json` e resumo em `reports/benchmark/`.

Estas perguntas só usam metadados: são o **grupo de controlo**. O grafo base e o enriquecido devem acertar o mesmo
nelas.

---

## 10. Perguntas mistas

```bash
.venv/Scripts/python.exe src/p9_questions/mixed_questions.py
```

150 perguntas que juntam metadados e enredo, todas a partir de uma entidade com nome (como a do Nolan e do
jornalista na proposta). São 5 modelos, 30 perguntas cada:

| Modelo | Exemplo | Saltos |
|---|---|---|
| filmes de um realizador | Which films directed by Christopher Nolan whose protagonist wants success? | 2 |
| filmes de um ator | Which films starring Tom Hardy that are set in the 19th century? | 2 |
| outros filmes do elenco de um filme | Which other films starring actors from The Avengers whose antagonist is an artificial intelligence? | 3 |
| atores de um realizador | Which actors who worked with Joss Whedon starred in a film that is set in World War II? | 3 |
| realizadores de um ator | Who directed a film starring Chris Hemsworth that is set in a fantasy world? | 3 |

As 9 relações do enredo aparecem todas (15–19 perguntas cada). Cada pergunta tem 1–25 respostas certas (1.7 em
média), e a condição do enredo tem de excluir alguns candidatos.

**De onde vêm as respostas certas.** A parte dos metadados vem do grafo base. A parte do enredo vem da anotação dos
100 filmes feita pelo Claude (`benchmark.mixed_plot_gold`), **nunca dos factos do extrator** que estamos a avaliar.
A proposta pede que todos os candidatos possam ser rotulados à mão e que se audite uma amostra. Por isso a auditoria
é por candidato, às cegas (`src/p9_questions/mixed_audit.py`): para 30 perguntas sorteadas, cada filme em que a
condição do enredo é verificada dá uma linha (filme, sinopse, afirmação, ex. "protagonist occupation: spy"), partilhada
pelas perguntas que precisam dela. São 187 linhas em `data/annotation/mixed_audit_sheet.csv`; o rótulo do Claude fica
escondido em `mixed_audit_key.json`. Cada um marca `1` (a sinopse suporta) ou `0` na sua coluna, e as discordâncias
decidem-se em `final`. Depois:

```bash
.venv/Scripts/python.exe src/p9_questions/mixed_audit.py --score
```

recalcula as respostas certas dessas 30 perguntas a partir dos vossos rótulos e escreve
`reports/benchmark/mixed_audit.{json,md}`: κ entre vocês, κ e precisão/recall do Claude contra vocês, quantas
perguntas ficam com as mesmas respostas, e o F1 de cada corrida com o gold do Claude e com o vosso.

`keyword_equivalent` marca as perguntas que as keywords do TMDB sozinhas resolveriam: são só 23 das 150. As outras
127 precisam mesmo de factos do enredo, o que é o ponto de H1.

## 11. Sistemas de resposta e comparações

```bash
.venv/Scripts/python.exe src/p10_qa/run_matrix.py --until 08:00
```
```bash
.venv/Scripts/python.exe src/p10_qa/qa_metrics.py
```

**Regras iguais para todos:** o mesmo LLM (`qa.model`, por omissão `qwen2.5:7b`, o da proposta, temperatura 0), as
mesmas perguntas e as mesmas métricas.

**Protocolo sem fugas de informação do teste** (desde 3 Dez):

- **Cada sistema só recebe o texto da pergunta** (`run_qa.public()`: `id` e `question`). Não recebe as respostas, o nº
  de saltos, o template, a restrição do enredo, o SPARQL nem a entidade de partida.
- **A entidade de partida encontra-se no texto** (`GraphView.link`): é o nome mais comprido de um filme ou pessoa do
  grafo que aparece na pergunta como palavra inteira, respeitando maiúsculas. Os nomes ambíguos ficam de fora. Nas 450
  perguntas de teste encontra sempre a entidade certa.
- **Afinação só nos conjuntos de desenvolvimento** (`mixed_dev`, 75 perguntas, e `template_dev`, 45). São gerados com
  outra semente (`benchmark.dev_seed`) e sem repetir perguntas do teste:
  ```bash
  .venv/Scripts/python.exe src/p9_questions/mixed_questions.py --dev
  .venv/Scripts/python.exe src/p9_questions/template_questions.py --dev
  .venv/Scripts/python.exe src/p10_qa/run_matrix.py --dev --out data/qa/dev/<versão> [--systems S3]
  .venv/Scripts/python.exe src/p10_qa/qa_metrics.py --dev --runs data/qa/dev/<versão> --out reports/qa/dev/<versão>
  .venv/Scripts/python.exe src/p10_qa/error_analysis.py --dev --runs data/qa/dev/<versão> --out reports/qa/dev/<versão>
  ```
  Os conjuntos de teste só correm uma vez, depois de as opções estarem fixas em `config/settings.yaml`.
- **Os pedidos longos são recusados, nunca cortados.** O Ollama cortava os pedidos sem avisar acima de 4096 tokens. Por
  isso o `llm.py` usa a API nativa com `num_ctx = qa.context_tokens` e dá erro se o pedido não couber.

| Sistema | O que faz | Chamadas ao LLM por pergunta |
|---|---|---|
| **B0** | o LLM sozinho, de memória | 1 |
| **B1** | pesquisa de texto: BM25 + embeddings `bge-m3` sobre um documento por filme (metadados, keywords, sinopse), fusão por posição, 6 melhores documentos | 1 |
| **B2** | o LLM escreve o SPARQL a partir da descrição do esquema; uma nova tentativa se der erro ou vazio | 1–2 |
| **S1** | uma chamada planeia o caminho (seguir / filtrar / excluir) e o grafo executa-o, corrigindo a direção das relações | 1 |
| **S2** | agente Plan-on-Graph: sub-objetivos, uma ação por chamada (seguir, filtrar, voltar atrás, responder), memória; becos sem saída desfeitos | 2–7 |
| **S3** | todos os caminhos que existem a partir da entidade, de 1 a 3 passos, vão para o JSON schema como lista fechada: o LLM só pode escolher caminhos reais. As respostas são as entidades do melhor caminho | 1 |
| **S3F** | a variante GCR da proposta: um Qwen2-0.5B afinado com LoRA escreve o caminho, e a descodificação (beam search, 5 feixes) só pode seguir tokens de caminhos da mesma lista do S3 (uma trie). A relevância é a probabilidade do caminho no modelo | 0 (não usa o LLM partilhado) |

**S3F: treino do modelo de caminhos** (`src/p10_qa/path_model.py`; precisa do extra `pathmodel` do `pyproject.toml`,
com o torch CUDA instalado primeiro a partir do índice do PyTorch):

```bash
.venv/Scripts/python.exe src/p10_qa/path_model.py data    # 3973 perguntas de treino -> data/models/path_model/train.jsonl
.venv/Scripts/python.exe src/p10_qa/path_model.py train   # LoRA, 3 épocas, 22 min nesta GPU -> data/models/path_model/adapter/
```

As perguntas de treino são geradas com os mesmos 16 modelos de template e 5 mistos ("shortest paths from training
templates" na proposta), mas só em entidades que nenhuma pergunta de desenvolvimento ou de teste usa com esse modelo; os
valores do enredo vêm dos factos extraídos, nunca da anotação do Claude. O alvo é o caminho que dá as respostas. 5%
ficam de fora para ver a perda (`training.json`). O modelo descarrega-se do Hugging Face na primeira vez (~1 GB).

No treino de 5 Dez a perda nos 5% de fora ficou abaixo de 0.001 logo na 1.ª época. Não quer dizer muito: o modelo de
template fixa o caminho, e as perguntas de fora são dos mesmos modelos. O S3F está, portanto, dentro da distribuição dos
templates do benchmark (como o GCR nos splits de treino dos seus datasets); só as entidades âncora são novas. O teste a
sério são os conjuntos de desenvolvimento: uma corrida (`reports/qa/dev/s3f_v1/`) deu 70.2% de F1 em mixed_dev no
enriquecido (igual ao S3) e 96.1% em template_dev (S3: 93.9%), a 1.4 s por pergunta contra 8.2 s. Ficou
`qa.s3f_beams: 5`, sem mais afinação, e o teste correu uma vez.

**O S1 corre em SPARQL** (como diz a proposta): `src/p10_qa/sparql_check.py` compila cada plano que o S1 executou
numa consulta SPARQL (`GraphView.to_sparql`) e corre-a no mesmo grafo com o rdflib. Nos 900 planos das corridas de
teste, as respostas são exatamente as mesmas (`reports/qa/s1_sparql.md`, com um exemplo de consulta).

**Melhorias escolhidas no desenvolvimento** (opções em `qa:` no `settings.yaml`):

| Opção | Sistemas | O que faz |
|---|---|---|
| `repair` | S1 | se o plano segue uma relação na direção errada (por exemplo `directed_by` a partir de um realizador), usa a inversa (`directed`) |
| `keyword_fallback: 0.2` | S1, S3 | um filme sem o facto do enredo passa no filtro, com pontuação 0.2, se uma keyword do TMDB tiver o valor como palavra inteira |
| `s3_kind` | S3 | só lista os caminhos que acabam no tipo de entidade que a pergunta pede ("Which films" dá filmes; "Who directed" dá realizadores; "Which actors" dá atores) |
| `s3_guide` | S3 | explica os passos ao modelo, com 4 exemplos de nomes inventados |
| `s3_sizes` | S3 | mostra quantas entidades cada caminho alcança, por exemplo `[12 films]` |
| `s3_select: walk1` | S3 | as respostas são todas as entidades do melhor caminho, sem segunda chamada |
| `plain_systems: [S2]` | S2 | o S2 corre sem estas opções, porque com elas ficou pior no desenvolvimento |

O módulo `p0_commons/kg_view.py` dá nomes às relações (`cast`, `starred_in`, `directed_by`, `directed`,
`written_by`, `wrote`, `genre`) e aos filtros: as 9 relações do enredo, que só existem no grafo enriquecido, e
`keyword`, que existe nos dois. Assim o grafo base também pode tentar responder com as keywords, o que torna justa a
comparação "para além das keywords". Cada resposta leva uma pontuação: o produto das confianças dos factos do enredo
no caminho (os metadados valem 1).

**A matriz** (`run_matrix.py`, por esta ordem, retomando o que já está feito):

| | Perguntas mistas (150) | Perguntas de template |
|---|---|---|
| B0, B1 | uma vez (não usam o grafo) | as 300 |
| S1 | base e enriquecido | as 300, nos dois grafos |
| B2, S3, S3F | base e enriquecido | 90 (subconjunto fixo), nos dois grafos |
| S2 | base e enriquecido | 60 (subconjunto fixo), nos dois grafos |

Cada corrida fica em `data/qa/runs/<sistema>_<grafo>_<perguntas>.jsonl`, uma linha por pergunta, com as respostas, a
pontuação, as chamadas, o tempo e o raciocínio (o plano do S1, as ações do S2, os caminhos escolhidos pelo S3).

**As métricas** (`qa_metrics.py` → `reports/qa/qa_results.md`, `qa_results.json`, `risk_coverage.png`):

| Métrica | Significado |
|---|---|
| Hits@1 | a primeira resposta está certa |
| F1 | estrito, por IRI: acertou as respostas certas sem acrescentar erradas |
| Respondidas | % de perguntas com pelo menos uma resposta |
| Alucinação | % de respostas que não são entidades do grafo (nomes inventados) |
| Sem suporte | a alucinação da proposta: % de respostas fora do grafo ou, no B1, fora dos documentos que recuperou |
| Faithfulness | % de respostas alcançáveis a partir da entidade de partida no nº de saltos da pergunta |
| Chamadas, s/pergunta | custo |

**As comparações:**
- **H1:** cada sistema com grafo, base × enriquecido, nas mistas; as de template são o controlo. `H1-no-keyword`:
  o mesmo nas 127 mistas que as keywords não resolvem.
- **H2:** taxa sem suporte de S1–S3F no enriquecido × B0 e B1 (bootstrap da razão); e o F1 × B0, B1, B2.
- **Estratégias:** S1 × S2 × S3, e S3 × S3F.

Cada comparação de F1 tem um bootstrap emparelhado: diferença, intervalo de confiança de 95% e P(B > A). Para **H3**,
só se mantêm as respostas cuja pontuação atinge um limiar, e compara-se a precisão das respostas mantidas com a de
deitar fora o mesmo número de respostas ao acaso (que é a do limiar 0); também a curva risco–cobertura por pergunta.

### Afinação no desenvolvimento (3 Dez)

Tudo nos conjuntos de desenvolvimento. Corridas em `data/qa/dev/<versão>`; relatórios e análise de erros em
`reports/qa/dev/<versão>`. F1 nas perguntas mistas (75), grafo enriquecido, salvo indicação:

| Versão | O que mudou | S3 | S1 |
|---|---|---|---|
| v0 | código corrigido: só o texto da pergunta, entidade encontrada no texto, caminhos de 1 a 3 passos, pedidos nunca cortados | 37.8% | 14.1% |
| v1 | + filtro por tipo de resposta, guia, contagens, keywords, respostas do melhor caminho; S1 com direção corrigida e keywords | 57.1% | 37.0% (offline, exato) |
| v2 | o filtro passa a ler também a função pedida ("Who directed" dá realizadores) | **70.2%** | — |
| v3 | v2 sem o guia e sem as contagens | 66.9% | — |

Ablações sobre a v2, uma opção desligada de cada vez: sem o filtro por tipo 48.4% (−21.8); sem as keywords 67.8%
(−2.4); sem o guia 71.4% (+1.2); sem as contagens 70.8% (+0.6). O guia e as contagens sozinhos não fazem diferença,
mas tirar os dois juntos custa 3.3 pontos (v3), por isso ficam. A v2 também é a melhor nas perguntas de template
(93.9% nos dois grafos) e no grafo base (38.9% nas mistas).

O S2 com a direção corrigida e as keywords ficou pior (23.8% contra 29.9%), por isso corre sem elas
(`plain_systems`). O código do S2 assim é igual ao das corridas de teste de 2 Dez, que continuam válidas.

**O caminho certo não é um teto rigoroso.** Em 13 perguntas o S3 acerta mais do que o caminho certo, porque falta o
facto no grafo e escolhe um valor vizinho que existe: "young adult" por "teenager", "investigation" por "uncover the
truth". Os caminhos são uma lista fechada de caminhos que dão resultado, e isso compensa parte das falhas da extração.

**Onde o S3 v2 ainda falha** (mistas de desenvolvimento): extração 25%, relação ou valor do enredo errado 16%,
caminho de metadados diferente 9% (nas perguntas "Who directed…" escolhe `follow starred_in > follow directed_by >
filter … via directed`, que se aproxima do pedido). Escolha final: 0%.

---

## Estado atual e checkpoint de 16 Nov

Snapshot de 100 filmes. Extração final com `gemma3:12b` no Ollama (run `ce4ad2feffd5`), escolhido na comparação
de modelos da noite de 15 para 16 Nov.

| Entregável da checkpoint | Estado | Números |
|---|---|---|
| Grafo base | feito | 22 855 triplos, 0 violações SHACL, no Fuseki |
| Grafo enriquecido | feito, com `gemma3:12b` | 964 factos para 99 filmes, 8676 triplos, 0 violações SHACL, no Fuseki |
| Precisão da extração | folha pronta (do `gemma3:12b`), **falta anotar** | 200 factos, 40 por nível de confiança |
| Calibração | script e diagrama prontos, **falta anotar** | sai da mesma folha |
| Perguntas de template | feito | 300 perguntas (100 por nº de saltos), 0 diferenças no Fuseki |
| Comparação de modelos | feita, **com a anotação do Claude** | 8 corridas, tabela abaixo |

### Comparação de modelos (anotação do Claude, não humana)

Todos os factos de cada corrida foram avaliados contra a anotação completa dos 100 filmes feita pelo Claude
(secção 8.4). "≥3/5" é a votação por maioria; "recall core" é a fração dos valores claramente ditos nas sinopses que
a corrida encontrou com ≥3/5.

| Corrida | Factos/filme | Precisão (todos) | Precisão (≥3/5) | Recall core (≥3/5) | ECE | Factos 5/5 errados | s/filme |
|---|---|---|---|---|---|---|---|
| qwen2.5:3b | 23.0 | 18% | 28% | 0.60 | 0.36 | 64% | 18 |
| llama3.2:3b | 24.8 | 20% | 31% | 0.62 | 0.29 | 60% | 18 |
| gemma3:4b | 11.8 | 34% | 37% | 0.67 | 0.43 | 57% | 47 |
| qwen2.5:7b | 16.1 | 27% | 34% | 0.70 | 0.39 | 60% | 55 |
| **gemma3:12b** | 9.6 | **44%** | **51%** | **0.76** | 0.33 | **42%** | 97 |
| gemma3:4b + prompt v2 + shuffle | 15.9 | 30% | 43% | 0.67 | **0.22** | 41% | 38 |
| qwen2.5:3b + shuffle | 30.2 | 16% | 28% | 0.55 | 0.27 | 61% | 18 |
| qwen2.5:3b + prompt v2 + shuffle | 29.7 | 16% | 28% | 0.55 | 0.27 | 60% | 18 |

Gráfico: `reports/calibration/model_comparison_calibration.png`. Tabela gerada: `reports/calibration/model_comparison.md`.

**O que mostra**

- **O modelo maior é o melhor:** o `gemma3:12b` é o mais preciso, o que mais encontra e o que menos erra com 5/5.
  É o que alimenta agora o grafo enriquecido e a folha de anotação.
- **Porque é que os modelos pequenos erram com confiança alta:** quando a sinopse não diz nada, escolhem os primeiros
  valores da lista (Australia, France, Germany; at sea, desert). Fazem-no nas 5 respostas, por isso o erro sai com
  5/5 e a self-consistency não o apanha.
- **O `--shuffle` com o prompt v2 corrige isso num modelo que lê o texto:** no `gemma3:4b` o ECE cai de 0.43 para
  0.22 e a precisão por maioria sobe de 37% para 43%, sem perder recall. No `qwen2.5:3b` só melhora a calibração
  (0.36 → 0.27): os palpites ficam espalhados por 1/5 e 2/5, mas continuam a ser palpites.
- **A época é a pior relação** em todos os modelos (22% no `gemma3:12b`): assumem "present day" sem pistas no
  texto. O vocabulário também tem lacunas ("thief", "superhero") que obrigam a escolher o valor mais próximo.
- **Velocidade:** o `gemma3:12b` demora ~97 s por filme neste PC (GPU de 4 GB), ou seja ~54 h para 2000 filmes.
  Para o N final é preciso uma GPU maior (portátil do Ivan ou outra) ou um N menor.

**A anotação do Claude é provisória.** Serve para comparar modelos de forma igual, mas os números da proposta têm de
vir da vossa anotação. Quando anotarem a folha de precisão, o `extraction_metrics.py` diz também quanto o Claude
concorda convosco (`claude_vs_humans`).

**O que falta para a checkpoint:** anotar `precision_sheet.csv` (agora do `gemma3:12b`) e correr
`src/p8_evaluation/extraction_metrics.py`. As folhas não vão para o git (`data/` é ignorado); partilhem o CSV por
outro meio para os dois anotarem.

**Próxima experiência sugerida:** `gemma3:12b` com `--prompt config/prompts/extraction_prompt_v2.txt --shuffle`
(~3 h neste PC). É a combinação que deve dar a melhor precisão e calibração ao mesmo tempo.

## Checkpoint de 3 Dez

| Entregável da checkpoint | Estado | Números |
|---|---|---|
| 150 perguntas mistas | feitas; respostas do enredo pela anotação do Claude, **falta a auditoria humana** de 30 | 5 modelos × 30, 9 relações, 23 resolúveis só com keywords |
| B0, B1, B2 | feitos | B1: 100 documentos, BM25 + `bge-m3`; B2 com nova tentativa |
| S1, S2 nos dois grafos (H1, H2) | feitos | mistas completas (150); template: S1 em 300, S2 em 60 |
| S3 e ranking por confiança (H3) | feitos | mistas completas; template em 90; curva risco–cobertura |
| Métricas | feitas | Hits@1, F1, alucinação, faithfulness, chamadas, latência, bootstrap emparelhado |
| Afinação e teste | feitos | opções escolhidas só no desenvolvimento; S1 e S3 corridos uma vez no teste a 3–4 Dez |

### Resultados no teste (corrida única com as opções fixas, 3–4 Dez)

As opções escolhidas no desenvolvimento (secção 11, "Afinação no desenvolvimento") ficaram fixas em
`config/settings.yaml`. Depois disso, o S1 e o S3 correram **uma só vez** nos conjuntos de teste, nos dois grafos:
- as 150 perguntas mistas;
- as perguntas de template (o S1 nas 300, o S3 em 90).

O B0, o B1, o B2 e o S2 são as corridas de 2 Dez, porque o código deles não mudou. As corridas antigas do S1 e do S3,
com o relatório de 2 Dez, estão em `data/qa/archive/2026-12-03_superseded_S1_S3/`.

Nenhuma pergunta deu erro e nenhum pedido foi recusado por ser longo: o maior tem 28 mil caracteres, para uma janela
de 20 480 tokens. Os relatórios são `reports/qa/qa_results.md` e `reports/qa/error_analysis.md`. **Continuam a ser
números provisórios:** a parte do enredo das respostas certas vem da anotação do Claude, que ainda não foi auditada.

| Sistema | Grafo | Hits@1 | F1 | Respondidas | Alucinação | Faithfulness | Chamadas/perg. | s/perg. |
|---|---|---|---|---|---|---|---|---|
| B0 (só o LLM) | — | 16.0% | 15.8% | 98.0% | 49.8% | 42.1% | 1.0 | 1.7 |
| B1 (RAG: BM25 + `bge-m3`) | — | 36.0% | 33.8% | 94.7% | 3.2% | 81.7% | 1.0 | 18.7 |
| B2 (texto → SPARQL) | base | 0.7% | 1.1% | 1.3% | 0.0% | 100% | 2.0 | 13.8 |
| B2 | enriquecido | 17.3% | 18.3% | 22.7% | 0.0% | 100% | 1.8 | 22.5 |
| S1 (plano numa chamada) | base | 10.7% | 11.0% | 21.3% | 0.0% | 100% | 1.0 | 12.5 |
| S1 | enriquecido | 36.7% | 35.9% | 58.7% | 0.0% | 100% | 1.0 | 11.1 |
| S2 (agente PoG-lite) | base | 12.0% | 16.9% | 100% | 0.0% | 32.5% | 5.9 | 33.2 |
| S2 | enriquecido | 30.7% | 34.6% | 100% | 0.0% | 34.9% | 5.9 | 55.6 |
| S3 (lista fechada de caminhos) | base | 35.3% | 43.7% | 100% | 0.0% | 94.7% | 1.0 | 5.1 |
| S3 | enriquecido | **68.7%** | **67.6%** | 100% | 0.0% | 100% | 1.0 | 10.0 |
| S3F (modelo de 0.5B afinado) | base | 28.0% | 41.2% | 100% | 0.0% | 85.7% | 0 | 1.2 |
| S3F | enriquecido | **70.0%** | **68.4%** | 100% | 0.0% | 100% | 0 | 1.3 |

**Antes e depois da afinação** (F1 nas mistas):

| Sistema | Grafo | 2 Dez | Opções fixas |
|---|---|---|---|
| S3 | enriquecido | 50.1% | 67.6% |
| S3 | base | 25.2% | 43.7% |
| S1 | enriquecido | 18.0% | 35.9% |
| S1 | base | 9.6% | 11.0% |

No desenvolvimento, o S3 tinha 70.2%, e no teste fica 2.6 pontos abaixo: as opções não ficaram presas ao conjunto de
desenvolvimento. Há um senão: como os 99 filmes são os mesmos, 44 das 75 perguntas de desenvolvimento partem de uma
entidade que também aparece no teste.

Diferenças de F1 com bootstrap emparelhado (2000 reamostragens); "sim" quando o IC de 95% não inclui o zero.

| Hipótese | Comparação | Δ F1 | IC 95% | Significativa |
|---|---|---|---|---|
| H1 | S1 base → enriquecido | +0.249 | [+0.174, +0.322] | sim |
| H1 | S2 base → enriquecido | +0.178 | [+0.119, +0.238] | sim |
| H1 | S3 base → enriquecido | +0.239 | [+0.167, +0.314] | sim |
| H1 | B2 base → enriquecido | +0.172 | [+0.119, +0.231] | sim |
| H2 | B0 → S3 enriquecido | +0.518 | [+0.445, +0.589] | sim |
| H2 | B1 → S3 enriquecido | +0.338 | [+0.263, +0.414] | sim |
| H2 | B2 enriquecido → S3 enriquecido | +0.493 | [+0.415, +0.567] | sim |
| H2 | B1 → S1 enriquecido | +0.021 | [−0.066, +0.105] | não (empate) |
| H2 | B1 → S2 enriquecido | +0.008 | [−0.076, +0.089] | não (empate) |
| RQ2 | S1 → S2 (enriquecido) | −0.013 | [−0.083, +0.059] | não (empate) |
| RQ2 | S1 → S3 (enriquecido) | +0.317 | [+0.241, +0.394] | sim |
| RQ2 | S2 → S3 (enriquecido) | +0.330 | [+0.258, +0.397] | sim |
| H1 | S3F base → enriquecido | +0.272 | [+0.202, +0.339] | sim |
| H2 | B1 → S3F enriquecido | +0.345 | [+0.268, +0.420] | sim |
| RQ2 | S3 → S3F (enriquecido) | +0.008 | [−0.037, +0.052] | não (empate) |
| RQ2 | S3 → S3F (template, 90) | +0.049 | [+0.013, +0.095] | sim |

As restantes comparações de H2 estão em `qa_results.md`: o S1 e o S2 ganham ao B0 e ao B2.

**H1, o enriquecimento ajuda para lá das keywords: confirmada.** Os cinco sistemas com grafo melhoram, de +0.17 a
+0.27 (S3F +0.272), e nenhum intervalo inclui o zero. O grafo base já tem as keywords do TMDB, por isso o ganho é para lá delas. Nas
127 perguntas que as keywords sozinhas não resolvem (`H1-no-keyword` em `qa_results.md`) o ganho mantém-se: S1 +0.258
[+0.189, +0.332], S2 +0.173, S3 +0.204 [+0.125, +0.283], S3F +0.219 [+0.143, +0.293], B2 +0.195, todos com o IC
acima de zero. Nas 23 que dá para
resolver só com keywords, o S1 passa de 43.5% no grafo base para 63.8% no enriquecido, porque um filme sem o facto
passa o filtro se tiver a keyword.

**H2, o grafo alucina menos do que o LLM sozinho e o RAG: confirmada.** A proposta define alucinação como "answer
entities not in the KG or context", por isso a medida é a taxa de respostas **sem suporte**: entidades que não existem
no grafo ou, no B1, que não aparecem nos documentos que recuperou (`context_misses` em `qa_metrics.py`). Os sistemas
com grafo só respondem com entidades do grafo (0%). O B0 tem 49.8% nas mistas e 43.0% nas de template; o B1 tem 3.2% e
1.2%. Diferença (bootstrap da razão, emparelhado): −0.498 [−0.573, −0.421] contra o B0 e −0.032 [−0.063, −0.008]
contra o B1, para o S1, o S2, o S3 e o S3F (todos têm 0%).

**Em F1, só o S3 e o S3F batem o RAG.** O S3 enriquecido ganha aos três baselines, incluindo +0.34 ao B1, o mais
forte (S3F: +0.35). O S1 e
o S2 ganham ao B0 e ao B2 mas empatam com o B1. A diferença está nas perguntas de 3 saltos:

| F1 por nº de saltos | 2 saltos (60 perguntas) | 3 saltos (90 perguntas) |
|---|---|---|
| B0 | 32.5% | 4.7% |
| B1 | 58.7% | 17.2% |
| S1 enriquecido | 52.3% | 25.0% |
| S2 enriquecido | 56.9% | 19.8% |
| S3 base | 56.9% | 34.9% |
| S3 enriquecido | 75.6% | 62.3% |
| S3F enriquecido | 73.4% | 65.0% |

**RQ2, que estratégia: S3 ≈ S3F > S1 ≈ S2.**
- O S3 ganha aos outros dois: +0.32 ao S1 e +0.33 ao S2.
- O S1, agora com a direção corrigida, empata com o S2 (−0.01).
- O S3 é também o mais barato dos que usam o LLM: 1 chamada e 10 s por pergunta, contra 5.9 chamadas e 56 s no S2.
- O S3F (teste corrido uma vez, a 5 Dez) empata com o S3 nas mistas (68.4% contra 67.6%; +0.008 [−0.037, +0.052]) e
  ganha-lhe nas de template (95.5% contra 90.5%; +0.049 [+0.013, +0.095]), sem chamar o LLM partilhado e a 1.3 s por
  pergunta. Foi treinado com os mesmos modelos de pergunta (noutras âncoras): mostra que um modelo pequeno aprende a
  passar da formulação ao caminho, não que generaliza para formulações novas. Erros do S3F: extração 36%, valor do
  enredo vizinho 16%, caminho de metadados 0%.

**H3, abster-se pela confiança: confirmada para a precisão, não para a calibração.** A pergunta certa é se deitar fora
as respostas de pontuação baixa sobe a precisão **mais do que deitar fora o mesmo número ao acaso** (que deixa a
precisão igual à do limiar 0). Por resposta (tabela "H3: precisão das respostas mantidas" em `qa_results.md`):

| Sistema (mistas, enriquecido) | Respostas mantidas | Precisão | Ganho sobre o acaso | IC 95% |
|---|---|---|---|---|
| S3, limiar 0 | 100% | 48.8% | — | — |
| S3, limiar 0.4 | 78.6% | 56.3% | +0.076 | [+0.028, +0.135] |
| S3, limiar 1.0 | 64.2% | 57.0% | +0.082 | [+0.009, +0.168] |
| S1, limiar 0 | 100% | 42.5% | — | — |
| S1, limiar 0.4 | 69.3% | 51.9% | +0.093 | [+0.014, +0.184] |
| S1, limiar 1.0 | 58.3% | 54.9% | +0.123 | [+0.015, +0.246] |
| S3F, limiar 0 | 100% | 51.8% | — | — |
| S3F, limiar 0.2 | 55.8% | 73.1% | +0.213 | [+0.129, +0.303] |
| S3F, limiar 0.8 | 43.5% | 77.4% | +0.256 | [+0.160, +0.365] |

O S2 não ganha nada (−0.003 a 0.000): pára muitas vezes antes do filtro do enredo, por isso a pontuação dele não
depende dos factos. O custo é a cobertura: o S3 passa a responder a 75–85% das perguntas e o F1 sobre todas cai de
67.6% para 54–62%. O risco por pergunta (1 − Hits@1 das respondidas) quase não mexe (31.3% → 30.4%), porque a
pergunta fica respondida enquanto lhe restar uma resposta.

A confiança **não está calibrada**: na anotação de referência, um facto 5/5 está certo 58% das vezes (ECE 0.33). Serve
para ordenar, não como probabilidade. A calibração com a anotação humana (`extraction_metrics.py`) ainda falta.

**α da pontuação.** A pontuação é relevância × (∏ confianças)^α. No S1, S2 e S3 a relevância é constante (o caminho
escolhido), por isso α só reescala as pontuações: não muda nenhuma ordem, nem as curvas (os limiares passam a ser
outros números). Fica α = 1. Só no S3F a relevância varia (a probabilidade do caminho no modelo): por isso, no S3F, até o limiar 0.2 deita fora
44% das respostas (e o limiar 1.0 todas), mas o ganho sobre o acaso sobe para +0.21 a +0.26.

**Controlo: perguntas de template.** Estas perguntas só usam metadados, por isso o grafo enriquecido não devia mudar
nada.

| Sistema | n | F1 base | F1 enriquecido | Δ F1 | IC 95% |
|---|---|---|---|---|---|
| B0 | 300 | 22.1% | — | | |
| B1 | 300 | 49.4% | — | | |
| B2 | 90 | 55.6% | 56.6% | +0.010 | [−0.067, +0.086] |
| S1 | 300 | 48.4% | 50.6% | +0.022 | [−0.018, +0.063] |
| S2 | 60 | 55.4% | 57.4% | +0.021 | [−0.087, +0.123] |
| S3 | 90 | 91.3% | 90.5% | −0.007 | [−0.039, +0.020] |
| S3F | 90 | 95.5% | 95.5% | 0.000 | [0.000, 0.000] |

- **O grafo enriquecido não muda nada em nenhum dos cinco sistemas.** O ganho nas mistas vem dos factos do enredo.
- **A perda de 7 pontos do S3 no grafo enriquecido desapareceu.** O filtro por tipo de resposta tira da lista os
  caminhos que acabam no tipo errado, e os caminhos do enredo deixam de baralhar a escolha.
- **Por nº de saltos** (grafo enriquecido; o B1 não usa grafo):

  | Sistema | 1 salto | 2 saltos | 3 saltos |
  |---|---|---|---|
  | S3 | 96.5% | 94.3% | 75.7% |
  | S1 | 98.0% | 35.0% | 18.7% |
  | S2 | 67.8% | 66.6% | 28.1% |
  | B2 | 84.5% | 60.0% | 9.3% |
  | B1 | 93.9% | 44.7% | 9.4% |

- **H2 nas perguntas de template:** o S3 enriquecido ganha aos três baselines (+0.69 ao B0, +0.37 ao B1, +0.34 ao
  B2). O S1 e o S2 ganham ao B0 e empatam com o B1 e com o B2.

### Onde a solução falha (teste, mistas, grafo enriquecido)

`src/p10_qa/error_analysis.py` corre no grafo enriquecido o caminho certo de cada pergunta (`gold_steps`), a que
chamamos oráculo. Depois compara-o com o caminho que cada sistema seguiu e dá uma causa a cada pergunta que não ficou
perfeita. As causas e os exemplos estão em `reports/qa/error_analysis.md`.

**Referências:**
- **O oráculo tem F1 de 58.6%:** 62 perguntas perfeitas, faltam respostas em 58 e sobram em 48.
- **O mesmo caminho sem o filtro do enredo, só com metadados, tem 46.5%.** As perguntas têm poucas respostas
  possíveis (por exemplo, os filmes de um realizador), por isso responder sem filtrar já acerta uma parte.

| Causa | S1 | S2 | S3 |
|---|---|---|---|
| certa (F1 = 1) | 39 (26%) | 27 (18%) | 69 (46%) |
| extração: o caminho certo, mas no grafo falta ou sobra o facto | 33 (22%) | 16 (11%) | 46 (31%) |
| sem filtro do enredo | 2 (1%) | 67 (45%) | 0 |
| relação do enredo errada | 12 (8%) | 3 (2%) | 7 (5%) |
| valor do enredo errado | 1 (1%) | 1 (1%) | 14 (9%) |
| caminho de metadados errado | 63 (42%) | 36 (24%) | 10 (7%) |
| escolha: o caminho certo estava entre os 3 escolhidos, mas não em primeiro | 0 | 0 | 3 (2%) |
| keyword em vez do facto do enredo | 0 | 0 | 1 (1%) |

F1 por tipo de pergunta (30 de cada):

| Tipo | Oráculo | B1 | B2 enr. | S1 enr. | S2 enr. | S3 base | S3 enr. |
|---|---|---|---|---|---|---|---|
| filmes de um realizador (`dir_films`) | 61.4% | 55.8% | 49.2% | 52.6% | 76.7% | 56.9% | 74.8% |
| filmes de um ator (`act_films`) | 63.2% | 61.7% | 30.6% | 52.1% | 37.2% | 56.9% | 76.4% |
| realizadores de filmes de um ator (`act_directors`) | 52.1% | 6.7% | 0.0% | 39.4% | 33.2% | 53.8% | 74.8% |
| atores que trabalharam com um realizador (`dir_actors`) | 62.7% | 23.4% | 11.8% | 18.4% | 20.4% | 30.8% | 54.0% |
| outros filmes dos atores de um filme (`film_cast_films`) | 53.6% | 21.7% | 0.0% | 17.1% | 5.8% | 20.1% | 58.1% |

**1. A extração é a maior causa de erro do S3: 46 dos 81 erros.** O S3 escolheu o caminho certo, mas o grafo não tem
o facto ou tem factos a mais. Em 4 destas 46 perguntas, o caminho certo foi a segunda escolha do S3, que responde só com
a primeira.

O oráculo mostra as relações mais fracas:

| Relação | F1 do oráculo |
|---|---|
| `protagonistGoal` | 42.4% |
| `plotEvent` | 46.9% |
| `protagonistAgeGroup` | 51.2% |
| `protagonistOccupation` (a melhor) | 75.6% |
| `settingEnvironment` | 71.4% |

Em `protagonistAgeGroup`, 11 das 17 perguntas do S3 falham por extração. Melhorar o recall do extrator é o que mais
pode subir o resultado: um modelo maior, ou o prompt v2 com `--shuffle`.

**2. O S3 confunde relações e valores parecidos: 21 perguntas (14%).**
- "set in United States" vai para `settingEnvironment = urban` em vez de `narrativeLocation`. Nas 16 perguntas de
  `narrativeLocation`, o S3 escolhe outra relação em 4, três delas `settingEnvironment = urban`.
- Escolhe sinónimos próximos: "friendship" dá `loyalty` e "businessperson" dá `lawyer`.

**3. O S3 segue o caminho de metadados errado em 10 perguntas.**
- **8 são "Who directed a film starring X …":** o S3 filtra depois de chegar aos realizadores (`follow starred_in >
  follow directed_by > filter … via directed`). O resultado são os realizadores de *algum* filme com o facto, não
  necessariamente do filme com X. Em 4 delas acerta tanto como o oráculo (F1 entre 0.5 e 0.8).
- **2 são "actors who worked with Jon Favreau":** o Jon Favreau também é ator, por isso ler a pergunta como
  `follow starred_in > follow cast` é legítimo. É uma ambiguidade da formulação do benchmark ("worked with"), e não um
  erro do sistema. O mesmo acontece com o Kenneth Branagh.

**4. O S1 erra o comprimento da cadeia: 63 perguntas (42%) com caminho de metadados errado.** O plano numa só chamada
salta um passo:

| Pergunta | O que o S1 faz | Perguntas |
|---|---|---|
| "actors who worked with director X" | `follow starred_in > filter` em vez de `follow directed > follow cast > filter` | 14 |
| "other films starring actors from F" | `follow cast > filter` em vez de `follow cast > follow starred_in > filter` | 16 |
| "who directed a film starring X" | para antes do `follow directed_by` | 4 |

Também acrescenta filtros a mais. Nas perguntas de template, o S1 cai de 98% com 1 salto para 35% com 2 e 19% com 3.
O S3 evita isto porque escolhe numa lista de caminhos que existem, já filtrada pelo tipo de resposta. O mesmo filtro
podia ajudar o S1, mas isso pedia uma nova ronda no desenvolvimento e uma segunda corrida no teste, que teria de ser
declarada no relatório.

**5. O S2 nunca aplica o filtro do enredo em 67 perguntas (45%).** Responde com a vizinhança de metadados, e é por
isso que responde sempre (100%) mas só 35% das respostas são fiéis.

**6. O S3 acerta mais do que o oráculo em 28 perguntas e menos em 10.** Somando o F1 dessas perguntas, ganha 20.5 e
perde 7.0. Dos 67.6% do S3, cerca de 13.7 pontos vêm das perguntas onde passa o oráculo e 4.7 perdem-se onde fica
abaixo. Há dois casos:
- **Valor vizinho da mesma relação (14 perguntas, +9.3):** "early 20th century" dá `19th century`, "rescue" dá
  `protect someone`, "supernatural entity" dá `supervillain`. O rótulo do extrator difere do da anotação, e a lista
  fechada absorve a diferença.
- **Outro caminho que por acaso chega aos mesmos filmes (13 perguntas, +10.5):** por exemplo, os filmes do Jon Watts
  "set in United States" com `settingEnvironment = urban`. Aqui é sorte, não raciocínio: o realizador tem poucos
  filmes e quase todos passam.

No relatório, o oráculo deve aparecer como referência e não como teto. Convém mostrar também a referência só com
metadados (46.5%).

**Cuidados ao apresentar:**

- as respostas certas do enredo são do Claude e ainda não foram auditadas (folha `mixed_audit_sheet.csv`);
- 99 filmes, uma semente;
- o S3 dá ao `qwen2.5:7b` a lista fechada dos caminhos (um enum no JSON schema), não descodificação restrita; a
  descodificação restrita com um modelo afinado, como no GCR, é o S3F (`path_model.py`);
- o filtro por tipo de resposta lê a formulação das perguntas do benchmark ("Who directed", "Which actors"), por isso
  não foi testado com outras formulações;
- os 4 exemplos do guia do S3 usam as formas das perguntas do benchmark, com nomes inventados;
- as opções foram escolhidas só no desenvolvimento, e o S1 e o S3 correram uma vez no teste; o desenvolvimento e o
  teste partilham os mesmos 99 filmes;
- o B2 no grafo base quase nunca responde, porque o grafo base não tem as relações do enredo;
- o S3F foi treinado com os mesmos modelos de pergunta do benchmark (noutras âncoras), por isso está dentro da
  distribuição: o empate com o S3 não diz nada sobre formulações novas.

**O que falta (só vocês podem fazer: anotação humana)**

Abram `docs/anotar.html` no browser (duplo clique) e escolham a folha e a vossa coluna; a ferramenta esconde a coluna
do outro, guarda o progresso no browser e exporta o CSV com o mesmo formato (ver "Ferramenta de anotação" abaixo).

| Folha | Linhas | Quem | Depois correr |
|---|---|---|---|
| `data/annotation/precision_sheet.csv` | 200 factos | os dois (`annotator_1`, `annotator_2`), depois `final` nas discordâncias | `src/p8_evaluation/extraction_metrics.py` |
| `data/annotation/recall_sheet.csv` | 50 filmes × 9 relações | os dois, sozinhos (para o κ) | `src/p8_evaluation/extraction_metrics.py` |
| `data/annotation/mixed_audit_sheet.csv` | 187 pares (filme, afirmação) de 30 perguntas | os dois, depois `final` | `src/p9_questions/mixed_audit.py --score` |

Com isto saem a precisão e o recall da extração, o κ, o diagrama de fiabilidade e o ECE humanos, e a auditoria das
respostas mistas (κ, concordância com o Claude, F1 de cada sistema com o vosso gold). Quando as três folhas
estiverem preenchidas, basta um comando:

```
.venv/Scripts/python.exe report/fill_annotation.py
```

Este comando corre os dois scripts de cima e o `report/make_figures.py`, com o diagrama de fiabilidade já com as vossas
etiquetas. Escreve também `report/human_values.tex`, de onde o relatório lê os valores que hoje estão a vermelho, e
refaz o PDF. No fim imprime as frases para os slides 5 e 13 e para o guião. Um valor de uma folha ainda incompleta
(linhas sem as duas etiquetas, ou discordâncias sem `final`) continua a vermelho. Depois de ver os números, releiam
as frases à volta: o texto diz, por exemplo, que a confiança ordena os factos, e isso tem de continuar a ser
verdade com a vossa anotação.

**PDF:** `python report/build_pdf.py` compila o relatório localmente com o Tectonic e o kit IJCAI-27
(`report/ijcai27.sty`, `report/named.bst`, de https://www.ijcai.org/authors_kit) e escreve `report/final_report.pdf`.
O Tectonic usa XeTeX, onde o `times.sty` não encontra a Times, por isso a cópia que compila usa a TeX Gyre Termes, um
clone da Times. A 5 Dez dá 7 páginas: o texto acaba na página 6 e as referências ocupam o resto. O limite é de 7
páginas de conteúdo mais 1 de referências. No Overleaf (pdfLaTeX) carreguem `final_report.tex`, `references.bib`,
`ijcai27.sty`, `named.bst`, a pasta `figures/` e, depois da anotação, `human_values.tex`.

**Decidido e explicado no relatório:** ficam 100 filmes (o piloto dá 97 s por filme com o `gemma3:12b` nesta GPU de
4 GB, ~54 h para 2000, e cada pergunta mista precisa de gold verificável à mão); α = 1 (ver H3); S3F treinado,
verificado uma vez no desenvolvimento e corrido uma vez no teste (5 Dez).

### Ver o caminho de cada resposta

A proposta só pedia fidelidade (resposta apoiada por um caminho real) e análise de erros, mas o caminho também se pode
ver. `src/p10_qa/walk_traces.py` volta a correr, passo a passo, o caminho guardado do S1, S2, S3 e S3F nos dois grafos
para as 150 perguntas mistas de teste, sem chamar o LLM. Guarda as entidades que cada passo mantém e as que corta, e o
facto (com a confiança) ou a keyword que decidiu cada filtro. Confirma que o replay dá as respostas guardadas (1200 de
1200 execuções) e escreve `docs/caminhos_data.js`:

```bash
.venv/Scripts/python.exe src/p10_qa/walk_traces.py
```

`docs/caminhos.html` lê esse ficheiro: abram-no no browser (não precisa de servidor), escolham uma pergunta e um
sistema, e vêem o diagrama do caminho, com o grafo base ou o enriquecido. Ao lado estão o caminho certo (gold), as
respostas do B0 e do B1 e um limiar para testar a abstenção. A mesma página está publicada no artefacto "Caminhos no
grafo" (https://claude.ai/artifact/5Z1EJJSP2XYFTj2x4BCn7x, privado até o partilharem). O
`report/make_figures.py` desenha a partir dos mesmos dados a figura `fig_walk.pdf` do relatório e o slide 9: o S3 na
pergunta do Stanley Tucci, nos dois grafos. Se refizerem as corridas, corram `walk_traces.py` antes do
`make_figures.py`.

`docs/grafo3d.html` usa os mesmos dados para mostrar o grafo em 3D (abre também sem servidor, mas precisa de internet
para a biblioteca 3d-force-graph). Arrasta-se para rodar e a roda aproxima. Tem dois modos:

- **Explorar o grafo**: os 100 filmes, as pessoas, os géneros e, no grafo enriquecido, os valores do enredo, cada um
  ligado aos filmes onde foi extraído (a ligação é mais forte quanto maior a confiança). As keywords do TMDB são uma
  camada que se liga à parte. Procurem ou cliquem numa entidade para ver os vizinhos; num filme aparecem os factos
  extraídos com a confiança (k/5).
- **Uma pergunta**: fica a região a até 3 passos da entidade da pergunta, e o painel lista todos os caminhos de 1 a 3
  passos que existem a partir dela. É a mesma enumeração do S3 (`enumerate_paths`), refeita no browser; por omissão
  mostra só os que acabam no tipo de entidade pedido, que é a lista que o S3 viu. Os caminhos escolhidos pelo S3, S3F,
  S1 e S2 e o caminho certo têm uma marca. Clicar num caminho mostra-o no grafo: a branco o caminho até às respostas, a
  âmbar o que levava a uma resposta certa que um filtro cortou, ténue o resto.

O número de caminhos coincide com o das corridas guardadas nas 300 combinações de pergunta e grafo (para confirmar,
corram `checkWalkCounts()` na consola do browser). Cada pergunta da página 2D tem uma ligação "em 3D". A página
também está publicada no artefacto "Grafo 3D" (https://claude.ai/artifact/DrRLMSa1NVwGQCDqApKgz1, privado até o
partilharem).

**Entregas:** relatório final em `report/final_report.tex` (12 Dez, até 8 páginas a 2 colunas; PDF com
`report/build_pdf.py` ou no Overleaf, 7 páginas a 5 Dez) e apresentação (14, 16 ou 17 Dez): guião em `report/apresentacao.md` e slides no artefacto
"Movie KG Plot Enrichment" (https://claude.ai/artifact/5ZkHLJEhWMDZqdb6wRcQhs; exporta para PowerPoint/PDF).

---

## Problemas comuns

| Sintoma | Solução |
|---|---|
| `Model gemma3:12b not served` | abrir a aplicação Ollama; `ollama pull gemma3:12b` se o modelo não estiver descarregado |
| `src/p6_extraction/run_extraction.py` muito lento | normal neste PC (~97 s por filme com o 12B); usar `--limit` para testes |
| Docker Desktop não arranca (erro do `engine.sock`) | fechar o Docker Desktop, renomear `%LOCALAPPDATA%\Docker\run` e `%LOCALAPPDATA%\docker-secrets-engine` e abrir de novo |
| `src/p5_fuseki/fuseki_loader.py` falha com "connection refused" | o Fuseki não está ligado: correr o `docker compose … up -d` |
| `src/p8_evaluation/annotation.py` recusa | já existem folhas (podem ter anotações); `--force` só se quiserem mesmo apagá-las |
| `src/p10_qa/run_matrix.py` parou a meio | correr outra vez: cada corrida continua onde ficou (`data/qa/runs/*.jsonl`) |
| Testar outro modelo nas respostas | definir `QA_MODEL` (por exemplo `llama3.1:8b`) antes do comando e apagar ou mudar de sítio as corridas antigas, para não se misturarem |
| `ModuleNotFoundError: No module named 'p0_commons'` (por exemplo, depois de mudar a pasta de sítio) | reinstalar: `.venv/Scripts/python.exe -m pip install -e ".[dev]"` |

## Onde está cada coisa

| Pasta | Conteúdo |
|---|---|
| `config/` | `settings.yaml` (todos os parâmetros) e o prompt da extração |
| `ontology/` | ontologia OWL, vocabulário SKOS e shapes SHACL |
| `mappings/` | mapeamento YARRRML → RML do grafo base |
| `src/p0_commons/` | código partilhado (configuração, snapshot, vocabulário, SHACL) |
| `src/p1_…` a `src/p10_…` | um passo cada (ver "Organização do código" no início) |
| `fuseki/` | Dockerfile e configuração do servidor Fuseki |
| `data/` | tudo o que é gerado (não vai para o git) |
| `reports/` | relatórios em JSON e os diagramas, incluindo `reports/qa/` (não vão para o git) |
| `tests/` | testes automáticos com um snapshot sintético e um LLM falso |
| `docs/` | este guia, a página `caminhos.html` para ver o caminho de cada resposta e a `grafo3d.html` para navegar no grafo em 3D com todos os caminhos do S3 (as duas leem os dados de `caminhos_data.js`) |
