"""Entry point for `python src/main.py`; the same as the installed `fin-assist` command.

Running this file puts `src/` on the import path, so it works from a clone without installing
the package (`pip install -r requirements.txt` is enough).
"""

import sys

from fin_assist.cli import main

if __name__ == "__main__":
    sys.exit(main())
