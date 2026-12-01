#!/bin/sh
# Run every formal check (docs/formal.md). Exit status is non-zero if any proof fails.
set -e
cd "$(dirname "$0")"
for f in fifo pins clkdiv rst spi iss; do
  sby -f "$f.sby" > /dev/null 2>&1 && echo "$f: PASS" || { echo "$f: FAIL (see formal/${f}*/logfile.txt)"; exit 1; }
done
