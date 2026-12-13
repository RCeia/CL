# S1: o plano corrido em SPARQL

Cada plano que o S1 executou foi compilado numa consulta SPARQL e corrido no mesmo grafo (rdflib).

| Corrida | Planos | Mesmas respostas | Diferentes | Vazios nos dois | s por consulta |
|---|---|---|---|---|---|
| S1_base_mixed | 150 | 150 | 0 | 118 | 0.352 |
| S1_base_template | 300 | 300 | 0 | 97 | 0.008 |
| S1_enriched_mixed | 150 | 150 | 0 | 62 | 1.249 |
| S1_enriched_template | 300 | 300 | 0 | 64 | 0.008 |

Exemplo (S1_base_mixed, M008): Which films directed by David Fincher whose plot involves a murder?

```sparql
PREFIX schema: <http://schema.org/>
PREFIX kl: <http://example.org/kl/ontology#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
SELECT DISTINCT ?n1 WHERE {
  ?n1 schema:director <http://example.org/kl/resource/person/7467> .
  FILTER EXISTS { { ?n1 a kl:Film . ?n1 schema:keywords ?k5 . ?k5 schema:name ?kn5 . FILTER(CONTAINS(LCASE(STR(?kn5)), "murder")) } UNION { ?n1 a ?kind4 . FILTER(?kind4 IN (kl:Person, kl:Genre)) { ?f2 schema:actor ?n1 . } UNION { ?f2 schema:director ?n1 . } ?f2 schema:keywords ?k6 . ?k6 schema:name ?kn6 . FILTER(CONTAINS(LCASE(STR(?kn6)), "murder")) } }
  FILTER(?n1 != <http://example.org/kl/resource/person/7467>)
}
```
