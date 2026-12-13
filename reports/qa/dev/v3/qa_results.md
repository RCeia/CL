# Resultados de perguntas e respostas

## Perguntas mistas (desenvolvimento)

| Corrida | Perguntas | Hits@1 | F1 | Respondidas | Alucinação | Faithfulness | Chamadas/perg. | s/perg. |
|---|---|---|---|---|---|---|---|---|
| S3_base | 75 | 25.3% | 31.0% | 100.0% | 0.0% | 92.9% | 1.0 | 4.23 |
| S3_enriched | 75 | 68.0% | 66.9% | 100.0% | 0.0% | 100.0% | 1.0 | 7.34 |

## Perguntas de template (desenvolvimento)

| Corrida | Perguntas | Hits@1 | F1 | Respondidas | Alucinação | Faithfulness | Chamadas/perg. | s/perg. |
|---|---|---|---|---|---|---|---|---|
| S3_base | 45 | 91.1% | 92.8% | 100.0% | 0.0% | 96.3% | 1.0 | 3.5 |
| S3_enriched | 45 | 91.1% | 92.9% | 100.0% | 0.0% | 96.8% | 1.0 | 4.69 |

## Comparações (F1, bootstrap emparelhado)

| Hipótese | Perguntas | A | B | Δ F1 (B−A) | IC 95% | P(B > A) |
|---|---|---|---|---|---|---|
| H1 | 75 | S3_base | S3_enriched | +0.360 | [+0.248, +0.464] | 1.00 |
| H1-control | 45 | S3_base | S3_enriched | +0.001 | [+0.000, +0.004] | 0.65 |

## H3: risco–cobertura (perguntas mistas, grafo enriquecido)

| Corrida | Limiar | Cobertura | Risco (1 − Hits@1 respondidas) | Precisão respondidas | F1 (todas) |
|---|---|---|---|---|---|
| S3_enriched | 0.0 | 100.0% | 32.0% | 62.9% | 66.9% |
| S3_enriched | 0.2 | 100.0% | 32.0% | 62.9% | 66.9% |
| S3_enriched | 0.4 | 88.0% | 33.3% | 64.6% | 60.5% |
| S3_enriched | 0.6 | 82.7% | 32.3% | 66.8% | 58.2% |
| S3_enriched | 0.8 | 78.7% | 30.5% | 68.5% | 56.5% |
| S3_enriched | 1.0 | 72.0% | 33.3% | 68.5% | 51.2% |
