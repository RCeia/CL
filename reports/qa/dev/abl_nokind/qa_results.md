# Resultados de perguntas e respostas

## Perguntas mistas (desenvolvimento)

| Corrida | Perguntas | Hits@1 | F1 | Respondidas | Alucinação | Faithfulness | Chamadas/perg. | s/perg. |
|---|---|---|---|---|---|---|---|---|
| S3_enriched | 75 | 52.0% | 48.4% | 100.0% | 0.0% | 100.0% | 1.0 | 29.96 |

## Comparações (F1, bootstrap emparelhado)

| Hipótese | Perguntas | A | B | Δ F1 (B−A) | IC 95% | P(B > A) |
|---|---|---|---|---|---|---|

## H3: risco–cobertura (perguntas mistas, grafo enriquecido)

| Corrida | Limiar | Cobertura | Risco (1 − Hits@1 respondidas) | Precisão respondidas | F1 (todas) |
|---|---|---|---|---|---|
| S3_enriched | 0.0 | 100.0% | 48.0% | 45.5% | 48.4% |
| S3_enriched | 0.2 | 100.0% | 48.0% | 45.5% | 48.4% |
| S3_enriched | 0.4 | 85.3% | 50.0% | 46.2% | 42.0% |
| S3_enriched | 0.6 | 84.0% | 50.8% | 47.0% | 41.5% |
| S3_enriched | 0.8 | 78.7% | 50.8% | 46.1% | 38.1% |
| S3_enriched | 1.0 | 72.0% | 55.6% | 44.7% | 33.1% |
