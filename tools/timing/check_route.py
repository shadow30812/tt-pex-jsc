"""Check a PEX 50 MHz GDS_logs.zip before considering a layout for promotion."""
import json
import math
import re
import sys
from zipfile import ZipFile


def check(archive):
    with ZipFile(archive) as z:
        paths = [p for p in z.namelist() if p.endswith('/final/metrics.json')]
        if len(paths) != 1:
            raise ValueError('Expected exactly one final metrics report')
        root = paths[0].removesuffix('final/metrics.json')
        metrics = json.loads(z.read(paths[0]))
        if json.loads(z.read(root+'resolved.json'))['CLOCK_PERIOD'] != 20:
            raise ValueError('Expected the 20 ns constraint')
        # Earlier antenna repair reports can be clean before detailed routing.
        final = [name for name in z.namelist() if name.startswith(root) and
                 re.fullmatch(r'\d+-openroad-checkantennas-1/reports/antenna.rpt', name[len(root):])]
        if len(final) != 1:
            raise ValueError('Expected one final detailed antenna report')
        detail = z.read(final[0]).decode()

    def number(key):
        value = metrics[key]
        if type(value) not in (float, int) or not math.isfinite(value):
            raise ValueError(f'Bad measurement {key}')
        return value

    failures = []
    for key in ('route__drc_errors', 'design__lvs_error__count',
                'design__critical_disconnected_pin__count', 'route__antenna_violation__count',
                'antenna__violating__nets', 'antenna__violating__pins'):
        if number(key) != 0:
            failures.append(f'{key}={metrics[key]}')
    for kind in ('net', 'pin'):
        counts = re.findall(r'Found (\d+) '+kind+r' violations\.', detail)
        if counts != ['0']:
            failures.append(f'final antenna check {kind} counts {counts}')
    if '(VIOLATED)' in detail:
        failures.append('final antenna check reports a violated ratio')
    for corner in ('nom_slow_1p08V_125C', 'nom_typ_1p20V_25C', 'nom_fast_1p32V_m40C'):
        suffix = '__corner:'+corner
        slack = {}
        for mode, floor in [('setup', 1.0), ('hold', .1)]:
            slack[mode] = number(f'timing__{mode}__ws'+suffix)
            if slack[mode] < floor or number(f'timing__{mode}__tns'+suffix) != 0:
                failures.append(f'{corner} {mode} misses project margin or has TNS')
        counts = [number(f'design__max_{rule}_violation__count'+suffix)
                  for rule in ('fanout','slew','cap')]
        print(corner, 'setup %.6f hold %.6f ns' % (slack['setup'], slack['hold']),
              'fanout/slew/cap', *counts, 'total', sum(counts))
    if failures:
        raise ValueError(', '.join(failures))
    print('Route and timing checks passed. Review electrical warnings, gate tests and repeat separately.')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('Usage: python3 tools/timing/check_route.py GDS_logs.zip')
    try:
        check(sys.argv[1])
    except (ValueError, KeyError) as exc:
        sys.exit(str(exc))
