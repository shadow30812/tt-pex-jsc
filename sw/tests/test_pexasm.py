"""pexasm: encodings (hand-computed from isa.md 4.2 / 5.1), directives, errors, timing checker."""

import os
import shutil

import pytest

import pexasm
from pexasm import AsmError, assemble, assemble_all
from pexasm.__main__ import main

HERE = os.path.dirname(os.path.abspath(__file__))


def word(src, header=""):
    return assemble(f".program t\n{header}\n{src}\n").words[0]


@pytest.mark.parametrize("src,expect", [
    ("jmp 5", 0x0005), ("jmp !x, 5", 0x0045), ("jmp x--, 5", 0x0085), ("jmp y--, 5", 0x00C5),
    ("jmpf !y, 5", 0x1005), ("jmp !y, 5", 0x1005), ("jmpf x!=y, 5", 0x1045),
    ("jmp pin, 5", 0x1085), ("jmpf flag, 5", 0x10C5),
    ("wait 1 gpio 23", 0x2097), ("wait 0 pin 3", 0x2023), ("wait 1 irq 7", 0x20C7),
    ("wait 1 event timer", 0x20E0), ("wait 0 event change", 0x2062),
    ("wait 1 event txempty", 0x20E1),
    ("in pins, 1", 0x3001), ("in x, 16", 0x3020), ("in tstamp, 16", 0x30A0),
    ("in osr, 3, crc", 0x30F3), ("in null, 4", 0x3064), ("in isr 2", 0x30C2),
    ("out pins, 1", 0x4001), ("out pindirs, 2", 0x40A2), ("out pc, 6", 0x40C6),
    ("out isr, 8, crc", 0x40F8), ("out null, 16", 0x4060), ("out y, 5", 0x4045),
    ("push", 0x5020), ("push iffull noblock", 0x5040), ("push chain", 0x5030),
    ("pull", 0x50A0), ("pull block", 0x50A0), ("pull ifempty noblock", 0x50C0),
    ("mov x, !y", 0x602A), ("mov x, ~y", 0x602A), ("mov pins, ::isr", 0x6016),
    ("mov osr, ><crc", 0x60DD), ("mov pc, x", 0x6081), ("mov flag, status", 0x6064),
    ("mov pindirs, null", 0x60E3), ("mov isr, pins", 0x60A0),
    ("set pins, 31", 0x701F), ("set flag, 1", 0x7081), ("set pindirs, 3", 0x7063),
    ("set y, 0b101", 0x7045),
    ("ldx 0xAB", 0x80AB), ("ldy 255", 0x90FF),
    ("add x, 3", 0xA003), ("sub y, 15", 0xA03F), ("add x, y", 0xA040), ("sub y, x", 0xA070),
    ("xor x, y", 0xA080), ("and y, x", 0xA0B0), ("shl x, 4", 0xA0C4), ("shr y, 1", 0xA0F1),
    ("crc init", 0xB000), ("crc feed 16", 0xB030), ("crc check", 0xB040),
    ("crc preset 4", 0xB064), ("crc preset usb16", 0xB061), ("crc preset ccitt", 0xB062),
    ("irq set 3", 0xC003), ("irq raise 3", 0xC003), ("irq 3", 0xC003), ("irq clear 2", 0xC042),
    ("irq wait 1 rel", 0xC0A1), ("irq take 7", 0xC0C7),
    ("tmr reload0", 0xD000), ("tmr reload1", 0xD040), ("tmr start 63", 0xD0BF),
    ("tmr stop", 0xD0C0),
    ("nop", 0xF000), ("halt", 0xF020), ("bkpt", 0xF040), ("snap", 0xF060), ("sync 3", 0xF083),
    ("sys 5, 1", 0xF0A1), (".word 0xE123", 0xE123), ("nop [15]", 0xFF00), ("NOP", 0xF000),
])
def test_encodings(src, expect):
    assert word(src) == expect


def test_side_set_field_packing():
    # 4.2 / D4: ".side_set 2 opt pindirs" -> ss_count 3 (incl. enable), 1 delay bit
    h = ".side_set 2 opt pindirs"
    assert word("nop side 3 [1]", h) == 0xFF00
    assert word("nop [1]", h) == 0xF100
    assert word("nop side 0", h) == 0xF800
    p = assemble(f".program t\n{h}\nnop\n")
    assert p.config["EXECCTRL"] == 3 | 1 << 3 | 1 << 4
    assert word("nop side 1 [7]", ".side_set 1") == 0xFF00      # no opt: 1 S bit, 3 D bits
    assert word("nop side 0", ".side_set 4") == 0xF000
    assert word("nop side 9", ".side_set 4") == 0xF900


def read_fw(name):
    with open(os.path.join(HERE, "..", "firmware", name + ".pex")) as f:
        return f.read()


def test_uart_tx_example_exact():
    p = assemble(read_fw("uart_tx"))
    assert p.name == "uart_tx"
    assert p.words == [0x5CA0, 0x7B27, 0x4201, 0x0082, 0xFF00]
    assert p.config == {"WRAP": 4, "EXECCTRL": 0x000A, "SHIFTCTRL": 0x0880}
    assert p.labels == {"bit": 2}


def test_spi_example_exact_and_period_ok():
    p = assemble(read_fw("spi_ctrl_m0"))
    assert p.words == [0x4101, 0xF800, 0x3801]
    assert p.config["SHIFTCTRL"] == 0x8 | 0x8 << 4 | 1 << 8 | 1 << 9
    assert p.config["EXECCTRL"] == 1 and p.config["WRAP"] == 2
    assert p.period == 4 and "ok  line" in p.timing_report


def test_multiple_programs_in_one_file():
    text = read_fw("uart_tx") + "\n" + read_fw("spi_ctrl_m0")
    progs = assemble_all(text)
    assert list(progs) == ["uart_tx", "spi_ctrl_m0"]
    assert assemble(text, "spi_ctrl_m0").words[0] == 0x4101


@pytest.mark.parametrize("name", ["uart_tx", "spi_ctrl_m0", "uart_rx", "i2c_write"])
def test_all_firmware_assembles(name):
    p = assemble(read_fw(name))
    assert 0 < len(p.words) <= 64 and not p.warnings


def test_config_directive():
    p = assemble(".program t\n.config push_thresh=16 pull_thresh=8 autopush=1 in_shift=right "
                 "out_shift=right chain_out=1 jmp_pin=9 clkdiv=2.5\n"
                 ".config in_base=3 out_base=4 out_count=16 set_base=5 set_count=5 ss_base=23\n"
                 ".config tmr_prescale=99\nnop\n")
    c = p.config
    assert c["SHIFTCTRL"] == 0 | 8 << 4 | 1 << 8 | 1 << 10 | 1 << 11 | 1 << 14
    assert c["EXECCTRL"] == 9 << 5
    assert (c["CLKDIV_INT"], c["CLKDIV_FRAC"]) == (2, 128)
    assert c["PINCTRL0"] == 3 | 4 << 5 | 16 << 10
    assert c["PINCTRL1"] == 5 | 5 << 5 | 23 << 8
    assert c["TMR_PRESCALE"] == 99


def test_wrap_defaults_and_directives():
    p = assemble(".program t\nnop\nnop\nnop\n")
    assert p.config["WRAP"] == 2
    p = assemble(".program t\nnop\n.wrap_target\nnop\n.wrap\nnop\n")
    assert p.config["WRAP"] == 1 | 1 << 6


def test_define_expressions_labels():
    p = assemble(".define N 3\n.program t\n.define M N*2\nstart: set x, N+1\n"
                 "loop:\n  jmp x--, loop\n  set y, M|1\n  jmp start\n")
    assert p.words == [0x7024, 0x0081, 0x7047, 0x0000]
    assert p.labels == {"start": 0, "loop": 1}


def test_cli_defines():
    p = assemble(".program t\nset x, K\n", defines={"K": 9})
    assert p.words == [0x7029]


def test_sync_mask_warning():
    p = assemble(".program t\nsync 3\nsync 1\n")
    assert p.warnings and "mask" in p.warnings[0]


@pytest.mark.parametrize("src,msg", [
    (".side_set 1 opt\nnop\nnop [4]", "line 4: delay 4 out of range 0..3"),
    (".side_set 1\nnop", "line 3: side-set value required"),
    (".side_set 1 opt\nnop side 2", "line 3: side-set value 2 out of range"),
    ("nop side 1", "line 2: 'side' used without .side_set"),
    ("jmp nowhere", "line 2: undefined symbol 'nowhere'"),
    ("a: nop\na: nop", "line 3: duplicate label 'a'"),
    ("frob x", "line 2: unknown instruction 'frob'"),
    (".config bogus=1\nnop", "line 2: unknown .config key 'bogus'"),
    (".config in_shift=up\nnop", "line 2: in_shift must be left or right"),
    ("add x, x", "line 2: ALU second register must be 'y'"),
    ("xor x, 3", "line 2: 'xor' takes the other register"),
    ("jmpf x--, 0", "line 2: 'x--' is a jmp condition"),
    ("set x, 32", "line 2: set value 32 out of range"),
    ("in pins, 17", "line 2: bit count 17 out of range"),
    ("in pins, 0", "line 2: bit count 0 out of range"),
    ("wait 1 gpio 24", "line 2: wait index 24 out of range"),
    ("wait 1 irq 8", "line 2: wait index 8 out of range"),
    ("crc feed 0", "line 2: feed width 0 out of range"),
    (".side_set 4 opt\nnop", "line 2: side-set uses more than 4 D/S bits"),
    ("mov x, y--", "line 2: unknown mov source"),
    ("push ifempty", "line 2: unknown push option"),
    ("ldx 256", "line 2: imm8 256 out of range"),
    ("nop 1", "line 2: 'nop' expects 0 operand(s)"),
    (".frob", "line 2: unknown directive .frob"),
])
def test_errors_have_line_numbers(src, msg):
    with pytest.raises(AsmError) as ex:
        assemble(".program t\n" + src + "\n")
    assert any(msg in e for e in ex.value.errors), ex.value.errors


def test_multiple_errors_reported_together():
    with pytest.raises(AsmError) as ex:
        assemble(".program t\nfrob\nset x, 99\nnop\njmp nowhere\n")
    assert len(ex.value.errors) == 3


def test_too_many_words():
    with pytest.raises(AsmError, match="65 words"):
        assemble(".program t\n" + "nop\n" * 65)


# ---------------------------------------------------------------- timing checker
BRANCHY = """.program t
.period 4
.wrap_target
top:    wait  1 pin 0          ; boundary, 1 tick
        jmpf  flag, other      ; 1
        nop                    ; 1
        jmp   top              ; 1  -> 4
other:  nop   [{d}]            ; 1 + d -> 2 + 2 = 4 when d = 1
.wrap
"""


def test_timing_checker_accepts_balanced_branches():
    p = assemble(BRANCHY.format(d=1))
    assert "BAD" not in p.timing_report and p.timing_report.count("ok ") == 2


def test_timing_checker_catches_off_by_one_branch():
    with pytest.raises(AsmError) as ex:
        assemble(BRANCHY.format(d=2))
    errs = ex.value.errors
    assert len(errs) == 1
    assert "line 4: path to line 4 takes 5 ticks, period is 4" in errs[0]
    assert "via lines 4, 5, 8" in errs[0]


def test_timing_checker_loop_without_boundary():
    src = read_fw("spi_ctrl_m0").replace(".period 4", ".period 5")
    with pytest.raises(AsmError, match="takes 4 ticks, period is 5"):
        assemble(src)


INNER = """.program t
.period 4
.wrap_target
        wait  1 pin 0            ; 1
        set   x, 3      [{d}]    ; 1 + d
bit:    out   pins, 1   [2]      ; 3
        jmp   x--, bit           ; 1 -> loop of 4
.wrap
"""


def test_timing_checker_inner_loop():
    p = assemble(INNER.format(d=2))
    assert "timing points at lines 4, 6" in p.timing_report
    with pytest.raises(AsmError, match="line 4: path to line 6 takes 3 ticks"):
        assemble(INNER.format(d=1))
    bad_loop = INNER.format(d=2).replace("out   pins, 1   [2]", "out   pins, 1   [3]")
    with pytest.raises(AsmError, match="takes 5 ticks per iteration"):
        assemble(bad_loop)


def test_timing_checker_explicit_boundary_and_computed_jump():
    p = assemble(".program t\n.period 2\n.wrap_target\n.boundary\nnop\nnop\n.wrap\n")
    assert "timing points at lines 5" in p.timing_report
    with pytest.raises(AsmError, match="computed jump"):
        assemble(".program t\n.period 2\nnop\nmov pc, x\n")


def test_no_period_no_check():
    p = assemble(read_fw("uart_tx"))
    assert p.period is None and "period" not in p.timing_report


# ---------------------------------------------------------------- CLI
def test_cli_writes_hex_and_config(capsys):
    out = os.path.join(HERE, "_out")
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    try:
        src = os.path.join(HERE, "..", "firmware", "spi_ctrl_m0.pex")
        hexf = os.path.join(out, "spi.hex")
        assert main([src, "-o", hexf, "--timing", "--fclk", "50e6"]) == 0
        assert open(hexf).read() == "4101\nf800\n3801\n"
        ns = {}
        exec(open(os.path.join(out, "spi_config.py")).read(), ns)
        assert ns["CONFIG"]["SHIFTCTRL"] == 0x388 and ns["WORDS"] == [0x4101, 0xF800, 0x3801]
        printed = capsys.readouterr().out
        assert "period 4 ticks = 80.000 ns" in printed
        bad = os.path.join(out, "bad.pex")
        with open(bad, "w") as f:
            f.write(".program b\nnop [99]\n")
        assert main([bad, "-o", os.path.join(out, "bad.hex")]) == 1
        assert "line 2: delay 99" in capsys.readouterr().err
    finally:
        shutil.rmtree(out, ignore_errors=True)


def test_python_api_shape():
    p = pexasm.assemble(read_fw("uart_tx"))
    assert isinstance(p, pexasm.Program)
    assert set(vars(p)) >= {"words", "config", "timing_report", "labels"}
    assert p.hex().splitlines()[0] == "5ca0"


def test_clkdiv_rounding_at_maximum():
    src = ".program t\n.config clkdiv={}\nhalt"
    cfg = assemble(src.format(65535.99609375)).config
    assert (cfg["CLKDIV_INT"], cfg["CLKDIV_FRAC"]) == (65535, 255)
    with pytest.raises(AsmError, match="clkdiv"):
        assemble(src.format(65535.999))
