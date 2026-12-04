"""Derive public reference rows by walking input triples, without issuing a SPARQL query."""

import json
from collections import defaultdict
from datetime import date

from rdflib import Graph, Namespace

U = Namespace("http://university.org/ontology/")
graph = Graph().parse("/app/university_graph.ttl", format="turtle")
eu = set(
    "AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE".split()
)
today = date(2025, 8, 16)
students = defaultdict(set)
for student, course in graph.subject_objects(U.isEnrolledIn):
    start = graph.value(student, U.hasEnrollmentDate)
    end = graph.value(student, U.hasGraduationDate)
    if (
        start is not None
        and start.toPython() <= today
        and (end is None or end.toPython() > today)
    ):
        for dep in graph.objects(course, U.isTaughtIn):
            students[dep].add(student)
rows = {}
for person, role in graph.subject_objects(U.role):
    if str(role).startswith("Professor"):
        deps = list(graph.objects(person, U.worksIn))
        countries = {
            str(c)
            for d in deps
            for uni in graph.objects(d, U.belongsTo)
            for c in graph.objects(uni, U.locatedInCountry)
        }
        if eu & countries and any(len(students[d]) > 10 for d in deps):
            rows[str(graph.value(person, U.hasName))] = sorted(countries)
print(
    json.dumps(
        {
            "rows": rows,
            "current_distinct": {
                str(d).split("/")[-1]: len(v) for d, v in students.items()
            },
        },
        sort_keys=True,
    )
)
