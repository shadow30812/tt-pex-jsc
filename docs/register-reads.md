# Reading registers at 50 MHz

One [firmware image](../sw/firmware/i2c_read.pex) reads one to eight bytes on G0 (SDA) and G1 (SCL). Enable open drain on both pins and use pull-ups. At 50 MHz the test sets the engine divider to 20. Load the image into engine 0, then queue the words from [request](../sw/host/register_read.py). A pointer of `None` reads the current register. A one-byte pointer selects a register and issues a repeated START without releasing the bus between operations.

The controller ACKs each byte except the last, then sends NACK and STOP. An address NACK raises IRQ 0. Check that flag before draining the RX FIFO. The host unpacks each word high byte first, with an odd final byte in the low half. Eight bytes fill the four-word FIFO.

## What the pins showed

All ten cases passed in [run 52107913942](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52107913942) in SRAM RTL and functional simulation of the archived 50 MHz netlist. Sigrok decoded the observed SCL and SDA samples in both modes. The [checker](../sw/bench/register_check.py) compares the complete I²C event sequence and, for the first seven cases, the stock device decoder output.

| Model | Address | Pointer | Observed reply |
|---|---|---|---|
| LM75 | 0x48 | Current | 25.5 °C |
| DS1307 | 0x68 | 0x00 | Sunday, 27 December 2026 at 12:34:56 |
| RTC8564 | 0x51 | 0x02 | 27 December 2026 at 12:34:56 |
| 24xx EEPROM | 0x50 | 0x24 | Eight bytes, 50 45 58 21 00 AA 55 FF |
| TCA6408A | 0x20 | 0x00 | Inputs 0xA5 |
| MXC6225XU | 0x15 | 0x00 | Raw X and Y bytes 0x12 and 0xFB |
| Nunchuk | 0x52 | Current | Stick 129/100, both buttons released |
| SMBus Read Word | 0x5A | 0x07 | 98 3A E9, host accepts 15000 |
| Corrupt PEC | 0x5A | 0x07 | 98 3A E8, host rejects reply |
| Absent target | 0x48 | None sent | Address NACK, STOP, empty RX FIFO |

The host checks SMBus packet error code (PEC) over both address phases, command and little-endian data. Simulated targets supply fixed replies. The direct reads assume the device is already configured. The reader waits for SCL to rise and has no timeout or arbitration. Use it on a single-controller bus. These cases cover neither device initialization nor SMBus timing compliance.

## Reproduce

With the simulation dependencies and sigrok-cli installed, run from the repository root.

```sh
export PYTHONPATH="$PWD/sw" PEX_CAPTURES="$PWD/reg-captures"
make -C test SRAM=yes CODEC1=yes SIM_BUILD=sim_reg PEX_CLK_NS=20 COCOTB_TEST_MODULES=bench.rtl_register
python3 sw/bench/register_check.py "$PEX_CAPTURES"
```

The [registers workflow](../.github/workflows/registers.yaml) verifies the archived netlist digest, repeats the test with GATES=yes and saves both sets of captures and decoder transcripts.
