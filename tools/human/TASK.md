# Three pulse signatures

Use Python 3.10 or newer. Work alone from this packet. Please avoid AI assistants, existing PEX solutions and outside help. Record when you first read this task, active minutes, attempts, assembly errors and any assumptions. Stop after 90 active minutes or earlier if you prefer. An incomplete submission is useful. No account, hardware, simulator or installation is needed.

## Interface

Write one PEX assembly program for engine 0 at 50 MHz. Use at most 64 instruction words. No host access after start. The harness starts with reset state and PC 0. It loads the assembler configuration, sets CLKDIV_INT to 5000 and CLKDIV_FRAC to zero, and assigns only G0 to E0. Before ownership it sets PIN_OD and PIN_INV on G0. A logical output of one sinks G0 and zero releases it. G0 has an external pull-up. G1 is a peer clock. Inputs see the actual pad levels. Configure your own pin bases, jump pin and shift direction in the program. Use only the two pins and the standard ISA. The harness leaves both timer reload registers at reset defaults.

## Request and reply

The peer starts with G1 low and G0 released for at least 40 ms. Each request has eight bits, most significant first. The peer presents the next bit while G1 is low. It holds data stable through the rising edge and releases or changes it at the falling edge. Each low and high phase lasts between 2 and 4 ms. After bit eight it releases G0 and leaves G1 low for at least 40 ms.

Respond only to these three bytes. Begin the first low pulse between 1 and 3 ms after the last falling edge. Release the line for 2 ms between pulses. Every width and gap has a tolerance of 0.25 ms.

| Byte | Low pulse widths in order |
|---|---|
| 0x37 | 2 ms, 4 ms |
| 0xB2 | 4 ms, 2 ms |
| 0xE5 | 2 ms, 2 ms, 2 ms |

Remain silent for every other byte. Never drive during a request. If the clock stops after any of the first seven bits, either low or held high for 12 ms before falling, discard the partial request. After 40 ms with G1 low and data released, accept the next request without reset. There is no requirement to recover a missing falling edge on bit eight.

## What to return

In the extracted folder run `python3 -m pexasm answer.pex -o answer.hex`. Save your first attempt before editing it. Return that file, your final answer.pex and a short text log of timing, errors, edits and remaining doubts. Include whether you had previously seen PEX, any help used and whether anonymous results may be shared. Permission to publish your code or name is a separate choice. Please omit personal details from the files.
