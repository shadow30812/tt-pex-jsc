# Asynchronous inputs and metastability
<!-- summary: What happens when a signal changes at the wrong moment for a flip-flop, why two flip-flops in a row fix it, edge detection, glitch filters, reset synchronisers, and why PEX's host SPI must run at most at an eighth of the chip clock. -->

Chapter 4 assumed every flip-flop input comes from another flop on the same clock, so the
tools can guarantee setup and hold. The outside world gives no such guarantee. A button, a
UART line or a host's SPI clock can change at any moment, including the few picoseconds
around a clock edge where setup and hold are violated. This chapter is about what happens
then, and the standard circuits that make it safe.

## Metastability

A flip-flop is built from two cross-coupled inverter loops (latches). Each loop has two
stable states, 0 and 1, and one **unstable balance point** in between, like a ball on top of
a hill. If the input changes just as the flop closes, the loop can be left near the top of
the hill: its output sits at an in-between voltage for a while before falling to 0 or 1.

That in-between period is **metastability**. Its key properties:

- Which way it resolves is **random**.
- How long it takes is **unbounded in principle** but falls off exponentially: the
  probability that the flop is still undecided after a time *t* is about e^(−t/τ),
  where τ is a property of the flop (tens of picoseconds in a modern process).
- While undecided, different gates reading the output can see **different values**, and the
  output's late arrival can break timing for everything downstream.

You cannot prevent metastability on an asynchronous input. You can only give it time to
resolve before anyone uses the value.

## The two-flop synchroniser

The standard circuit is two flip-flops in a row, on the destination clock, with nothing
between them:

```verilog
reg s1, s2;
always @(posedge clk) begin
  s1 <= async_in;     // may go metastable
  s2 <= s1;           // has almost a whole clock period to resolve before sampling
end
// use only s2
```

If `s1` goes metastable, it has nearly a full clock period to settle before `s2` samples it.
The chance that it is still undecided after a full period is astronomically small, so `s2` is
a clean 0 or 1. The design then uses only `s2`.

The result is described by the **mean time between failures**:

```
MTBF = e^(t_r / τ) / (T_w · f_clk · f_data)
```

where t_r is the time allowed for resolution (about one period), T_w
a small window around the edge, and *f* the clock and data rates. Because t_r
sits in an exponent, one extra flop multiplies the MTBF by an enormous factor. Two flops are
the usual choice; very fast clocks use three.

Costs:

- **Latency**: the value appears 2 cycles later than it would otherwise.
- **Uncertainty of one cycle**: whether a change just before an edge is seen on this edge or
  the next is random. A synchronised signal's timing is therefore only known to within one
  clock cycle.

> **Pitfall** Synchronise each asynchronous signal *once*, in one place, and fan out the
> synchronised version. If two flops sample the same raw input separately, they can resolve
> differently and the logic sees two different values of "the same" signal.

> **Pitfall** A multi-bit value (a bus) cannot be synchronised bit by bit: if it changes
> while being sampled, some bits may be caught old and some new, giving a value that never
> existed. Multi-bit crossings need handshakes, Gray codes or asynchronous FIFOs. PEX avoids
> the problem entirely: every external signal it samples is a single bit with its own
> meaning.

## Clock domain crossings

A **clock domain** is the set of flops driven by one clock. A signal passing between two
domains is a **clock domain crossing** (CDC), and is asynchronous from the receiver's point of
view, even if both clocks are crystal-accurate. Designs with several clocks need careful CDC
design and special verification tools.

PEX has **one clock domain** by design. Everything that comes from outside, including the host
SPI clock, is treated as an asynchronous data signal and synchronised.

> **In PEX** The original plan made this decision (D3 in the plan, quoted in
> `src/pex_host_spi.v`): no logic is clocked by SCK. The cost is speed, covered below.

## Edge detection

Once a signal is synchronised, its edges are found by comparing it with its previous value:

```verilog
reg s1, s2, s3;
always @(posedge clk) {s3, s2, s1} <= {s2, s1, async_in};
wire rise = s2 & ~s3;     // one-cycle pulse on a 0 -> 1 change
wire fall = ~s2 & s3;
```

`rise` is a clock enable (chapter 3) that is high for exactly one cycle per edge. Logic that
"runs on SCK" is written as logic that runs on `clk` and does something when `rise` is 1.

## Why the host SPI is limited to fclk/8

An SPI peripheral samples MOSI on each SCK rising edge and must present the next MISO bit
before the host samples it. If SCK is only sampled by the core clock, the chip needs several
`clk` cycles to see each SCK edge:

| Step | Cycles |
|---|---|
| SCK changes on the pad | 0 |
| Two synchroniser flops | +2 |
| Edge detection compare | +1 (the detected edge is now a one-cycle pulse) |
| Update the output register driving MISO | +1 |

So about four `clk` cycles pass between SCK changing and the chip reacting. Each half period of
SCK must therefore be at least four `clk` cycles, which makes SCK at most **fclk/8**. At
37 MHz that is about 4.6 MHz, plenty for loading 64-word programs.

> **In PEX** `docs/isa.md` decision D14 records this: the original plan said fclk/4, the RTL
> analysis showed four cycles per half period were needed, and the limit became fclk/8. The
> unit test `test/unit/unit_host_spi.py` checks fclk/8 and slower, odd ratios, and the host
> driver's tests model 8 cycles per SPI bit.

## Inputs to the protocol engines

Every one of PEX's 24 protocol pins can be an input. Each goes through two synchroniser flops
before any engine sees it, so an engine sees the pad **exactly 2 cycles late**. Because that
delay is fixed and documented, firmware timing stays predictable: a protocol that samples in
the middle of a bit knows exactly where the middle is.

## Glitch filters

A synchroniser removes metastability but not **glitches**: short, unwanted pulses on a line,
from noise, ringing on long wires or a bouncing mechanical contact. A glitch that is long
enough to be sampled looks like a real edge.

A **glitch filter** (or debouncer) accepts a new input value only after it has been stable for
*L* consecutive samples:

```
if (in != filtered) count = count + 1, and when count reaches L: filtered = in
else count = 0
```

Pulses shorter than *L* cycles are ignored. The cost is *L* cycles of extra latency on every
real edge, and a longer *L* also rejects legitimate short pulses, so it must fit the protocol.

> **In PEX** `src/pex_pins.v` has an optional filter per pin after the synchroniser,
> selected by 2 bits in `PIN_FILT0`–`PIN_FILT2`: off, or a length of 2, 3 or 7 cycles. Engines
> see the filtered value; the host's `GPIO_IN` registers show the unfiltered synchronised
> value. I2C, whose open-drain lines (chapter 14) can ring on slow edges, is the typical user.

## Reset synchronisation

Reset is an asynchronous input too. Pressing reset (asserting) can happen at any time without
harm: everything simply goes to its reset state. **Releasing** reset is the danger: if
`rst_n` rises right at a clock edge, some flops may leave reset on this edge and others on the
next, and the design starts in a state that was never designed.

The standard fix is **asynchronous assert, synchronous deassert**: two flops with an
asynchronous reset, whose D input is a constant 1:

```verilog
always @(posedge clk or negedge rst_n_async)
  if (!rst_n_async) q <= 2'b00;          // assert immediately
  else              q <= {q[0], 1'b1};   // release after two clean edges
assign rst = ~q[1];
```

When `rst_n_async` falls, `rst` asserts immediately, with no clock needed. When it rises, the
1 has to pass through both flops, which is a two-flop synchroniser, so `rst` releases on a
clock edge, cleanly, everywhere at once.

> **In PEX** This is `src/pex_reset_sync.v`, line for line. Its output `rst` is the
> synchronous reset of every other flop (chapter 3), and it is the subject of formal property
> F-RST-1 (chapter 13): no pin is driven while in reset or before the host assigns an owner.

## Summary

- A flop that samples a changing input can go **metastable**; resolution time is random but
  falls off exponentially.
- Two flops in a row (a **synchroniser**) give the value a full period to resolve; use only the
  second flop's output, and synchronise each signal once.
- Asynchronous single-bit signals are synchronised, then **edge-detected** into one-cycle
  enables; this is how PEX handles its host SPI clock with no second clock domain, at the cost
  of SCK ≤ fclk/8.
- **Glitch filters** reject short pulses at the cost of latency.
- Reset asserts asynchronously and **releases synchronously**.

Next: [From RTL to layout](06_flow.md).
