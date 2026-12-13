# Resultados de perguntas e respostas

## Perguntas mistas (desenvolvimento)

| Corrida | Perguntas | Hits@1 | F1 | Respondidas | Alucinação | Faithfulness | Chamadas/perg. | s/perg. |
|---|---|---|---|---|---|---|---|---|
| S2_enriched | 75 | 20.0% | 23.8% | 98.7% | 0.0% | 36.9% | 6.08 | 56.75 |
| S3_base | 75 | 18.7% | 24.9% | 100.0% | 0.0% | 94.0% | 1.0 | 11.11 |
| S3_enriched | 75 | 62.7% | 57.1% | 100.0% | 0.0% | 100.0% | 1.0 | 26.64 |

## Perguntas de template (desenvolvimento)

| Corrida | Perguntas | Hits@1 | F1 | Respondidas | Alucinação | Faithfulness | Chamadas/perg. | s/perg. |
|---|---|---|---|---|---|---|---|---|
| S3_base | 45 | 93.3% | 93.9% | 100.0% | 0.0% | 100.0% | 1.0 | 19.52 |
| S3_enriched | 45 | 86.7% | 88.3% | 100.0% | 0.0% | 100.0% | 1.0 | 16.84 |

## Comparações (F1, bootstrap emparelhado)

| Hipótese | Perguntas | A | B | Δ F1 (B−A) | IC 95% | P(B > A) |
|---|---|---|---|---|---|---|
| H1 | 75 | S3_base | S3_enriched | +0.322 | [+0.224, +0.430] | 1.00 |
| RQ2 | 75 | S2_enriched | S3_enriched | +0.334 | [+0.227, +0.432] | 1.00 |
| H1-control | 45 | S3_base | S3_enriched | -0.056 | [-0.125, +0.000] | 0.00 |

## H3: risco–cobertura (perguntas mistas, grafo enriquecido)

| Corrida | Limiar | Cobertura | Risco (1 − Hits@1 respondidas) | Precisão respondidas | F1 (todas) |
|---|---|---|---|---|---|
| S2_enriched | 0.0 | 98.7% | 79.7% | 20.9% | 23.8% |
| S2_enriched | 0.2 | 98.7% | 79.7% | 20.9% | 23.8% |
| S2_enriched | 0.4 | 88.0% | 81.8% | 20.6% | 20.9% |
| S2_enriched | 0.6 | 84.0% | 82.5% | 19.5% | 18.5% |
| S2_enriched | 0.8 | 81.3% | 83.6% | 18.6% | 17.3% |
| S2_enriched | 1.0 | 74.7% | 87.5% | 15.1% | 13.4% |
| S3_enriched | 0.0 | 100.0% | 37.3% | 53.9% | 57.1% |
| S3_enriched | 0.2 | 100.0% | 37.3% | 53.9% | 57.1% |
| S3_enriched | 0.4 | 85.3% | 37.5% | 57.2% | 51.3% |
| S3_enriched | 0.6 | 82.7% | 38.7% | 57.5% | 49.5% |
| S3_enriched | 0.8 | 77.3% | 37.9% | 58.8% | 47.3% |
| S3_enriched | 1.0 | 68.0% | 39.2% | 60.9% | 42.3% |
