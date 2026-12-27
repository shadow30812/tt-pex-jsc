# Bus recovery and two more transmitters

These programs use the existing 50 MHz layout. First load engine 0 over SPI. The [registers workflow](../.github/workflows/registers.yaml) exercises SRAM RTL and the archived functional netlist with the same inputs. All three images fit in one engine.

[Run 52127388497](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52127388497)
passed all six recovery tests, two DCC packets and three stereo pairs
on both RTL and functional gates. These eleven cases have no SDF result.

## I²C bus clear

Use [i2c_clear](../sw/firmware/i2c_clear.pex) only when the host has exclusive ownership. Check for another controller before trying recovery. A low data line during someone else's transaction is normal.

Set G0 and G1 to open drain with pull-ups, set CLKDIV_INT to 50 and TMR_RELOAD0 to 5000 at 50 MHz. With the prescaler at zero, the SCL timeout is 100 µs. Queue one word to start. On an idle bus the program sends no pulses. If SDA stays low, it sends up to nine recovery clocks. When SDA releases, the program creates a STOP, which adds a final SCL rising edge. IRQ 2 flags stuck SDA and IRQ 3 flags stuck SCL. Both paths release the pins and halt. A failed clear needs host intervention.

The [six cases](../sw/bench/rtl_recovery.py) cover idle, release on the first or ninth pulse, stuck SDA, stuck SCL and a clock held low during recovery. The routine follows [NXP UM10204 section 3.1.16](https://community.nxp.com/pwmxy87654/attachments/pwmxy87654/other/19118/1/UM10204.pdf#page=20). Normal register reads still wait for clock stretching without a timeout.

## Model railway DCC

The [host](../sw/host/pex_dcc.py) packs 16 preamble ones, an address, an instruction, their XOR and the separating and final bits into three FIFO words. At 50 MHz and divider 100, [dcc](../sw/firmware/dcc.pex) sends both halves of a one for 58 µs each and both halves of a zero for 100 µs each. The tests reconstruct an idle packet and an address 3 speed/direction command from 89 edges on G0. An external booster would drive the track. The example sends one packet and does not implement continuous refresh.

See the NMRA [electrical timing](https://www.nmra.org/sites/default/files/standards/sandrp/DCC/S/s-9.1_electrical_standards_for_digital_command_control_2021.pdf) and [packet format](https://www.nmra.org/sites/default/files/standards/sandrp/DCC/S/s-92-2004-07.pdf).

## S/PDIF block start

At a 20.346 ns chip period and divider one, [spdif](../sw/firmware/spdif.pex) sends the first stereo frame of a block on G0. Eight clocks per half-cell give about 47.998 kHz per stereo pair. The [host](../sw/host/pex_spdif.py) packs two signed 24-bit values, clears validity, user and channel-status bits and adds even parity. The engine generates the B and W preambles and biphase-mark transitions.

The [receiver](../sw/bench/rtl_spdif.py) checks every transition, both samples and parity for three pairs, including the signed limits. This covers a single frame. It omits the following 191 frames, channel-status management and the electrical interface. See [TI SPRU878B, table 1-2](https://www.ti.com/lit/ug/spru878b/spru878b.pdf#page=21).

## Reproduce from the repository root

```sh
export PYTHONPATH="$PWD/sw"
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20 COCOTB_TEST_MODULES=bench.rtl_recovery
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20.346 COCOTB_TEST_MODULES=bench.rtl_spdif
```
