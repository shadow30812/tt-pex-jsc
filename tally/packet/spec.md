# Tally Four

A controller reports which of four storage bays are occupied. The responder returns the number of free bays. Both signals are active low and idle high. The controller drives REQUEST and observes REPLY. The responder observes REQUEST and drives REPLY. All times are in milliseconds. The responder tick is 0.5 ms. Input edges need no alignment to ticks.

## Request

After at least 100 ms of initial idle, the controller may send a frame of eight low pulses. Each falling edge starts a cell. Within a frame consecutive falling edges are 45 ± 4 ms apart. Each pulse goes high again after the following duration.

| Bit | Nominal low | Accepted low |
| --- | --- | --- |
| 0 | 5 | 1 through 9 |
| 1 | 25 | 21 through 29 |

All bounds are inclusive. Spacing and width errors may vary independently on every pulse. REQUEST stays high between pulses.

The first four bits are the occupancy flags for bays A, B, C and D in that order. A one means occupied. The next four bits must be their respective complements, also in A, B, C, D order. Any mismatch invalidates the entire frame. All 256 eight-bit patterns are in scope. Truncated frames and timings outside the accepted ranges are unspecified.

## Reply

Measure time from the eighth REQUEST falling edge. For a valid frame, the first REPLY falling edge must occur between 50 and 100 ms inclusive. Send one low pulse plus one additional low pulse for each free bay. Each low lasts 8 through 12 ms. Each high between successive reply pulses lasts 8 through 12 ms. The final rising edge must occur by 210 ms. REPLY stays high at all other times. An invalid frame produces no REPLY edges.

For example, 1010 0101 reports two free bays and returns three pulses. The frame 1010 0111 receives no reply. A full set of bays returns one pulse and an empty set returns five.

## Repeated use

The next frame may start at any time at least 250 ms after the previous frame's eighth falling edge. This applies equally after accepted and rejected frames. Process successive frames independently without a reset or intervention.
