#!/usr/bin/env python3
"""Compare Tiny Tapeout PEX runs using the Python standard library.

    python3 pex_timing.py GDS_logs.zip
    python3 pex_timing.py baseline.zip new_logs_dir --mhz 40 42 45 48 50

Accepts GitHub GDS_logs artifacts or extracted directories with the same
LibreLane layout. Read-only. Counts cover reported full-cycle internal paths
in the selected slow corner. They are projections from the reported slacks,
not a replacement for a new extracted STA run. For this single-clock PEX,
uncertainty, skew, cell and interconnect delays are held fixed. Input/output,
asynchronous, and non-full-cycle checks are excluded from projections.
"""
import argparse
import collections
import json
import math
from pathlib import Path
import re
import zipfile


def load_run(path, corner):
    archive = None
    if path.is_dir():
        names = [p.relative_to(path).as_posix() for p in path.rglob('*') if p.is_file()]
        def read(name):
            return (path / name).read_text(encoding='utf-8')
    else:
        archive = zipfile.ZipFile(path)
        names = archive.namelist()
        def read(name):
            return archive.read(name).decode('utf-8')

    def unique(matches, what):
        if len(matches) != 1:
            raise ValueError(f'Expected one {what}, found {len(matches)}. Use one run per input.')
        return matches[0]

    try:
        report = unique([n for n in names if 'stapostpnr/' in n and
                         n.endswith('/max.rpt') and corner in n.split('/')[-2]], 'post-route max.rpt')
        base = report.rsplit('/', 3)[0] + '/' if report.count('/') >= 3 else ''
        cfg = json.loads(read(base + 'resolved.json'))
        metrics = json.loads(read(base + ('final/metrics.json' if base + 'final/metrics.json' in names else 'sta-metrics.json')))
        return cfg, metrics, report.split('/')[-2], read(report)
    finally:
        if archive:
            archive.close()


def internal_paths(rpt, period):
    for block in rpt.split('Startpoint: ')[1:]:
        if 'Path Group: clk\n' not in block or 'Path Type: max' not in block:
            continue
        if 'input external delay' in block or 'output external delay' in block:
            continue
        edges = re.findall(r'([0-9.]+)\s+clock clk \(rise edge\)', block)
        if len(edges) < 2 or abs(float(edges[1])-float(edges[0])-period) > 1e-4:
            continue
        slack = re.search(r'([-+0-9.eE]+)\s+slack \((?:MET|VIOLATED)\)', block)
        if not slack:
            raise ValueError('Could not parse slack for ' + block.splitlines()[0])
        data = block.split('data arrival time')[0]
        pin = re.findall(r'[\^v]\s+(\S+)\s+\(\S+\)', data)
        if not pin:
            raise ValueError('Could not parse endpoint')
        launch = re.search(r'g_eng\[(\d+)\].*?/A_DOUT\[(\d+)\]', data)
        source = ('E' + launch[1] + '.IR[' + launch[2] + ']') if launch else block.split()[0]
        data = data.rsplit('/A_CLK (', 1)[-1].rsplit('/CLK (', 1)[-1]
        cells = set(re.findall(r'\s(\S+)/[XY]\s+\(sg13cmos5l_\S+\)', data))
        yield float(slack[1]), source, pin[-1], cells


def summarize(path, args):
    cfg, metrics, corner, rpt = load_run(path, args.corner)
    period = float(cfg['CLOCK_PERIOD'])
    rows = sorted(internal_paths(rpt, period), key=lambda row: row[0])
    if not rows:
        raise ValueError('No internal full-cycle PEX paths found')
    print(f'\n{path}  |  {period:g} ns  |  {corner}  |  {len(rows)} reported internal paths')
    for key in ('SYNTH_STRATEGY', 'MAX_FANOUT_CONSTRAINT', 'PL_TARGET_DENSITY_PCT',
                'PL_TIMING_DRIVEN', 'DESIGN_REPAIR_REMOVE_BUFFERS',
                'RUN_POST_GRT_RESIZER_TIMING', 'RUN_POST_GRT_DESIGN_REPAIR'):
        print(f'  {key} = {cfg.get(key, "unknown")}')
    print('Reported worst slacks over all corners, ns')
    for name in ('setup', 'hold'):
        print(f'  {name} {float(metrics["timing__" + name + "__ws"]):+.4f}')
    print('Electrical rule violations in selected corner')
    for name in ('slew', 'cap', 'fanout'):
        key = 'design__max_' + name + '_violation__count__corner:' + corner
        print(f'  max {name} {metrics.get(key, "unknown")}')
    for key in ('route__drc_errors', 'design__lvs_error__count', 'route__antenna_violation__count'):
        print(f'  {key} = {metrics.get(key, "unknown")}')
    print('Fixed-layout projection for reported internal paths only')
    print('  MHz   period/ns   worst/ns   misses   distinct pins   leading sources (count)')
    for mhz in args.mhz:
        target = 1000 / mhz
        delta = target - period
        misses = [row for row in rows if row[0] + delta < -1e-7]
        sources = collections.Counter(row[1] for row in misses)
        pins = {row[2] for row in misses}
        top = '  '.join(f'{name} ({n})' for name, n in sources.most_common(5))
        print(f'{mhz:6g} {target:11.4f} {rows[0][0]+delta:+10.4f} {len(misses):8d} {len(pins):15d}   {top}')
        if misses:
            counts = collections.Counter(cell for row in misses for cell in row[3])
            common = sorted(counts, key=lambda x: (-counts[x], not x.startswith('fanout'), x))[:12]
            print('       Frequent cells (paths)  ' + '  '.join(f'{c} ({counts[c]})' for c in common))
    print('Worst internal paths at the original period, ns')
    for slack, src, dst, _ in rows[:args.top]:
        print(f'  {slack:+9.5f}  {src} -> {dst}')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('runs', nargs='+', type=Path)
    parser.add_argument('--corner', default='nom_slow', help='unique corner name or substring')
    parser.add_argument('--mhz', nargs='+', type=float, default=[39, 40, 42, 45, 48, 50])
    parser.add_argument('--top', type=int, default=12)
    args = parser.parse_args()
    if args.top < 0 or any(not math.isfinite(x) or x <= 0 for x in args.mhz):
        parser.error('Use positive finite frequencies and a nonnegative --top')
    for path in args.runs:
        try:
            summarize(path, args)
        except (OSError, KeyError, ValueError, zipfile.BadZipFile) as exc:
            parser.error(f'{path}  {exc}')


if __name__ == '__main__':
    main()
