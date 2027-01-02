"""Enter the installed CLI once under an explicitly selected Hermes Python."""

import os
import sys
from pathlib import Path

if __name__ == "__main__":
    # -I ignores PYTHONPATH and the working directory. Keep Hermes dependencies first.
    package = Path(__file__).resolve().parent
    sys.path.append(str(package.parent))
    import epimelios

    if Path(epimelios.__file__).resolve().parent != package:
        sys.exit("Conflicting epimelios installation in Hermes Python")
    from epimelios.cli import main

    os.environ.pop("EPIMELIOS_HERMES_PYTHON", None)
    main(in_hermes=True)
