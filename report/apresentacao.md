# Apresentação final (10 min) — guião

Slides em inglês (como o relatório), notas para quem fala em português. 13 slides, ~45 s cada. As figuras estão em
`report/figures/` (geradas por `python report/make_figures.py`); os números vêm de `reports/qa/qa_results.md` e
`reports/calibration/model_comparison.md`. Valores marcados **[pendente]** dependem da anotação humana.
Os slides estão no artefacto "Movie KG Plot Enrichment" (https://claude.ai/artifact/5ZkHLJEhWMDZqdb6wRcQhs), com
estas notas em cada slide; exporta para PowerPoint ou PDF. Os valores [pendente] dos slides 5 e 13 são as frases
que `report/fill_annotation.py` imprime no fim, depois da anotação.

---

## 1. Title (0:00–0:20)

**Enriching a Movie Knowledge Graph with LLM-Extracted Plot Facts**
Grounded multi-hop answers and when to abstain — Rodrigo Martins Ceia · Ivan Caldeira Funenga, Knowledge and
Language 2026/27

*Notas:* uma frase sobre o que fizemos: um grafo de filmes, enriquecido com factos do enredo, e comparação de formas
de responder a perguntas sobre ele.

## 2. The problem (0:20–1:05)

- TMDB: cast, crew, genres, keywords ("heist"), and a free-text overview
- "Which films directed by Christopher Nolan have a protagonist who wants success?"
  - the hops are metadata; *the protagonist's goal* is only in the overview
- LLM alone: answers from memory, invents films
- KG methods assume the fact is in the graph (BRINK, 2026: they fall back on memory)

*Notas:* as keywords são etiquetas soltas, não dizem quem é o protagonista. É este o buraco que o projeto ataca.

## 3. Goal and hypotheses (1:05–1:40)

- Build an RDF KG from TMDB + Wikidata; enrich it with LLM-extracted plot facts **with confidence**
- **H1** enrichment helps mixed questions beyond keywords
- **H2** graph-grounded systems hallucinate less than an LLM alone or text retrieval
- **H3** confidence lets the system abstain and gain precision

*Notas:* as três hipóteses da proposta; no fim volta-se a cada uma.

## 4. Pipeline (1:40–2:25)

Figura: `fig_pipeline.pdf`.

- 100 films · 22,855 triples · SHACL 0 violations · 100/100 films linked to Wikidata
- 9 plot relations, 120 SKOS values, 5 samples per overview → confidence = agreeing samples / 5
- Enriched graph: 964 facts (Gemma 3 12B), direct triple + reified `kl:PlotFact` with confidence

*Notas:* mapeamento declarativo (YARRRML/Morph-KGC), vocabulário SKOS no prompt e no JSON schema, por isso o LLM só
pode escolher valores permitidos. Porquê 100 filmes: 97 s por filme nesta GPU (~54 h para 2000) e o gold tem de ser
verificável à mão.

## 5. Is the extraction good? (2:25–3:10)

Figura: `fig_reliability.pdf` + 3 números da tabela de modelos.

- 5 open models compared; Gemma 3 12B best: precision 44% (51% at ≥3/5), recall 76%
- Confidence **ranks** facts (58% correct at 5/5 vs 21% at 1/5) but is **over-confident** (ECE 0.33)
- Small models repeat the first allowed values when the overview says nothing → shuffling values lowers ECE (0.43 → 0.22)
- Human annotation: precision **[pendente]**, κ **[pendente]**

*Notas:* referência = anotação completa feita pelo Claude, identificada como tal; a humana substitui-a.

## 6. Benchmark and protocol (3:10–3:45)

- 300 template questions (1–3 hops, SPARQL gold, Fuseki-checked) = control
- 150 mixed questions: named anchor + one plot constraint; plot gold independent of the extractor; 23 answerable by keywords
- Systems see **only the question text** (topic entity linked from the text)
- Tuned on separate dev questions; test run once with frozen options

*Notas:* é isto que torna os números honestos; o primeiro S1/S3 foi visto no teste, arquivámos e refizemos.

## 7. Systems (3:45–4:30)

| | |
|---|---|
| B0 | LLM alone (Qwen2.5-7B) |
| B1 | BM25 + BGE-M3 retrieval, 6 film documents |
| B2 | text-to-SPARQL |
| S1 | one call plans the walk; executed (and verified in SPARQL: 900/900 identical) |
| S2 | Plan-on-Graph-style agent: sub-objectives, memory, backtracking |
| S3 | LLM chooses one of the walks that **exist** in the graph (closed list, GCR idea) |
| S3F | fine-tuned Qwen2-0.5B decodes the walk under a trie of the same list (GCR) |

*Notas:* mesmo LLM para todos; a diferença é onde o grafo entra.

## 8. H1: enrichment (4:30–5:10)

Figura: `fig_enrichment.pdf`.

- Mixed: +17 to +27 F1 points for every graph system (95% CIs above 0)
- Also on the 127 questions keywords cannot answer (+17 to +26)
- Template control: no change (CIs include 0) → the gain comes from the plot facts

## 9. One question, two graphs (5:10–5:55)

Figura: `fig_walk.pdf` (versão maior no slide, `make_figures.walk_example(1.12, …)`).

- "Who directed a film starring Stanley Tucci that is set in World War II?" — S3's walk, step by step
- Enriched: Tucci → his 3 films → their directors → filter *time period = World War II* keeps Joe Johnston (fact 5/5) ✓
- Base: no plot facts and no WWII keyword for *Captain America*; the keyword *based on novel or book* keeps the two
  Hunger Games directors and drops the right one

*Notas:* é o que a página de caminhos (`docs/caminhos.html`, artefacto "Caminhos no grafo") mostra para cada uma
das 150 perguntas, sistema e grafo; o replay reproduz as respostas guardadas nas 1200 execuções. Sem grafo: o B1
respondeu *Inglourious Basterds* (um filme, não um realizador), o B0 um filme que não está no grafo.
Para as perguntas no fim: o artefacto "Grafo 3D" (`docs/grafo3d.html`) mostra esta pergunta com todos os
caminhos que o S3 podia escolher (87 do tipo pedido, entre 382) e deixa clicar em qualquer um.

## 10. H2 and strategies (5:55–6:45)

- Unsupported answers: B0 49.8%, B1 3.2%, graph systems 0%
- F1 mixed: B1 33.8% · S1 35.9% · S2 34.6% · **S3 67.6%** · **S3F 68.4%** (tie with S3: +0.8 [−3.7, +5.2])
- S3: 1 LLM call, 10 s; S2: 5.9 calls, 56 s; S3F: no LLM call, 1.3 s (trained on the benchmark's templates, other anchors)
- 3-hop questions: S3 62% vs B1 17%

*Notas:* estar ligado ao grafo não chega para acertar; o que faz a diferença é escolher entre caminhos que existem.

## 11. H3: abstention (6:45–7:40)

Figura: `fig_abstention.pdf`.

- Drop answers whose score (product of fact confidences) is below a threshold
- Precision of kept answers vs dropping the same number at random: S3 +8 points, S1 +9 to +12, S3F +21 to +26
  (its score adds the walk probability) (CIs above 0)
- Cost: S3 answers 75–85% of questions; F1 over all questions 67.6% → 54–62%
- Confidence is useful for the decision, but not calibrated

*Notas:* exemplo da Dark Knight: o facto errado tem confiança 1/5, mas o certo da Interstellar também.

## 12. Where it fails (7:40–8:40)

- Gold walk on the enriched graph: 58.6% F1 → extraction is now S3's main error (31%)
- S3: near-miss values (friendship → loyalty), location vs setting (9% + 5%)
- S1: wrong chain length (42%); S2: stops before the plot filter (45%)
- Example: "Which films directed by Quentin Tarantino whose protagonist is an assassin?" S3 → *Kill Bill: Vol. 1* ✓,
  misses *Pulp Fiction* (fact not extracted, so the gold walk misses it too); S1 → the actors of *Kill Bill*
  (plan: directed → cast → filter), not films

## 13. Conclusions (8:40–10:00)

- H1 ✓, H2 ✓ (hallucination), H3 ✓ for precision, ✗ for calibration
- Choosing among existing walks doubles text-retrieval F1, even when a fine-tuned 0.5B model chooses
- Limits: 100 films; plot gold from a reference annotation (audit **[pendente]**); one seed
- Next: calibrate confidence on annotated facts; more films; exclusions in walks

*Notas:* fechar com a frase: o enriquecimento é o que torna as perguntas mistas respondíveis, e a confiança serve para
decidir quando não responder, mesmo não sendo uma probabilidade.
