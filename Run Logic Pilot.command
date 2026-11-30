#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"
PYTHON="${EVALUATOR_PYTHON:-python3}"
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"
if ! "$PYTHON" -B -c "import sys; assert sys.version_info >= (3,12); import evaluator, openpyxl, sqlite3"; then
    printf '%s\n' 'This pilot needs Python 3.12 or newer and the existing Evaluator dependencies. See LOGIC-PILOT.md. No install was attempted.'
    exit 1
fi
exec "$PYTHON" -B -m evaluator --project "${UT_EVALUATOR_PILOT_PROJECT:-$HOME/UT Evaluator Logic Pilot}" "$@"
