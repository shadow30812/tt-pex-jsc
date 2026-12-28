"""Compare archived synthesis and route logic at named FF and SRAM boundaries."""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

TOP = 'tt_um_shadow30812_pex'
FF = 'sg13cmos5l_dfrbpq_1'
RAM = 'RM_IHPSG13_1P_64x16_c2'


def yosys(folder, script):
    subprocess.run(['yosys', '-p', script], cwd=folder, check=True)


def cut(folder, name, source, corrupt=False):
    shutil.copyfile(source, folder/'input.v')
    yosys(folder, 'read_verilog input.v; write_json raw.json')
    mod = json.loads((folder/'raw.json').read_text())['modules'][TOP]
    sync = {}
    state = {}
    for instance, cell in list(mod['cells'].items()):
        kind = cell['type']
        if kind.startswith(('sg13cmos5l_fill_', 'sg13cmos5l_decap_', 'sg13cmos5l_antennanp')):
            assert set(cell['connections']) <= {'A'}
        elif kind in (FF, RAM):
            sync[instance] = kind
            state[instance] = cell["connections"]
        else:
            continue
        del mod['cells'][instance]
    print(name, Counter(sync.values()), flush=True)
    assert Counter(sync.values()) == {FF: 1800, RAM: 2}
    # Allocate stable port names by instance and pin, independent of net names.
    if corrupt:
        # Negative control on a temporary copy. Invert a flip-flop data input.
        pins = state['_46179_']
        bit = max(v for cell in state.values() for bus in cell.values() for v in bus if isinstance(v,int))
        bit = max(bit, max(v for net in mod['netnames'].values() for v in net['bits'] if isinstance(v,int))) + 1
        mod['cells']['test_invert'] = dict(type='$not', hide_name=0, attributes={},
            parameters=dict(A_SIGNED=0, A_WIDTH=1, Y_WIDTH=1),
            port_directions=dict(A='input',Y='output'), connections=dict(A=pins['D'], Y=[bit]))
        pins['D'] = [bit]
    for i, instance in enumerate(sorted(sync)):
        pins = state[instance]
        q = 'Q' if sync[instance] == FF else 'A_DOUT'
        assert q in pins
        for pin, bits in pins.items():
            key = f'cut_{i}_{pin}'
            assert key not in mod['ports']
            mod['ports'][key] = dict(direction='input' if pin == q else 'output', bits=bits)
    mod['attributes'] = {}
    mod['netnames'] = {k:dict(bits=p['bits'],hide_name=0,attributes={}) for k,p in mod['ports'].items()}
    (folder/f'{name}.json').write_text(json.dumps({'modules':{name:mod}}))
    return sync, {k:(v['direction'],len(v['bits'])) for k,v in mod['ports'].items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path, help='GDS_logs/runs/wokwi')
    parser.add_argument('liberty', type=Path, help='IHP standard-cell Liberty from the pinned PDK')
    parser.add_argument('--negative-control', action='store_true', help='require detection of a flipped D input')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        shutil.copyfile(args.liberty, folder/'cells.lib')
        gold = cut(folder, 'gold', args.run/'06-yosys-synthesis'/f'{TOP}.nl.v')
        gate = cut(folder, 'gate', args.run/'final/nl'/f'{TOP}.nl.v', args.negative_control)
        assert gold == gate, "State cells or interface differ"
        print('Compared output bits:', sum(n for dr,n in gold[1].values() if dr == 'output'), flush=True)
        option = "-falsify" if args.negative_control else "-verify"
        yosys(folder, f"""read_liberty -ignore_miss_func -ignore_miss_dir cells.lib
read_json gold.json
read_json gate.json
miter -equiv -flatten gold gate compare
hierarchy -check -top compare
opt -full
check -assert
sat {option} -prove trigger 0 compare
""")


if __name__ == '__main__':
    main()
