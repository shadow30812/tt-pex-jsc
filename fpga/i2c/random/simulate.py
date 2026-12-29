"""Replay the seeded cases through the live FPGA adapter and PEX RTL."""
import json
from pathlib import Path
import subprocess
import tempfile

here = Path(__file__).resolve().parent
root = here.parents[2]
plan = json.loads((here/'plan.json').read_text())
# Reuse the tested open-drain bus tasks, with a faster UART for simulation.
tasks = (here.parent/'bench.v').read_text()
tasks = tasks[tasks.index(' integer stretch'):tasks.index(' task exchange')]
tasks = tasks.replace('#1000', '#12000').replace('#200;', '#2000;')
uart = (root/'fpga/live/bench.v').read_text()
uart = uart[uart.index(' task send'):uart.index(' initial begin')]
uart = uart.replace('task send', 'task uart').replace('8681','400').replace('13021','600')
body = ['''`timescale 1ns/1ps
module bench;
reg clk=0, ds=0, dc=0, rx=1;
wire tx;
always #10 clk=~clk;
tri1 sda,scl;
assign sda=ds?1'b0:1'bz;
assign scl=dc?1'b0:1'bz;
bridge #(.BIT(20)) dut(clk,1'b1,rx,tx,sda,scl);
''', tasks, uart, 'initial begin #10000;']


def xfer(bs, want=b''):
    body.append(f"uart({len(bs)},121,1);")
    for i,b in enumerate(bs):
        j = i+len(want)-len(bs)
        body.append(f"uart({b},{want[j] if j>=0 else 0},{int(j>=0)});")


for i, case in enumerate(plan['cases']):
    addr = case['addr']
    if i % 4 == 0:
        xfer(b'')
        xfer(bytes(5),b'PE')
        for frame in plan['frames']:
            xfer(bytes.fromhex(frame) if frame!='40500052' else bytes([64,80,0,addr]))
    data = bytes.fromhex(case['data'])
    body.append(f"start; send({case['miss']},1); stop; start; send({addr*2},0);")
    for b in data:
        body.append(f"send({b},0);")
    if case['split']:
        body.append('stop;')
    body.append(f'''start; send({addr*2+1},0); ds=0; dc=0; #12000;
if(scl!==0) $fatal(1,"expected hold {i}");''')
    for b in data:
        xfer(bytes([0,81,0,0,0]),bytes([0,b]))
    body.append('if(scl!==0) $fatal(1,"early release");')
    for b in data:
        xfer(bytes([64,80,b^165,0]))
    body.append('if(scl!==1) $fatal(1,"no release");')
    for k,b in enumerate(data):
        body.append(f'recv({b^165},{int(k==len(data)-1)});')
    body.append(f'stop; $display("case {i} passed");')
body.append('''$display("PASS 32 exchanges and 32 rejected addresses"); $finish; end
initial #400000000 $fatal(1,"timeout");
endmodule''')
with tempfile.TemporaryDirectory() as tmp:
    bench = Path(tmp)/'bench.v'
    bench.write_text('\n'.join(body))
    subprocess.run(['iverilog','-g2012','-DPEX_SRAM','-DPEX_CODEC1','-s','bench','-o','sim',
                    *sorted((root/'src').glob('pex_*.v')), root/'src/tt_um_shadow30812_pex.v',
                    root/'fpga/live/adapter.v',bench],cwd=tmp,check=True)
    subprocess.run(['vvp','sim'],cwd=tmp,check=True)
