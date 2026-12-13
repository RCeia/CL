# Resultados de perguntas e respostas

## Perguntas mistas (desenvolvimento)

| Corrida | Perguntas | Hits@1 | F1 | Respondidas | Alucinação | Faithfulness | Chamadas/perg. | s/perg. |
|---|---|---|---|---|---|---|---|---|
| S1_base | 75 | 5.3% | 5.2% | 10.7% | 0.0% | 100.0% | 1.0 | 8.96 |
| S1_enriched | 75 | 10.7% | 14.1% | 30.7% | 0.0% | 100.0% | 1.0 | 9.33 |
| S2_enriched | 75 | 26.7% | 29.9% | 100.0% | 0.0% | 33.5% | 6.01 | 94.63 |
| S3_base | 75 | 21.3% | 21.9% | 54.7% | 0.0% | 100.0% | 2.0 | 10.46 |
| S3_enriched | 75 | 38.7% | 37.8% | 72.0% | 0.0% | 100.0% | 2.0 | 22.1 |

## Perguntas de template (desenvolvimento)

| Corrida | Perguntas | Hits@1 | F1 | Respondidas | Alucinação | Faithfulness | Chamadas/perg. | s/perg. |
|---|---|---|---|---|---|---|---|---|
| S1_base | 45 | 35.6% | 35.6% | 48.9% | 0.0% | 100.0% | 1.0 | 11.68 |
| S1_enriched | 45 | 33.3% | 33.3% | 51.1% | 0.0% | 100.0% | 1.0 | 10.24 |
| S3_base | 45 | 53.3% | 48.0% | 84.4% | 0.0% | 81.7% | 2.0 | 12.54 |
| S3_enriched | 45 | 53.3% | 55.1% | 88.9% | 0.0% | 82.4% | 2.0 | 16.8 |

## Comparações (F1, bootstrap emparelhado)

| Hipótese | Perguntas | A | B | Δ F1 (B−A) | IC 95% | P(B > A) |
|---|---|---|---|---|---|---|
| H1 | 75 | S1_base | S1_enriched | +0.089 | [+0.012, +0.165] | 0.99 |
| H1 | 75 | S3_base | S3_enriched | +0.159 | [+0.051, +0.267] | 1.00 |
| RQ2 | 75 | S1_enriched | S2_enriched | +0.158 | [+0.062, +0.264] | 1.00 |
| RQ2 | 75 | S1_enriched | S3_enriched | +0.237 | [+0.134, +0.339] | 1.00 |
| RQ2 | 75 | S2_enriched | S3_enriched | +0.079 | [-0.034, +0.189] | 0.91 |
| H1-control | 45 | S1_base | S1_enriched | -0.022 | [-0.111, +0.044] | 0.18 |
| H1-control | 45 | S3_base | S3_enriched | +0.071 | [-0.037, +0.175] | 0.91 |
| RQ2 | 45 | S1_enriched | S3_enriched | +0.218 | [+0.090, +0.352] | 1.00 |

## H3: risco–cobertura (perguntas mistas, grafo enriquecido)

| Corrida | Limiar | Cobertura | Risco (1 − Hits@1 respondidas) | Precisão respondidas | F1 (todas) |
|---|---|---|---|---|---|
| S1_enriched | 0.0 | 30.7% | 65.2% | 41.4% | 14.1% |
| S1_enriched | 0.2 | 30.7% | 65.2% | 41.4% | 14.1% |
| S1_enriched | 0.4 | 29.3% | 63.6% | 43.3% | 14.1% |
| S1_enriched | 0.6 | 28.0% | 61.9% | 46.0% | 14.0% |
| S1_enriched | 0.8 | 25.3% | 57.9% | 53.5% | 14.4% |
| S1_enriched | 1.0 | 22.7% | 64.7% | 48.0% | 11.7% |
| S2_enriched | 0.0 | 100.0% | 73.3% | 25.9% | 29.9% |
| S2_enriched | 0.2 | 100.0% | 73.3% | 25.9% | 29.9% |
| S2_enriched | 0.4 | 97.3% | 72.6% | 26.9% | 30.2% |
| S2_enriched | 0.6 | 94.7% | 71.8% | 27.3% | 29.3% |
| S2_enriched | 0.8 | 92.0% | 71.0% | 28.9% | 29.8% |
| S2_enriched | 1.0 | 84.0% | 76.2% | 24.0% | 23.4% |
| S3_enriched | 0.0 | 72.0% | 46.3% | 51.5% | 37.8% |
| S3_enriched | 0.2 | 72.0% | 46.3% | 51.5% | 37.8% |
| S3_enriched | 0.4 | 65.3% | 42.9% | 55.1% | 36.5% |
| S3_enriched | 0.6 | 65.3% | 42.9% | 55.1% | 36.1% |
| S3_enriched | 0.8 | 62.7% | 44.7% | 54.2% | 33.9% |
| S3_enriched | 1.0 | 46.7% | 42.9% | 60.9% | 27.2% |
