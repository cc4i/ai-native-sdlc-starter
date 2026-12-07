"""Package entrypoint for ``python3 -m engine`` / ``python3 -m scripts.bootstrap.engine``."""

from __future__ import annotations

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
