"""Mechanical six-column current ledger envelope, preserving archived content."""


def adapt(text):
    output = []
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if stripped.startswith("| EXTERNAL |"):
            cells = [cell.strip() for cell in stripped.strip("|").split("|")]
            if len(cells) == 7:
                cells[5] += "；原归档边界：" + cells.pop()
            if len(cells) == 6 and cells[1] in {"body_malloc", "body_free"}:
                if cells[3] != "框架标准合同（手册）":
                    cells[4] += "；归档依据：" + cells[3]
                    cells[3] = "框架标准合同（手册）"
            line = "| " + " | ".join(cells) + " |" + ("\n" if line.endswith("\n") else "")
        output.append(line)
    return "".join(output)
