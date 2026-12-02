"""Official GAMA backend: orchestration and analysis, no Python simulation."""
import csv
import sys

# Native robot-state snapshots are valid quoted CSV fields larger than the
# stdlib's 128 KiB default. Use the parser's platform integer limit; keep every
# byte and timestamp, and let workload resource admission govern memory.
_csv_limit = sys.maxsize
while True:
    try:
        csv.field_size_limit(_csv_limit)
        break
    except OverflowError:
        _csv_limit //= 10
