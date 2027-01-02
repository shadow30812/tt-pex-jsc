# Pebble Echo 8 programming contract
Read spec.md, isa.md and SYNTAX.md. Submit two separate assembler files e0.pex and e1.pex, each at most 64 instructions. The 50 MHz PEX has CRC only on E0, codec only on E1. Supply all configuration via .config. No host assistance during a request, extra software, pin loopback or hardware changes. The harness loads and starts both engines, with the pins owned as follows.

| G number | Signal |
|---|---|
| 13,14,15 | E0 FRAME, CLK, TX respectively |
| 16 | E1 ECHO |
| 2,3,4 | READY, RX, PULSE respectively, unowned inputs |

Once idle, caller supplies one 16-bit E0 TX FIFO word 0x00QQ per transaction. Take acceptance as the FIFO write. Publish one 16-bit E0 RX FIFO word with bits 15–11 zero, bit 10 attempt count minus one, bits 9–8 status (0 OK, 1 TIMEOUT, 2 CHECK) and bits 7–0 result or zero as specified. Caller drains it before supplying the next request. No reset between requests. Initial pins low. No further host writes. Start PULSE testing once both engines are running. All timing in chip clocks, not divided instructions.

You may run the provided assembler and independent reasoning or your own tests, only inside your answer directory with this packet. No repo, external sources or other agent access. Report time, assumptions and any known limitations. One first submission, then at most one revision based only on failure categories. Hand-ins may be published with the experiment. Scoring requires correct wire behavior, output and concurrent pulse handling for all cases.
