"""Prove one-step correspondence between the SRAM RTL and pinned synthesis."""
from collections import defaultdict
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from route_equiv import TOP, FF, RAM, yosys


def read(folder, tag):
    m = json.loads((folder/f'{tag}.json').read_text())['modules'][TOP]
    names = defaultdict(set)
    for name, net in m['netnames'].items():
        if net['hide_name']:
            continue
        for i, bit in enumerate(net['bits']):
            suffix = f"[{i+net.get('offset',0)}]" if len(net['bits']) > 1 else ''
            names[bit].add(name + suffix)
    return m, names


def cut(m, rtl):
    state = {}
    macros = {}
    for key, cell in list(m['cells'].items()):
        t, pins = cell['type'], cell['connections']
        if t == RAM:
            macros[key] = pins
        elif t == FF or 'DFF' in t:
            if rtl:
                assert t in ('$_DFF_P_', '$_DFF_PN0_')
                pins = dict(Q=pins['Q'], D=pins['D'], CLK=pins['C'], RESET_B=pins.get('R',['1']))
            else:
                assert t == FF
            q, = pins['Q']
            assert q not in state and isinstance(q, int)
            state[q] = pins
        else:
            continue
        del m['cells'][key]
    assert len(state) == 1800 and len(macros) == 2
    return state, macros


def match(folder, negative, abc=None):
    rtl, rn = read(folder, 'rtl')
    syn, sn = read(folder, 'synth')
    ff, ram = cut(rtl, True)
    cells, mem = cut(syn, False)
    assert ram.keys() == mem.keys()
    by_name = {k:q for q in ff for k in rn[q]}
    # Flattening anonymized the two read-address bits in each FIFO.
    # The read-pointer cones identify the order. Prove their D inputs too.
    for i in range(8):
        key = f"$\\g_eng[{i//4}].u_eng.u_{'tx' if i&2 else 'rx'}.mem$rdreg[0]$q"
        by_name[f'_{i:05d}_'] = rtl['netnames'][key]['bits'][i%2]
    pairs = []
    for q, pins in sorted(cells.items()):
        r, = {by_name[n] for n in sn[q] if n in by_name}
        pairs.append((ff.pop(r), pins))
    assert not ff
    if negative:
        pairs[0][0]['D'] = pairs[0][0]['Q']
    pairs.extend((ram[k], mem[k]) for k in sorted(ram))
    # Treat every internal RTL don't-care as a separate free Boolean.
    # If one reaches an observable bit, the miter must fail.
    free = []
    nxt = 1 + max(b for net in rtl['netnames'].values() for b in net['bits'] if isinstance(b,int))
    for cell in rtl['cells'].values():
        for pin, bits in cell['connections'].items():
            for j,b in enumerate(bits):
                if b == 'x':
                    assert cell['port_directions'][pin] == 'input'
                    bits[j] = nxt + len(free)
                    free.append(bits[j])
    print('Independent unknown bits',len(free),flush=True)
    if free:
        rtl['ports']['free_x'] = dict(direction='input',bits=free)
        base = 1 + max(b for net in syn['netnames'].values() for b in net['bits'] if isinstance(b,int))
        syn['ports']['free_x'] = dict(direction='input',bits=list(range(base,base+len(free))))
    interfaces = []
    for side, m, name in ((0, rtl, 'gold'), (1, syn, 'gate')):
        for i, pair in enumerate(pairs):
            assert pair[0].keys() == pair[1].keys()
            for pin, bits in pair[side].items():
                direction = 'input' if pin in ('Q','A_DOUT') else 'output'
                m['ports'][f'cut_{i}_{pin}'] = dict(direction=direction,bits=bits)
        interfaces.append({k:(v['direction'],len(v['bits'])) for k,v in m['ports'].items()})
        m['attributes'] = {}
        m['netnames'] = {k:dict(bits=p['bits'],hide_name=0,attributes={}) for k,p in m['ports'].items()}
        (folder/f'{name}.json').write_text(json.dumps({'modules':{name:m}}))
    assert interfaces[0] == interfaces[1]
    print('Compared bits',sum(n for dr,n in interfaces[0].values() if dr=='output'),flush=True)
    if abc:
        for name in ('gold', 'gate'):
            yosys(folder, f"""read_liberty -ignore_miss_func -ignore_miss_dir cells.lib
read_json {name}.json
hierarchy -check -top {name}
flatten
check -assert
techmap
opt_clean
write_blif {name}.blif
""")
        result = subprocess.run([abc, '-c', 'cec -T 300 gold.blif gate.blif'],
                                cwd=folder, capture_output=True, text=True, check=True)
        print(result.stdout, result.stderr, flush=True)
        expected = 'Networks are NOT EQUIVALENT' if negative else 'Networks are equivalent'
        if expected not in result.stdout:
            raise RuntimeError('Unexpected ABC verdict')
        return
    option = '-falsify' if negative else '-verify'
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
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('run', type=Path)
    p.add_argument('liberty', type=Path)
    p.add_argument('--abc', type=Path, help='use ABC CEC instead of monolithic SAT')
    p.add_argument('--negative-control',action='store_true')
    args = p.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        syn = args.run/'06-yosys-synthesis'/f'{TOP}.nl.v'
        assert hashlib.sha256(syn.read_bytes()).hexdigest() == '0c39e9d74e1606ec13f54fa9b94db8014846e660cadc9f18a8ae07c4b99fe64e'
        assert hashlib.sha256(args.liberty.read_bytes()).hexdigest() == '3ee222c580ba33acb2131ac2bf224ff8ee9700751835b73aaec72b670bb31d3c'
        shutil.copyfile(args.liberty, folder/'cells.lib')
        shutil.copyfile(syn, folder/'synth.v')
        shutil.copytree(Path(__file__).resolve().parents[2]/'src',folder/'src')
        yosys(folder, f'read_verilog -sv -DPEX_SRAM -DPEX_CODEC1 src/*.v; synth -top {TOP} -flatten -noabc; dffunmap; opt_clean; write_json rtl.json')
        yosys(folder, 'read_verilog synth.v; write_json synth.json')
        match(folder, args.negative_control, args.abc.resolve() if args.abc else None)
