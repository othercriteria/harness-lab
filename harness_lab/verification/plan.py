"""Validate declared verifier commands without executing them."""


def validate_plan(plan):
    if (
        not isinstance(plan, dict)
        or set(plan) != {"version", "checks"}
        or type(plan["version"]) is not int
        or plan["version"] != 1
        or not isinstance(plan["checks"], list)
        or len(plan["checks"]) > 16
    ):
        raise ValueError("Invalid delegated verification plan")
    names = set()
    for check in plan["checks"]:
        if not isinstance(check, dict) or set(check) != {"name", "argv", "timeout"}:
            raise ValueError("Invalid delegated check")
        name = check["name"]
        if not isinstance(name, str) or not name or len(name) > 100 or name in names:
            raise ValueError("Invalid or duplicate check name")
        names.add(name)
        argv = check["argv"]
        if (
            not isinstance(argv, list)
            or not 1 <= len(argv) <= 128
            or any(not isinstance(a, str) or "\0" in a for a in argv)
            or sum(len(a.encode()) for a in argv) > 32768
            or argv[0] not in {"/bin/python3", "/bin/bash"}
        ):
            raise ValueError("Invalid isolated check command")
        if type(check["timeout"]) is not int or not 1 <= check["timeout"] <= 120:
            raise ValueError("Invalid delegated check timeout")
    return plan
