# Pebble Echo 8

One tick is one 50 MHz clock period. All pins are active high and synchronous. An edge at tick t followed by one at tick t+n is separated by n ticks. The controller drives FRAME, CLK, TX and ECHO. The peer drives READY and RX. An independent source drives PULSE. All pins start low. Outside a frame the controller holds FRAME, CLK and TX low.

## Transactions

Accept a runtime request byte Q when idle. Process one request at a time. The caller supplies the next request only after completion. Support successive requests without reset, including after failure. Start the first frame within 4096 ticks of accepting Q.

Raising FRAME with CLK low opens an attempt. The first CLK rise follows 32–1024 ticks later. Each high and low phase lasts 32–1024 ticks except the wait after clock 8. Both ends sample on rising edges. Data must be stable from 8 ticks before through 8 ticks after each sample. Bytes travel most significant bit first.

* On rises 1–8 the peer samples Q on TX. RX stays low. Return TX low by 8 ticks before rise 9 (or by frame end if silent) and keep it low through frame end.
* Keep CLK low after fall 8. In a responding attempt the peer raises READY exactly 64 + 16 × (Q modulo 16) ticks after fall 8 and holds it until FRAME falls. It supplies the first RX bit at READY rise. Rise 9 must follow READY rise by 8–1024 ticks. In a silent attempt READY and RX remain low. End that frame 512–2048 ticks after fall 8 with no further clocks.
* On rises 9–16 sample an arbitrary peer byte R on RX. On rises 17–24 sample a check byte C. The peer updates RX at each intervening falling edge. Accept exactly when C equals the eight-bit complement of R. End the frame 16–1024 ticks after fall 24. No extra clocks are allowed.

End each frame by lowering FRAME with CLK low. The peer clears READY and RX within 8 ticks. Leave at least 64 ticks between frames, including between requests. On silence or bad check in attempt one, repeat Q exactly once, starting 64–2048 ticks after frame end. Each attempt can independently be silent, corrupt or valid, with new reply data. A valid attempt ends the transaction immediately without another frame.

Publish exactly one caller-visible completion record within 2048 ticks of the final frame end. Report attempt count (1 or 2), status (OK, TIMEOUT for final silence, or CHECK for final bad check), and the accepted R on OK or zero on error. Preserve the record until the next request is accepted.

## Concurrent pulse service

From initialization onward, including idle, serial traffic, waits, retries and completion, each PULSE rise requires exactly one ECHO rise 1–32 ticks later. Hold ECHO high for 8–32 ticks then return low. No other ECHO pulses are allowed. PULSE stays high for 48–80 ticks and low for at least 96 ticks. Its edges may coincide with any transaction event. Neither service relaxes the timing of the other.
