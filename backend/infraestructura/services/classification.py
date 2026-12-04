from collections import defaultdict


def category_branch(code, relationships):
    """Incluye la categoría y sus descendientes, sin recorrer un ciclo dos veces."""
    children = defaultdict(list)
    for child, parent in relationships:
        children[parent].append(child)
    pending, visited = [code], set()
    while pending:
        current = pending.pop()
        if current not in visited:
            visited.add(current)
            pending.extend(children[current])
    return visited
