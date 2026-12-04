# SPARQL university

The pinned Terminal-Bench 2.1 task asks for a query over a university knowledge graph, with 2025-08-16 as the reference date. Each selected professor must work at an EU university and at a department with more than ten current students. The two conditions can be met at different departments. The query must report all countries where the professor works.

From the configured Lab environment, prepare the original package and run the three CPU Harbor controls.

```sh
poe harbor-setup "$HARBOR_SMOKE_ROOT" sparql-university
```

The agent image includes the public Turtle graph and the same RDFLib 7.1.4 query engine for each harness. Its query libraries come from hash-pinned wheels. The separate verifier runs Python 3.13 with the complete eight-wheel lock. Harbor transfers `/app/solution.sparql` and excludes all contents of its convention publish directory. The original instructions, oracle, verifier assertions and 900-second limits are preserved. [Dependency lock](sparql-verifier-linux-amd64.txt) · [Overlay declaration](overlays.toml)

Audit a completed trial with the pinned agent image used as a fresh query execution environment. The controller evaluates the returned rows. Each read-only, network-isolated invocation receives the query and one graph and has a 30-second deadline and 384 MiB memory limit.

```sh
python examples/harbor-terminus/audit_sparql.py \
  "$HARBOR_SMOKE_ROOT/trials/$TRIAL_NAME" \
  "$HARBOR_SMOKE_ROOT/prepared/sparql-university/environment/university_graph.ttl"
```

A direct traversal of the public graph produced three eligible professors. The supplemental graph checks the per-department threshold, duplicate students across courses, enrollment dates, full-professor status and country aggregation. A qualifying professor in that graph works in a small Maltese department and a sufficiently large Canadian department. A second professor works in two departments with seven and six distinct students respectively and must be excluded.

The upstream oracle earned reward 1 and returned the three expected public-graph rows. It also returned the professor from the two smaller departments on the supplemental graph. An independently written query grouped student counts by department and passed both graphs. The empty and scripted marker submissions earned reward 0 and failed the audit. [Admission receipt](../../results/harbor-sparql-admission.json) · [Public graph traversal](sparql_public_reference.py) · [Supplemental graph](sparql_audit_graph.py) · [Positive control](../../tests/fixtures/harbor_university_positive.sparql)
