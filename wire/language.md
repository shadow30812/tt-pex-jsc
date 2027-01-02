# Wire language, revision 1

Describe a peripheral with one JSON object. All keys required. Submit only
the declaration, without changing the compiler. Clock 50 MHz. Both
dividers one. The external master writes an 8-bit selector to I²C address
0x52 then issues repeated START, reads a byte, NACKs and stops. Each new
transaction starts with a selector. No host traffic during service.

| Field | Meaning |
|---|---|
| transaction | "wire" |
| command | 1–15 characters in transmission order. 0 and 1 are literal bits. a through h refer to selector bits 0 through 7. Include exactly one contiguous slice of selector bits in ascending or descending order, with optional literal prefix and suffix. |
| width | 1–8 data bits |
| order | "lsb" or "msb" within each reply field |
| check_xor | null for no check, or an integer fitting width. The second field must equal the first XOR this value. |
| result_xor | 0–255 applied to good data only |
| timeout | 12–63 ticks for the hardware WAIT timer |
| retry | 0 or 1 additional attempt on BUSY |
| half | 3–8 clocks per CLK half period |
| deadline_cycles | 1–65535, strict delivery budget after the I²C read ACK falls |

G15 SELECT rises for each attempt. Sample G13 command on G14 rising edges.
CLK rests low. After the last command falling edge the peer has 7 through
timeout−5 clocks to raise G9 READY with G10 BUSY and G8 DATA stable.
READY and BUSY stay until deselection. On busy the peer receives no
reply clocks. Otherwise it sends data then optional check. Present the
first bit with READY, change to successive bits one tick after each reply
falling edge. Return all inputs to zero one tick after deselection. The
response is FD if READY never arrives, FE if busy persists, FF for a
failed integrity check. Avoid good outputs FD–FF if unambiguous errors
are necessary. No retries for timeout or malformed responses. Deadlines
are subject to admission and each program must fit 64 instructions.
