#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v python3.12 >/dev/null; then
  if ! command -v brew >/dev/null; then echo "Python 3.12 or Homebrew required"; exit 1; fi
  brew install python@3.12
  export PATH="$(brew --prefix python@3.12)/bin:$PATH"
fi
if [[ ! -x .venv312/bin/python ]]; then python3.12 -m venv .venv312; fi
.venv312/bin/python -c 'import sys; assert sys.version_info[:2]==(3,12)'
.venv312/bin/python -m pip install --only-binary=:all: -r requirements-v13.txt
.venv312/bin/python -m unittest discover -s tests -q
.venv312/bin/python -m ipykernel install --user --name z-event-lab-312 --display-name "Z Event Lab Python 3.12"
if [[ "${1:-}" == "--install" ]]; then .venv312/bin/python schedule_v13.py --install; fi
