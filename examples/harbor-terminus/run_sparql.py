"""Evaluate a submitted local SELECT query in the bounded audit container."""

import json
import sys

from pyparsing import ParseResults
from rdflib import Graph
from rdflib.plugins import sparql
from rdflib.plugins.sparql.parser import parseQuery
from rdflib.plugins.sparql.parserutils import CompValue


def local_query(node):
    if isinstance(node, CompValue):
        if node.name in {"ServiceGraphPattern", "DatasetClause"}:
            return False
        return all(local_query(child) for child in node.values())
    if isinstance(node, (tuple, list, ParseResults)):
        return all(local_query(child) for child in node)
    return True


def evaluate(query, graph):
    try:
        syntax = parseQuery(query)
        if syntax[1].name != "SelectQuery" or not local_query(syntax):
            return {"error": "expected_local_select"}
        store = Graph()
        store.parse(data=graph, format="turtle")
        result = store.query(query)
        variables = [str(v) for v in result.vars]
        if variables != ["professorName", "countries"]:
            return {"error": "unexpected_projection"}
        rows = []
        for row in result:
            if len(rows) >= 128 or any(
                value is None or len(str(value)) > 512 for value in row
            ):
                return {"error": "invalid_or_oversize_row"}
            rows.append([str(v) for v in row])
        return {"rows": rows}
    except Exception as exc:
        return {"error": type(exc).__name__}


if __name__ == "__main__":
    sparql.SPARQL_LOAD_GRAPHS = False
    data = json.load(sys.stdin)
    print(json.dumps(evaluate(data["query"], data["graph"])))
