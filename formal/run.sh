#!/bin/sh
# Run the six block-level formal checks (docs/formal.md).
# Run the ISA retirement and CRC checks separately. Exit nonzero if any block check fails.
set -e
cd "$(dirname "$0")"
for f in fifo pins clkdiv rst spi iss; do
  sby -f "$f.sby" > /dev/null 2>&1 && echo "$f: PASS" || { echo "$f: FAIL (see formal/${f}*/logfile.txt)"; exit 1; }
done
