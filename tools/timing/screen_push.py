"""Compare generic ABC gate depth to local FIFO write enables across git commits.

Run from the repository root with the reference and candidate commits as arguments.
This measures combinational logic only, without a PDK, placement or wire delays.
"""
import functools
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def screen(commit, engine, work):
    rtl = subprocess.check_output(["git", "show", f"{commit}:src/pex_engine.v"])
    (work / "engine.v").write_bytes(rtl)
    script = (f"read_verilog -sv engine.v; chparam -set ENG {engine} "
              f"-set HAS_CRC {1-engine} -set HAS_CODEC {engine} pex_engine; "
              "proc; opt; techmap; opt; abc -g simple; clean; write_json mapped.json")
    subprocess.run(["yosys", "-q", "-p", script], cwd=work, check=True)
    module = json.loads((work / "mapped.json").read_text())["modules"]["pex_engine"]
    nets = module["netnames"]
    drivers = {}
    for cell in module["cells"].values():
        ports = cell["connections"]
        if cell["type"].startswith("$_") and "Y" in ports:
            drivers[ports["Y"][0]] = [b for k, bits in ports.items() if k != "Y" for b in bits]

    @functools.cache
    def cone(bit):
        if bit not in drivers:
            return 0, {bit}
        children = [cone(i) for i in drivers[bit]]
        return 1 + max(d for d, _ in children), {bit}.union(*(c for _, c in children))

    rx, chain = [cone(nets[key]["bits"][0]) for key in ("rx_push", "chain_push")]
    irq = set(nets["irq_flags"]["bits"])
    print(commit, engine, len(drivers), rx[0], chain[0], len(rx[1] & irq),
          len(chain[1] & irq), sep="\t")


if __name__ == "__main__":
    print("commit\tengine\tgeneric_cells\trx_push_depth\tchain_push_depth\trx_irq_inputs\tchain_irq_inputs")
    with tempfile.TemporaryDirectory() as tmp:
        for revision in sys.argv[1:]:
            for index in (0, 1):
                screen(revision, index, Path(tmp))
