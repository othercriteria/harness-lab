_ROUTES = {
    "r": {"A": "E", "B": "A", "C": "B", "D": "A", "E": "F", "F": "B"},
    "b": {"A": "D", "B": "D", "C": "F", "D": "E", "E": "C", "F": "E"},
}


def walk(start, commands):
    """Return the complete switchyard trace."""
    current = start
    trace = [current]
    history = []
    for command in commands:
        if command == "u":
            if history:
                current = history.pop()
        elif command == "|":
            history.clear()
        else:
            history.append(current)
            current = _ROUTES[command][current]
        trace.append(current)
    return "".join(trace)
