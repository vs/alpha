def row(*cells: str) -> str:
    """A table row. A | or line break in an answer would end the cell or the
    table, so pipes are escaped and line breaks, any `splitlines` knows, become
    spaces."""
    lines = ([line.strip() for line in cell.splitlines()] for cell in cells)
    texts = (" ".join(filter(None, parts)).replace("|", "\\|") for parts in lines)
    return f"| {' | '.join(texts)} |"
