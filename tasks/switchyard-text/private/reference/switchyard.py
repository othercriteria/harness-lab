_ROUTES = {
    "A": {"r": "E", "b": "D"},
    "B": {"r": "A", "b": "D"},
    "C": {"r": "B", "b": "F"},
    "D": {"r": "A", "b": "E"},
    "E": {"r": "F", "b": "C"},
    "F": {"r": "B", "b": "E"},
}


def walk(start, commands):
    """Return the complete switchyard trace."""
    state = start
    history = []
    trace = [state]
    for command in commands:
        if command == "|":
            history.clear()
        elif command == "u":
            if history:
                state = history.pop()
        else:
            history.append(state)
            state = _ROUTES[state][command]
        trace.append(state)
    return "".join(trace)
