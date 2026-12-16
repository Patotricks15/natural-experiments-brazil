"""Converte nb_src.py (células delimitadas por '# %%' / '# %% [markdown]') em notebook.ipynb."""
import re
from pathlib import Path

import nbformat as nbf

here = Path(__file__).parent
src = (here / "nb_src.py").read_text()
parts = re.split(r"^# %%(.*)$", src, flags=re.M)
cells = []
for tag, body in zip(parts[1::2], parts[2::2]):
    body = body.strip("\n")
    if "[markdown]" in tag:
        text = "\n".join(l[2:] if l.startswith("# ") else l.lstrip("#") for l in body.splitlines())
        cells.append(nbf.v4.new_markdown_cell(text))
    else:
        cells.append(nbf.v4.new_code_cell(body))
nb = nbf.v4.new_notebook()
nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
nbf.write(nb, here / "notebook.ipynb")
print(len(cells), "células")
