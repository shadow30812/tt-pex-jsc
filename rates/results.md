# Measured model windows

Family | Firmware | Pad | Clock period (ps) | Feature | Edges | Cells | Cycles | Result
---|---|---|---:|---|---:|---:|---:|---:
UART | `uart_tx` | G13 | 20000 | 8N1 start through stop edge, 55 hex | 2–11 | 9 | 3906 | 115,207.373 baud
SPI | `spi_ctrl_m0` | G13 | 20000 | mode 0 SCK | 1–15 | 7 | 56 | 6,250,000.000 Hz
I²C | `i2c_write` | G1 | 20000 | address SCL, no stretch | 2–16 | 7 | 3465 | 101,010.101 Hz
USB | `usb_dev` | G0 | 20832 | LS device NAK sync | 0–6 | 6 | 192 | 1,500,096.006 bit/s
USB | `usb_commit` | G0 | 20832 | FS device ACK sync | 0–6 | 6 | 24 | 12,000,768.049 bit/s
NEC infrared | `nec_tx` | G14 | 20000 | leader carrier | 1–49 | 24 | 31580 | 37,998.733 Hz
WS2812 | `ws2812` | G13 | 20000 | LED bit cells | 1–45 | 22 | 1375 | 800,000.000 bit/s
DHT22 / AM2302 | `dht22` | G2 | 20000 | host start low | 1–2 | — | 50150 | 1,003.000 µs
TM1637 | `tm1637` | G2 | 20000 | byte CLK | 2–16 | 7 | 3500 | 100,000.000 Hz
HD44780 | `hd44780` | G18 | 20000 | E high | 1–2 | — | 50 | 1.000 µs
SDI-12 | `sdi12` | G0 | 20000 | recorder ? start to stop edge | 2–5 | 9 | 375000 | 1,200.000 baud
Wiegand | `wiegand_tx` | G17 | 20000 | consecutive DATA0 pulses | 2–8 | 3 | 156000 | 961.538 bit/s
JTAG | `jtag` | G15 | 20000 | TCK | 1–15 | 7 | 98 | 3,571,428.571 Hz
PS/2 | `ps2_rx` | G8 | 20000 | peer CLK, received 1C hex | 1–21 | 10 | 40000 | 12,500.000 Hz
CAN 2.0A | `can_tx` | G0 | 20000 | SOF and alternating identifier | 1–12 | 11 | 550 | 1,000,000.000 bit/s
Ethernet | `eth_tx` | G0 | 25000 | Manchester preamble | 2–50 | 48 | 192 | 10,000,000.000 bit/s
1-Wire | `onewire` | G0 | 20000 | reset low | 1–2 | — | 25000 | 500.000 µs
SWD | `swd` | G1 | 20000 | SWCLK during first reset | 2–112 | 55 | 2860 | 961,538.462 Hz
MDIO | `mdio` | G1 | 20000 | MDC | 2–128 | 63 | 1512 | 2,083,333.333 Hz
I²S | `i2s` | G1 | 20000 | BCLK | 2–130 | 64 | 2048 | 1,562,500.000 Hz
DShot600 | `dshot` | G0 | 20000 | word bit cells | 2–32 | 15 | 1249 | 600,480.384 bit/s
LIN | `lin` | G0 | 20000 | sync character | 3–12 | 9 | 23436 | 19,201.229 baud
DMX512 | `dmx512` | G0 | 20000 | null start code low | 3–4 | 9 | 1800 | 250,000.000 baud
HDMI-CEC | `cec` | G0 | 20000 | header bit cells | 3–9 | 3 | 360000 | 416.667 bit/s
APA102 | `apa102` | G1 | 20000 | pixel clocks | 66–192 | 63 | 1260 | 2,500,000.000 Hz
Microwire | `microwire` | G1 | 20000 | READ clock | 2–50 | 24 | 1536 | 781,250.000 Hz
NES controller | `nes_pad` | G1 | 20000 | button clock | 2–16 | 7 | 4200 | 83,333.333 Hz
HX711 | `hx711` | G0 | 20000 | PD_SCK burst | 2–48 | 23 | 2300 | 500,000.000 Hz
four-slot TDM | `tdm_audio` | G1 | 20000 | bit clock | 2–130 | 64 | 2560 | 1,250,000.000 Hz
ARINC 429 | `arinc429` | G0 | 20000 | adjacent ONE pulses | 10–12 | 1 | 500 | 100,000.000 bit/s
SENT | `sent` | G0 | 20000 | 56-tick sync pulse interval | 1–3 | — | 8400 | 168.000 µs
SSI encoder | `ssi_encoder` | G0 | 20000 | clock | 1–23 | 11 | 1100 | 500,000.000 Hz
BiSS-C | `biss_c` | G0 | 20000 | MA clock | 1–69 | 34 | 3400 | 500,000.000 Hz
IrDA SIR | `irda_sir` | G0 | 20000 | adjacent zero pulses | 2–4 | 1 | 432 | 115,740.741 baud
J1850 VPW | `j1850_vpw` | G0 | 20000 | first short symbol | 3–4 | — | 3200 | 64.000 µs
SMBus | `i2c_read` | G1 | 20000 | Read Word address SCL | 2–16 | 7 | 1400 | 250,000.000 Hz
MIL-STD-1553 | `mil1553` | G0 | 20000 | zero bits after sync | 4–32 | 14 | 700 | 1,000,000.000 bit/s
DCC | `dcc` | G0 | 20000 | preamble ones only | 2–26 | 12 | 69600 | 8,620.690 bit/s
S/PDIF | `spdif` | G0 | 20346 | stereo pair cadence from one frame | 2–66 | 1 | 1024 | 47,997.764 Hz
USB PD | `pd_crc` | G0 | 20000 | alternating BMC preamble | 2–74 | 48 | 8001 | 299,962.505 bit/s
EM4100 | `em4100` | G0 | 20000 | Manchester header ones | 2–16 | 7 | 179200 | 1,953.125 bit/s
native SD | `sd_native` | G1 | 20000 | CMD0 clock | 162–256 | 47 | 9400 | 250,000.000 Hz
Qi | `qi_strength` | G0 | 20000 | preamble ones | 2–14 | 6 | 150000 | 2,000.000 bit/s
RC6 | `rc6` | G0 | 20000 | mode bit, envelope | 6–8 | 1 | 44440 | 1,125.113 bit/s
SWIM | `swim_srst` | G0 | 20000 | reset command zeros | 1–9 | 4 | 1100 | 181,818.182 bit/s
HDQ8 | `hdq_read` | G0 | 20000 | address cells | 3–17 | 7 | 70000 | 5,000.000 bit/s
Joybus | `joy_poll` | G0 | 20000 | poll cells | 1–17 | 8 | 1600 | 250,000.000 bit/s
SHT1x | `sht_status` | G1 | 20000 | first five command clocks | 6–14 | 4 | 800 | 250,000.000 Hz
Apple Desktop Bus | `adb_command` | G0 | 20000 | command cells | 3–19 | 8 | 40000 | 10,000.000 bit/s
DALI | `dali` | G0 | 20000 | start and leading ones | 1–13 | 6 | 250000 | 1,200.000 bit/s
RC5 | `rc5` | G0 | 20000 | start bits, envelope | 1–5 | 2 | 177778 | 562.499 bit/s
Sony SIRC | `sirc` | G0 | 20000 | first one mark, envelope | 3–4 | — | 60000 | 1,200.000 µs
