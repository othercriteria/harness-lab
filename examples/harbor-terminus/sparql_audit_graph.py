"""A controlled Turtle graph for the public university-query criteria."""

PREFIX = "@prefix uni: <http://university.org/ontology/> .\n@prefix xsd: <http://www.w3.org/2001/XMLSchema#> ."


def graph():
    lines = [PREFIX]
    # Countries and departments vary independently. Multiple affiliations in MT
    # and students in two courses exercise both DISTINCT requirements.
    departments = {
        "mt_small": "MT",
        "mt_quiet": "MT",
        "ca_big": "CA",
        "gr_big": "GR",
        "gr_seven": "GR",
        "ch_six": "CH",
        "gr_ten": "GR",
    }
    for country in sorted(set(departments.values())):
        lines.append(
            f'uni:u_{country} a uni:University; uni:locatedInCountry "{country}".'
        )
    for name, country in departments.items():
        lines.append(f"uni:{name} a uni:Department; uni:belongsTo uni:u_{country}.")
        for course in ("a", "b"):
            lines.append(
                f"uni:{name}_{course} a uni:Course; uni:isTaughtIn uni:{name}."
            )
    people = [
        ("Across", "Professor", ["mt_small", "mt_quiet", "ca_big"]),
        ("Here", "Professor", ["gr_big"]),
        ("Pooled", "Professor", ["gr_seven", "ch_six"]),
        ("Ten", "Professor", ["gr_ten"]),
        ("Outside", "Professor", ["ca_big"]),
        ("Assistant", "Assistant Professor", ["gr_big"]),
        ("Associate", "Associate Professor", ["gr_big"]),
    ]
    for name, role, deps in people:
        affiliations = ", ".join("uni:" + d for d in deps)
        lines.append(
            f'uni:p_{name} a uni:Person; uni:role "{role} of Mathematics"; uni:hasName "{name}"; uni:worksIn {affiliations}.'
        )
    for dep, count in [
        ("ca_big", 11),
        ("gr_big", 11),
        ("gr_seven", 7),
        ("ch_six", 6),
        ("gr_ten", 10),
    ]:
        for i in range(count + 2):
            start = (
                "2025-08-17"
                if i == count
                else ("2025-08-16" if i == 0 else "2025-01-01")
            )
            end = (
                '; uni:hasGraduationDate "2025-08-15"^^xsd:date'
                if i == count + 1
                else (
                    '; uni:hasGraduationDate "2025-09-01"^^xsd:date' if i == 1 else ""
                )
            )
            lines.append(
                f'uni:s_{dep}_{i} a uni:Person; uni:role "Student"; uni:hasName "Student {dep} {i}"; uni:isEnrolledIn uni:{dep}_a, uni:{dep}_b; uni:hasEnrollmentDate "{start}"^^xsd:date{end}.'
            )
    return "\n".join(lines) + "\n"
