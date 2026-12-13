# Resultados de perguntas e respostas

## Perguntas mistas (desenvolvimento)

| Corrida | Perguntas | Hits@1 | F1 | Respondidas | Alucinação | Sem suporte | Faithfulness | Chamadas/perg. | s/perg. |
|---|---|---|---|---|---|---|---|---|---|
| S3F_base | 75 | 28.0% | 41.2% | 100.0% | 0.0% | 0.0% | 89.3% | 0.0 | 2.29 |
| S3F_enriched | 75 | 69.3% | 70.2% | 100.0% | 0.0% | 0.0% | 100.0% | 0.0 | 1.36 |
| S3_base | 75 | 32.0% | 38.9% | 100.0% | 0.0% | 0.0% | 94.2% | 1.0 | 4.51 |
| S3_enriched | 75 | 73.3% | 70.2% | 100.0% | 0.0% | 0.0% | 100.0% | 1.0 | 8.16 |

## Perguntas de template (desenvolvimento)

| Corrida | Perguntas | Hits@1 | F1 | Respondidas | Alucinação | Sem suporte | Faithfulness | Chamadas/perg. | s/perg. |
|---|---|---|---|---|---|---|---|---|---|
| S3F_base | 45 | 95.6% | 96.1% | 100.0% | 0.0% | 0.0% | 100.0% | 0.0 | 1.05 |
| S3F_enriched | 45 | 95.6% | 96.1% | 100.0% | 0.0% | 0.0% | 100.0% | 0.0 | 1.11 |
| S3_base | 45 | 93.3% | 93.9% | 100.0% | 0.0% | 0.0% | 100.0% | 1.0 | 2.54 |
| S3_enriched | 45 | 93.3% | 93.9% | 100.0% | 0.0% | 0.0% | 100.0% | 1.0 | 4.21 |

## Comparações (F1, bootstrap emparelhado)

| Hipótese | Perguntas | A | B | Δ F1 (B−A) | IC 95% | P(B > A) |
|---|---|---|---|---|---|---|
| H1 | 75 | S3_base | S3_enriched | +0.314 | [+0.204, +0.425] | 1.00 |
| H1 | 75 | S3F_base | S3F_enriched | +0.290 | [+0.195, +0.388] | 1.00 |
| RQ2 | 75 | S3_enriched | S3F_enriched | +0.000 | [-0.048, +0.053] | 0.51 |
| H1-control | 45 | S3_base | S3_enriched | +0.000 | [+0.000, +0.000] | 0.00 |
| H1-control | 45 | S3F_base | S3F_enriched | +0.000 | [+0.000, +0.000] | 0.00 |
| RQ2 | 45 | S3_enriched | S3F_enriched | +0.022 | [+0.000, +0.067] | 0.64 |
| H1-no-keyword | 62 | S3_base | S3_enriched | +0.261 | [+0.134, +0.383] | 1.00 |
| H1-no-keyword | 62 | S3F_base | S3F_enriched | +0.231 | [+0.127, +0.333] | 1.00 |

## H2: respostas sem suporte (fora do grafo ou, no B1, fora dos documentos recuperados)

| Perguntas | A | B | A | B | Δ (B−A) | IC 95% | P(B tem menos) |
|---|---|---|---|---|---|---|---|

## H3: precisão das respostas mantidas contra abster-se ao acaso (mistas, grafo enriquecido)

Abster-se ao acaso do mesmo número de respostas deixa a precisão igual à do limiar 0; o ganho é a diferença.

| Corrida | Limiar | Respostas mantidas | Perguntas respondidas | Precisão | Recall | Ganho | IC 95% |
|---|---|---|---|---|---|---|---|
| S3_enriched | 0.0 | 100.0% | 100.0% | 49.5% | 82.5% | +0.000 | [+0.000, +0.000] |
| S3_enriched | 0.2 | 100.0% | 100.0% | 49.5% | 82.5% | +0.000 | [+0.000, +0.000] |
| S3_enriched | 0.4 | 86.3% | 81.3% | 50.6% | 72.8% | +0.011 | [-0.022, +0.056] |
| S3_enriched | 0.6 | 76.8% | 78.7% | 53.4% | 68.4% | +0.040 | [-0.018, +0.136] |
| S3_enriched | 0.8 | 73.2% | 73.3% | 54.0% | 65.8% | +0.045 | [-0.017, +0.148] |
| S3_enriched | 1.0 | 63.2% | 65.3% | 56.7% | 59.7% | +0.072 | [-0.017, +0.210] |
| S3F_enriched | 0.0 | 100.0% | 100.0% | 45.9% | 82.5% | +0.000 | [+0.000, +0.000] |
| S3F_enriched | 0.2 | 55.6% | 65.3% | 57.9% | 57.9% | +0.120 | [+0.004, +0.305] |
| S3F_enriched | 0.4 | 49.3% | 57.3% | 57.4% | 50.9% | +0.116 | [-0.013, +0.332] |
| S3F_enriched | 0.6 | 47.3% | 53.3% | 58.8% | 50.0% | +0.129 | [-0.009, +0.367] |
| S3F_enriched | 0.8 | 40.5% | 45.3% | 60.2% | 43.9% | +0.144 | [-0.025, +0.399] |
| S3F_enriched | 1.0 | 0.0% | 0.0% | – | 0.0% |  |  |

## H3: risco–cobertura (perguntas mistas, grafo enriquecido)

| Corrida | Limiar | Cobertura | Risco (1 − Hits@1 respondidas) | Precisão respondidas | F1 (todas) |
|---|---|---|---|---|---|
| S3_enriched | 0.0 | 100.0% | 26.7% | 66.0% | 70.2% |
| S3_enriched | 0.2 | 100.0% | 26.7% | 66.0% | 70.2% |
| S3_enriched | 0.4 | 81.3% | 27.9% | 68.3% | 59.1% |
| S3_enriched | 0.6 | 78.7% | 28.8% | 69.2% | 57.0% |
| S3_enriched | 0.8 | 73.3% | 27.3% | 71.5% | 54.4% |
| S3_enriched | 1.0 | 65.3% | 30.6% | 72.2% | 48.3% |
| S3F_enriched | 0.0 | 100.0% | 30.7% | 66.1% | 70.2% |
| S3F_enriched | 0.2 | 65.3% | 20.4% | 76.8% | 52.1% |
| S3F_enriched | 0.4 | 57.3% | 20.9% | 78.0% | 46.1% |
| S3F_enriched | 0.6 | 53.3% | 17.5% | 82.5% | 45.2% |
| S3F_enriched | 0.8 | 45.3% | 20.6% | 82.2% | 38.0% |
| S3F_enriched | 1.0 | 0.0% | – | – | 0.0% |
