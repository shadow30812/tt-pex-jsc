"""Prove a UART frame and a display update separately with bounded Yosys SAT."""
from pathlib import Path
import sys
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'sw'), str(ROOT/'sw/tests')]
from helpers import firmware


def harness(receiver):
    image = firmware("uart_checked" if receiver else "uart_display")
    assert len(image.words) == 11
    rom = '\n'.join(f"      {i+1}: insn = 16'h{v:04x};" for i,v in enumerate(image.words))
    config = ',\n'.join(f"    .cfg_{k.lower()}(16'h{v:04x})" for k,v in image.config.items())
    stimulus = """
  reg [7:0] data;
  reg stop;
  always @(posedge clk) begin
    if (age == 16) data <= payload;
    if (age == 92) stop <= payload[0];
  end
  wire [7:0] phase = age - 24;
  wire rx = (age < 16 || age >= 96) ? 1'b1 :
            age < 24 ? 1'b0 : age < 88 ? data[phase[5:3]] : payload[0];
  wire push;
  wire [15:0] word;
  wire [7:0] irq;
""" if receiver else ""
    ports = """
    .pin_in({15'd0, rx, 8'd0}), .chain_push(push), .chain_data(word), .irq_set(irq),
""" if receiver else """
    .chain_in_push(age == 16), .chain_in_data({payload, 8'd0}),
"""
    common = f"""
module check(input clk, input [7:0] payload, output bad);
  reg [7:0] age = 0;
  reg [15:0] insn;
  reg [15:0] expected;
  wire [23:0] pins, dirs;
  wire full, trap, halted;
  always @(posedge clk) begin
    age <= age + 1;
    if (age == 16) expected <= {{8'h01, payload}};
  end
  always @* begin
    case (age)
{rom}
      default: insn = 0;
    endcase
  end
{stimulus}
  // Unconnected inputs tied low in the Yosys script.
  pex_engine #(.ENG({0 if receiver else 1}), .IMEM_DEPTH(16), .IMEM_IMPL("FF"),
               .FIFO_DEPTH(4), .HAS_CRC(0), .HAS_CODEC(0)) e (
    .clk(clk), .rst(age == 0), .en(age >= 13), .h_dbg_we(age == 12),
    .prog_we(age >= 1 && age <= 11), .prog_addr(age - 8'd1), .prog_data(insn),
    .cfg_clkdiv_int(16'd1),
{config},
{ports}
    .tx_full(full), .pin_out(pins), .pin_dir(dirs), .st_trap(trap), .halted(halted)
  );
"""
    if receiver:
        return common + """
  assign bad = (age >= 16) && (halted || trap ||
    push != (age == 93 && stop) || (push && word != {data, 8'd0}) ||
    irq[0] != (age == 94 && !stop));
endmodule
"""
    return common + """
  // Compare every high and low phase, including address, data and latch.
  wire [7:0] offset = age - 20;
  wire active = age >= 20 && age < 84;
  wire want_clk = active && offset[1];
  wire want_load = age < 19 || age >= 86;
  wire want_din = expected[15-offset[5:2]];
  assign bad = (age == 16 && full) || (age >= 16 &&
    (halted || trap || dirs[2:0] != 7 || pins[2] != want_load ||
     pins[1] != want_clk || (active && pins[0] != want_din)));
endmodule
"""


def combined():
    """Wire the real chain FIFO between engines. Hold the sampled stop bit."""
    rx = harness(True).replace('module check(', 'module receiver(').replace(
        'output bad);', 'output bad, input full, output push, output [15:0] word);')
    rx = rx.replace('wire full, trap', 'wire trap').replace('wire push;', '').replace(
        'wire [15:0] word;', '').replace('.tx_full(full)', '.chain_full(full)')
    tx = harness(False).split('  // Compare')[0].replace('module check(', 'module display(').replace(
        'output bad);', 'output bad, output full, input push, input [15:0] word);')
    tx = tx.replace('wire full, trap', 'wire trap').replace(
        ".chain_in_push(age == 16), .chain_in_data({payload, 8'd0})", ".chain_in_push(push), .chain_in_data(word)")
    assert '.chain_in_push(push)' in tx and '.chain_full(full)' in rx
    return rx + tx + """
  reg stop;
  always @(posedge clk) if (age == 92) stop <= payload[0];
  wire [7:0] offset = age - 97;
  wire active = stop && age >= 97 && age < 161;
  wire want_load = age < 96 || !stop || age >= 163;
  assign bad = (age >= 16) && (halted || trap || dirs[2:0] != 7 ||
    pins[2] != want_load || pins[1] != (active && offset[1]) ||
    (active && pins[0] != expected[15-offset[5:2]]));
endmodule
module check(input clk, input [7:0] payload, output bad);
  wire a, b, full, push;
  wire [15:0] word;
  receiver rx(clk, payload, a, full, push, word);
  display tx(clk, payload, b, full, push, word);
  assign bad = a || b;
endmodule
"""


def prove(receiver, mutant=False):
    with tempfile.TemporaryDirectory() as tmp:
        print("chain" if receiver is None else "UART" if receiver else "display", "negative control" if mutant else "proof", flush=True)
        model = combined() if receiver is None else harness(receiver)
        if mutant and receiver is None:
            model = model.replace("age >= 163", "age >= 164")
        elif mutant:
            # Negative controls shift the required deadline by one tick.
            model = model.replace('age == 93', 'age == 94') if receiver else model.replace('age >= 86', 'age >= 87')
        Path(tmp, 'check.v').write_text(model)
        sources = ' '.join(str(ROOT/'src'/f'pex_{n}.v') for n in ('engine','fifo','imem','clkdiv','crc'))
        script = f"""read_verilog -sv {sources} check.v
hierarchy -check -top check
flatten
proc
opt
memory
setundef -undriven -zero
opt -full
sat -seq {168 if receiver is None else 101 if receiver else 93} -prove bad 0 {'-falsify' if mutant else '-verify'} -show payload -show bad
"""
        subprocess.run(['yosys','-p',script], cwd=tmp, check=True)


if __name__ == '__main__':
    for receiver in ((None,) if "--chain" in sys.argv else (True, False)):
        prove(receiver)
        prove(receiver, mutant=True)
