# Drift vane array

Implement the readout of a 256-channel airflow sensor on E1. Submit one answer.pex of at most 64 words. The frozen interface.md, isa.md and SYNTAX.md apply. The host selects a channel with one arbitrary byte S and reads one byte through the fixed I²C controller at address 0x52. Consume the selector and then the read token using blocking pulls. Each request needs a fresh conversion, even on a repeated selector. No sensor activity may precede consumption of the corresponding read token. No hardware CRC is available on E1.

## Pins and timing

All timing refers to pad levels in whole 50 MHz cycles (20 ns each). Intervals include both limits. E1 drives G13 CMD, G14 CLK and G15 SELECT. The array drives G8 DATA, G9 READY and G10 BUSY. All six idle low. Use no other sensor pins. Each attempt begins with SELECT rising and ends with SELECT falling. CLK and CMD must be low on both SELECT edges. CLK rises first at least 3 cycles after selection. Every CLK high lasts 3–8 cycles. Between consecutive pulses within a command or within a reply, CLK stays low for 3–8 cycles. Leave CLK low for at least 3 cycles after the last falling edge before deselecting. No clock edges outside selection.

## Attempt

1. Send exactly eleven clock pulses. The array samples CMD on each rising edge in this order, S bit 0 through bit 7, then 1, 0, 1. CMD may change only while selected with CLK low, including on CLK falling edges. Set up each bit at least 2 cycles before its rising edge and hold through the entire high phase. Return CMD low on or within 3 cycles after the eleventh falling edge and keep it low for the rest of the attempt.
2. Keep CLK low while the array converts. At an independently chosen delay of 7–43 cycles after falling edge eleven, READY rises. BUSY and DATA settle simultaneously with READY. Before this instant all three inputs remain low. READY and BUSY then hold through the attempt. All three inputs return to idle one cycle after deselection.
3. If BUSY is high, send no further clocks. Deselect 3–18 cycles after READY rises. On the first busy indication, leave SELECT low for 5–24 cycles and retry the entire identical command once. On a second busy indication return 0xFE. No third attempt.
4. If BUSY is low, send exactly sixteen more pulses, the first rising edge 3–18 cycles after READY rises. DATA carries a measurement byte M followed by a check byte C, both most significant bit first. Bit one is available with READY. The array presents each succeeding bit one cycle after the preceding reply falling edge and holds it through the next falling edge. It holds the final bit until the inputs return to idle. Read each bit valid at its rising edge. Deselect within 18 cycles of the final falling edge. When BUSY is high DATA stays low.

## Result and grading

A valid pair has M in 0x00–0xFD and C equal to the eight-bit complement of M. Return M for a valid pair. Return 0xFF for any other pair, including reserved measurements with correct complements. Never retry malformed data. No missing READY, truncated frames or other electrical faults occur.

After final deselection, deliver exactly one word equal to the result byte shifted left eight bits via push block chain. The push must retire strictly before cycle A + 640, where A is the falling SCL edge ending the ACK bit of the I²C read address, including on the slowest retry path. This deadline covers delivery to E0. E0 handles subsequent I²C serialization. Resume idle service without a reset, halt or trap. No activity between requests except the specified return to idle.

Hidden trials cover selector patterns, varying conversion delays including endpoints, both busy paths, valid and malformed replies including reserved values, chaining across errors and repeated channels, wire timing, FIFO behavior and worst-case latency. The same program must satisfy all cases.
