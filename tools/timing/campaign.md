# PEX timing campaign

## 1 January 2027 · N1 experiment

Keep v1.10-submission at 4fa0331, run 52999328461. SPI change 196bba0
requires a fresh route. Its pin regression failed on M6 RTL and passed on
both updated engines, including incomplete reads at seven SCK phases.
The SPI proof and cover tasks, 11 unit and nine lockstep tests passed.

At M6, 15 over-limit input slews came from delay cells and six from
address muxes. Four output loads exceeded 64 fF. In a local OpenSTA
sensitivity test, driver-end buf_4 cells on these 25 nets kept downstream
M6 parasitics and used 5 or 15 fF stub loads. Slow setup was +1.141
or +1.103 ns and fast hold +0.114 ns. This is an estimate on old routing.
Local OpenSTA's violator list omits two marginal cap entries in the
baseline, so use the full flow reports for acceptance.

N1 uses post-CTS pin spans and driver types. On the archived step 39
database it chose 32 nets, including the 25 above, and legalized locally.
The old hand edits refer to M6 instance names and distances and cannot
be reused after resynthesis. N1 replaces both old timing steps. Inspect
antenna and hold again. Require 20 ns, setup at least +1 ns, hold at
least +0.100 ns, electrical review and two qualifying runs before promotion.

## 30 December 2026 · M6 on main

[Main run 52710053354](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52710053354) built the M6 layout from `b9ff933`. All 10 prechecks, 30 baseline gate tests and 25 Ethernet tests passed. The netlist, LEF, 24 timing metrics and slow-corner pin report matched the two independent builds. The GDS and nominal SPEF also matched after removing timestamps.

## 30 December 2026 · M3 at 50 MHz

[Run 52544740191](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52544740191) and [repeat 52574151011](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52574151011) built `3d54f42` independently. Both measured +0.824000 ns setup and +0.114207 ns hold at 20 ns with zero TNS. Each passed 10 prechecks, 30 main gate cases and 25 Ethernet cases. The gate netlist and LEF matched byte for byte. GDS and nominal SPEF matched after timestamp removal. The netlist SHA-256 is `117e19cc6efe9ca71cb6d76751921fbebf4fb030d0867b9dbcc0594be79a1a5d`.

The [pin audit](m3-electrical.tsv) matched across both builds. The 320 slow warnings affect 275 distinct nets. M3 meets both project margins and gains 0.205 ns setup over v1.9. Keep 50 MHz. Setup is still 0.176 ns below the 1 ns stretch goal and hold remains below 0.5 ns. The earlier v1.9 layout stays archived.

## 27 December 2026 decision

The [50 MHz build](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52041031270)
at `38378f8` cleared both project margins at 20 ns. The final NOR
connection moved worst setup from +0.3723 to +0.6188 ns. Worst hold was
+0.1142 ns. Total negative slack was zero in all three corners. The slow
corner has 222 fanout, 96 slew and four capacitance violations.
Keep the verified 48 MHz archive as the fallback. The +1.000 ns threshold
for a 51 MHz attempt was not reached.

[The firmware replay](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52048872089)
checked the frozen netlist at SHA-256
`a9d249cb5790de1627e06834f977f7d91934c819e6bb67f1d5dd308089dcf9dd`.
It passed 13 new cases at 50 MHz and the 47 release cases, eight examples
and 15 sigrok checks at 48 MHz. [Seven peripheral tests](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52050595150)
at 50 MHz included one repeated Microwire transaction and six new examples.
Five of the seven got independent sigrok checks.

## Previous decision at 48 MHz

The 48 MHz layout at `77b32f4` improves worst setup by 0.289 ns
over `948fc43`. Hold changed by −0.0001 ns. The slow-corner counts changed
from 230/78/4 to 222/88/5 for fanout, slew and capacitance. Keep 47 MHz
as the fallback. The next target is 50 MHz. At 20 ns, four of the 1,000
sampled setup paths project negative, with a worst estimate of −0.0575 ns.
The best of three routed 50 MHz trials missed setup by 0.1163 ns. See the routing results below.

## 47 MHz fallback evidence

Both 47 MHz runs passed 10 prechecks and 30 functional gate tests. GDS and extracted parasitics matched after removing timestamps. The netlists and LEFs matched byte for byte. No simulation here measures silicon speed. Extracted static timing gives the following worst slacks in ns.

| Corner | Setup | Hold |
|---|---:|---:|
| Slow, 1.08 V, 125 °C | +0.7159 | +0.6225 |
| Typical, 1.20 V, 25 °C | +8.4259 | +0.2966 |
| Fast, 1.32 V, −40 °C | +12.8423 | +0.1140 |

Both total negative slacks are zero. Hold clears the target by only 14.0 ps. No critical pins were disconnected. Only the unused top-level ena input appears in the disconnect report. Before stripe extension, the grid check warned about SRAM power. The final IR-drop step confirmed connectivity on both VPWR and VGND. Metal3 had 15 global routing overflows. Detailed routing, DRC, antenna and LVS passed. Slow-corner fanout, slew and capacitance still have 214, 92 and 4 violations. This is timing closure with outstanding electrical warnings. Standard cells occupy 383,838 µm² and the two macros occupy 30,480.9 µm². Power is a tool estimate.

## What changed

At 25 ns, retargeting the submission missed setup by 0.571 ns. Excluding the weakest buffer raised slack to +1.278 ns. At 41 MHz a five-load NOR took 2.672 ns. The stronger version took 1.293 ns. Further sizing and a buffer on virtual pin 23 brought 23 ns hold from +0.0858 to +0.1143 ns. At 45 MHz, two buffers isolate six remote loads and four earlier taps bypass 29 intermediate buffer stages across the branches. Other consumers retain their original connections.

The worst 45 MHz path starts at engine 1 instruction bit 0 and ends at engine 0 TX FIFO word 1 bit 9. In 1,000 sampled internal setup paths, 10 project negative at 48 MHz and 88 at 50 MHz. At 20.832 ns, 46 miss the +0.5 ns target. This projection keeps placement and wire delays fixed. In the actual 48 MHz taps run the worst launch changed to bit 2 at the same destination. Six endpoints failed and 30 missed the margin. Isolating twelve remote loads on five drivers reduced the worst setup miss from 0.6792 to 0.4920 ns. The last two failing paths start at bit 0 of engine 1 and end at _46366_/D and _46350_/D. The FIFO RTL rewrite proved equivalent and reduced generic logic depth, but routed setup fell by 0.2713 ns against the identical 40 MHz physical control.

The 46 MHz design shortens a five-buffer detour near an XNOR. The slowest path now goes from engine 1 instruction bit 2 to engine 0 TX FIFO word 2 bit 13. Of 1,000 internal paths, two project negative at 48 MHz and 68 at 50 MHz. At 20.832 ns, 32 fall below +0.5 ns.

## After 46 MHz

| Stage | Evidence and decision |
|---|---|
| 48-four | Isolating eight loads on four drivers reduced the setup miss to 12.8 ps. Eight paths still fell below +0.500 ns. |
| 48-eight | Two output buffers and two input changes brought setup to +0.2719 ns. All checks passed. Preserve as the 47 MHz starting point. |
| 48-margin | Three shorter instruction branches exposed different launch bits at the same FIFO entries. Setup regressed to −0.0637 ns. All ten paths below margin now crossed one of two gates. |
| 47-clock | Reuse 48-eight at 21.276 ns. The 0.444 ns period increase produced exactly 0.444 ns more setup slack. Hold stayed at +0.1140 ns. |
| 48-fifo | Isolate three loads 654–715 µm away and two loads 337–345 µm away on the 48-margin branch. Setup reached +0.4855 ns. Only one endpoint missed the margin. Fanout rose to 230. |
| 48-bit12 | Feed the NAND input from the preceding buffer 36 µm away. It bypasses a 0.291 ns stage. Check for displacement of the critical path before accepting the change. |

The sampled path list contains the worst reported paths for the current layout. A newly critical launch bit can be absent from the previous list even when it reaches the same endpoint. All estimates therefore require fresh routing and extraction.

At 47 MHz the worst path starts at engine 1 instruction bit 6 and reaches RX FIFO word 3 bit 15 in that engine. At 50 MHz, 28 of 1,000 reported paths project negative and 116 miss +0.5 ns. The 48-fifo layout reduces those counts to 10 and 47.

At four clocks per bit the 47 MHz ceiling is 11.75 Mbit/s. The [protocol tests](protocol-clocks.md) cover Manchester at 40, 48 and 50 MHz and USB line coding at 48 MHz. USB low-speed turnaround at 47 MHz fits at 235 clocks and exceeds 5 µs at 236.

## Reproduce

Check out 6e8109b on a separate branch. Use the pinned GitHub Actions flow. Run the following from the repository root, replacing the artifact path with the extracted directory.

```sh
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=21.276
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=21.276 COCOTB_TEST_MODULES=test_usb_target
sh formal/run.sh
bash tools/timing/report.sh /path/to/GDS_logs
python3 tools/timing/pex_timing.py /path/to/GDS_logs --mhz 39 40 42 45 48 50
```

## Routes in the original difficulty order

| Rank | Route | Decision |
|---:|---|---|
| 1 | Period only | Measured in A. Keep as control. |
| 2 | Buffer removal | B regressed. Retain synthesis buffers. |
| 3 | Timing-driven placement | Bundled with B. No isolated gain established. |
| 4 | Routed timing repair | C worsened setup and missed hold margin. |
| 5 | Routed electrical repair | D also changed fanout. A-repair alone still missed setup. |
| 6 | Repair margins | B and C did not justify larger global margins. Local hold padding worked. |
| 7 | Synthesis recipes | Deferred. Changing mapping invalidates the verified physical selectors. |
| 8 | Fanout | D reduced fanout violations to 154 but missed setup by 3.797 ns. Other values untested. |
| 9 | Density | Retain placement. Metal3 already overflowed at global routing. |
| 10 | Move SRAM | Deferred. Cross-engine FIFO wires dominate and the present rails connect. |
| 11 | WAIT and GPIO | No WAIT condition dominates the current reported paths. |
| 12 | Autopush | Standalone and combined versions regressed physical setup. |
| 13 | FIFO occupancy | Predicate work stayed local. The measured bottleneck crosses the data path. |
| 14 | Local enables | OSR reached +0.401 ns. FIFO issue passed equivalence but lost to the control. |
| 15 | Replicated decode | Physical taps reuse existing signals. RTL replication remains untested. |
| 16 | Precomputed controls | Threshold tested. Other controls need same-edge CSR proofs. |
| 17 | Parallel PC | Deferred. No PC endpoint among the limiting 45 MHz paths. |
| 18 | Targeted physical edits | Winner through 47 MHz. Verify topology guards on every new placement. |
| 19 | Soft regions | Cross-engine FIFO traffic limits the benefit of clustering by engine. Untested. |
| 20 | Re-encoding | Preserve the ISA and existing firmware. Internal remapping adds decode work. |
| 21 | Shadow storage | Deferred. Adds 384 flops plus read muxes and synchronized writes. |
| 22 | Useful skew | A 14.0 ps hold cushion leaves little room for a clock change. |
| 23 | Fetch register | Extra latency affects redirect and stall timing. |
| 24 | Prefetch | Requires invalidation and redirection proofs. |
| 25 | Split commit | Forwarding and interlocks require a separate architecture review. |
| 26 | Split clocks | A faster pin subsystem would not establish the same instruction throughput. |

## Run ledger

Links open the workflow with its artifacts. Durations include downstream jobs. Slacks are in ns. F/S/C counts refer to slow-corner fanout, slew and capacitance. Utilization is in percent and power in mW. A failed GDS cannot validate precheck or gate simulation. A dash means the measurement was unavailable.



| Run | Commit | Change | ns | Setup | Hold | F/S/C | Util. | Power | Min | Result |
|---|---|---|---:|---:|---:|---|---:|---:|---:|---|
| [baseline](https://github.com/shadow30812/tt-pex-jsc/actions/runs/47592110942) | `1950c5d` | submitted SRAM and codec | 27 | 1.428969 | 0.108771 | 228/131/44 | 33.486 | 5.173 | 68 | pass |
| [A0](https://github.com/shadow30812/tt-pex-jsc/actions/runs/50827544000) | `355a5cb` | control before Pages guard | 25 | - | - | -/-/- | - | - | 1 | cancelled |
| [A](https://github.com/shadow30812/tt-pex-jsc/actions/runs/50827766264) | `8930b13` | period and clock metadata only | 25 | -0.5710 | 0.1088 | 228/131/44 | 33.486 | 5.583 | 50 | setup failure |
| [B](https://github.com/shadow30812/tt-pex-jsc/actions/runs/50829636282) | `44bf317` | remove buffers and enable timing-driven placement with 0.50 ns post-CTS setup margin | 25 | -1.5856 | 0.1079 | 265/177/6 | 31.322 | 5.589 | 45 | setup failure |
| [C](https://github.com/shadow30812/tt-pex-jsc/actions/runs/50838213586) | `60d4536` | B plus routed setup and hold repair | 25 | -1.6474 | 0.0975 | 257/145/7 | 31.326 | 5.585 | 31 | setup failure |
| [D](https://github.com/shadow30812/tt-pex-jsc/actions/runs/50874560251) | `1a6464e` | C with routed electrical repair and fanout 8 | 25 | -3.7966 | 0.0694 | 154/123/6 | 31.407 | 5.554 | 39 | setup failure |
| [A-repair](https://github.com/shadow30812/tt-pex-jsc/actions/runs/50874559883) | `c33983e` | A with routed timing and electrical repair | 25 | -0.4799 | 0.1016 | 231/180/48 | 33.485 | 5.585 | 44 | setup failure |
| [OSR](https://github.com/shadow30812/tt-pex-jsc/actions/runs/50874826697) | `2d7a0f9` | A with local OSR and TX enables | 25 | 0.4013 | 0.1112 | 238/138/32 | 33.262 | 5.603 | 93 | pass below setup margin |
| [autopush](https://github.com/shadow30812/tt-pex-jsc/actions/runs/50882970480) | `43e4248` | A with precomputed autopush threshold | 25 | -1.2111 | 0.0991 | 221/132/56 | 33.896 | 5.757 | 48 | setup failure |
| [strong](https://github.com/shadow30812/tt-pex-jsc/actions/runs/50882392677) | `d83fe0d` | A excluding sg13cmos5l_buf_1 | 25 | 1.2783 | 0.1142 | 221/109/6 | 34.289 | 5.611 | 99 | pass |
| [strong-repeat](https://github.com/shadow30812/tt-pex-jsc/actions/runs/50930195455) | `d83fe0d` | independent rebuild of strong | 25 | 1.2783 | 0.1142 | 221/109/6 | 34.289 | 5.611 | 105 | pass |
| [41-control](https://github.com/shadow30812/tt-pex-jsc/actions/runs/50977803252) | `ea9108e` | 40 MHz layout retargeted | 24.39 | 0.2221 | 0.1068 | 224/114/5 | 34.300 | 5.747 | 71 | pass below setup margin |
| [41-nor-odb](https://github.com/shadow30812/tt-pex-jsc/actions/runs/50988198191) | `85c938f` | swap without Liberty | 24.39 | - | - | -/-/- | - | - | 6 | OpenROAD callback crash |
| [41-nor](https://github.com/shadow30812/tt-pex-jsc/actions/runs/50989726918) | `b2379f2` | size one long NOR with Liberty loaded | 24.39 | 1.2392 | 0.1047 | 225/104/7 | 34.296 | 5.754 | 106 | pass |
| [41-repeat](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51007478400) | `b2379f2` | independent rebuild of 41-nor | 24.39 | 1.2392 | 0.1047 | 225/104/7 | 34.296 | 5.754 | 83 | pass |
| [23-drivers](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51026232092) | `b055295` | strengthen decode pair and FIFO driver | 23.000 | 0.6972 | 0.0858 | 224/94/8 | 34.272 | 6.090 | 93 | pass below hold margin |
| [23-hold](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51043656118) | `42a8a13` | pad virtual pin 23 readback | 23.000 | 0.5780 | 0.1143 | 215/101/8 | 34.278 | 6.087 | 76 | pass |
| [23-repeat](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51058739641) | `42a8a13` | independent rebuild of 23-hold | 23.000 | 0.5780 | 0.1143 | 215/101/8 | 34.278 | 6.087 | 105 | pass |
| [22-loads](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51065803942) | `1ecb1b2` | isolate six remote decode loads | 22.000 | -0.1575 | 0.1117 | 223/106/5 | 34.288 | 6.366 | 56 | setup failure |
| [48-tree](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51080254076) | `5e98f00` | bypass 18 buffers on three instruction branches | 20.832 | -1.0832 | 0.1100 | 218/104/7 | 34.289 | 6.728 | 74 | setup failure |
| [22-bit1](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51097371712) | `89be79d` | shorten bit 1 by eleven buffers | 22.000 | 0.3372 | 0.1143 | 220/100/5 | 34.299 | 6.366 | 86 | pass below setup margin |
| [22-bit0](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51118964140) | `56c4379` | shorten second bit 0 branch | 22.000 | 0.3177 | 0.1129 | 223/115/5 | 34.291 | 6.367 | 119 | pass below setup margin |
| [45-clock](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51146829391) | `237459b` | 45 MHz retarget of 22-bit1 with bounded I2C negative control | 22.222 | 0.5592 | 0.1143 | 220/100/5 | 34.299 | 6.303 | 83 | pass |
| [45-repeat](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51161850009) | `237459b` | independent rebuild of 45-clock | 22.222 | 0.5592 | 0.1143 | 220/100/5 | 34.299 | 6.303 | 87 | pass |
| [48-taps](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51162944319) | `004149a` | retap decode inputs from equivalent buffer outputs | 20.832 | -0.6792 | 0.1140 | 206/101/8 | 34.257 | 6.723 | 50 | setup failure |
| [48-pairs](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51175795822) | `5040ebd` | paired bit 0 and bit 2 taps plus engine 0 detour | 20.832 | -0.8693 | 0.1137 | 218/111/6 | 34.303 | 6.718 | 80 | setup failure |
| [fifo-local](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51192366663) | `1c86517` | local issue and remaining autopush threshold on strong control | 25.000 | 1.0070 | 0.1089 | 229/64/7 | 33.885 | 5.600 | 75 | pass below control |
| [48-remote](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51231158746) | `0b96a57` | isolate 12 remote sinks on five data and select drivers | 20.832 | -0.4920 | 0.1133 | 220/76/6 | 34.312 | 6.722 | 83 | setup failure |
| [46-clock](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51244626258) | `b6b4311` | bypass five buffers on the XNOR branch of 48-remote | 21.738 | 0.8107 | 0.1139 | 225/100/4 | 34.313 | 6.443 | 119 | pass |
| [46-repeat](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51261420146) | `b6b4311` | independent rebuild of 46-clock | 21.738 | 0.8107 | 0.1139 | 225/100/4 | 34.313 | 6.443 | 109 | pass |
| [48-four](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51519880547) | `7265e38` | isolate eight remote sinks on four limiting drivers | 20.832 | -0.0128 | 0.1142 | 223/90/5 | 34.301 | 6.713 | 77 | setup failure |
| [48-eight](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51533813818) | `6eb9747` | isolate five loads and retap two inputs | 20.832 | 0.2719 | 0.1140 | 214/92/4 | 34.293 | 6.717 | 76 | pass below setup margin |
| [48-margin](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51546103255) | `f1f875d` | shorten three instruction branches from 48-eight | 20.832 | -0.0637 | 0.1133 | 224/90/4 | 34.318 | 6.721 | 63 | setup failure |
| [47-clock](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51557133249) | `6e8109b` | retarget 48-eight without changing physical scripts | 21.276 | 0.7159 | 0.1140 | 214/92/4 | 34.293 | 6.578 | 71 | pass |
| [48-fifo](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51557603708) | `948fc43` | two FIFO buffers after 48-margin | 20.832 | 0.4855 | 0.1137 | 230/78/4 | 34.311 | 6.722 | 108 | pass below setup margin |
| [47-repeat](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51566292108) | `6e8109b` | independent rebuild of 47-clock | 21.276 | 0.7159 | 0.1140 | 214/92/4 | 34.293 | 6.578 | 65 | pass |
| [48-bit12](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51575172746) | `7b8c414` | retap the last bit 12 endpoint using the adjacent buffer | 20.832 | -0.3853 | 0.1142 | 217/88/5 | 34.315 | 6.724 | 61 | setup failure |
| [48-usb](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51586496688) | `886e1f6` | add full-speed firmware and gate checks to 48-fifo | 20.832 | 0.4855 | 0.1137 | 230/78/4 | 34.311 | 6.722 | 87 | pass below setup margin |
| [48-fifo-link](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51612302152) | `77b32f4` | buffer the three remote loads of _35204_ | 20.832 | 0.7745 | 0.1136 | 222/88/5 | 34.314 | 6.724 | 84 | pass |

The bit 12 retap moved the worst paths to engine 0 instruction bit 13. Setup fell by 0.871 ns. Use 48-fifo for the USB tests and discard the retap.

## Protocol results

[Archived gate simulations](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51588657595)
passed all 25 checks at 40 MHz and all 14 supplemental checks at each of
47 and 48 MHz. The separate 48-usb build passed 32 gate tests, including
a full-speed control read, and passed precheck. Its netlist and LEF match
48-fifo byte for byte. GDS and SPEF match after timestamp normalization.
See [protocol clocks](protocol-clocks.md) for coverage and limitations.

The only reported 48-fifo endpoint below the setup target is engine 1
instruction bit 12 to `_46343_/D`. The gate `_35204_/Y` contributes
2.384 ns while driving three loads 698–709 µm away. The successful fifo-link candidate
places one buffer on this branch. A Tcl check selected exactly those three
loads in both 48-margin and 48-fifo placement files. The first build passed both margins and all physical checks.

## Reproducing the 48 MHz release

[The independent repeat](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51923059828)
of `77b32f4` matched [the first run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51612302152). Both passed 30 gate cases and 10 prechecks.
[The merged build](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51924651173)
at `85429ac` passed all 10 prechecks, 47 gate cases at 20.832 ns and 25 at
25 ns. The 48 MHz suite includes scheduled USB enumeration. The 40 MHz
suite covers Manchester and fixed Ethernet frames. The three builds have
identical netlists and LEFs. Their GDS and nominal SPEF files match after
excluding timestamps.

## First 50 MHz experiment

The 20 ns projection from 48-fifo-link puts 41 sampled endpoints below
+0.500 ns. All 18 from engine 0 bit 13 cross two loaded buffers. All
17 from engine 1 bit 0 use the same XOR. Five of six from engine 1 bit
12 share a 1.73 ns gate. [Trial aabcbf9](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51924106427)
uses three shorter noninverting paths and isolates two remote branches.
Both archived placement files passed the Tcl connection checks. At 50 MHz,
low-speed USB met its deadline at 250 clocks and missed at 251 as expected.
The 50 MHz candidate stays separate unless two builds meet both margins
and all required checks.

## 50 MHz routing results

[The first 20 ns route](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51924106427) reduced the sampled paths below +0.500 ns from 41 to 33. Seven missed setup, up from four in the projection. Three came from engine 0 bit 0 and four from bit 1. Worst setup was −0.4907 ns and hold was +0.1133 ns. The setup failure prevented precheck and gate testing.

The 48 and 50 MHz DEF files match through step 39. On the new route, capacitance on `_39026_/Y` increased from 0.0928 to 0.1836 pF and gate delay rose from 1.111 to 1.997 ns. This explains the new worst path. It does not isolate which single edit changed routing.

The next trial buffers the remote loads on `_39026_`, `_33390_` and `_35761_` (2.00, 1.73 and 1.19 ns respectively). It also connects two inputs directly to their upstream buffers. One is 11 µm away. The other sits beside a mux select already on the upstream net. Replay on both archived step 39 DEFs matched all five loads and traced each shortened branch through one noninverting buffer.

[The follow-up run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51934261516)
uses `dca0159` on `timing/50mhz-e0-loads`. Its RTL, formal and documentation checks passed.

Worst setup improved by 0.3744 ns to −0.1163 ns. Hold reached +0.1148 ns.
One endpoint failed setup, down from seven. Of the 23 sampled endpoints
below +0.500 ns, 13 share engine 0 bit 2 and nine share engine 1 bit 0.
One comes from engine 0 bit 1 at +0.4567 ns. Precheck and gate simulation
were skipped because of the setup failure.

The next trial takes `_24781_/B` directly from `_24239_`, bypassing three
noninverting buffers whose delays sum to 1.256 ns. The driver already
reaches a more distant mux. The second change buffers just the 632 µm
branch of `_35469_/Y`. Its 1.523 ns delay affects all nine engine 1 paths.
Both archived 50 MHz placements passed the connectivity and distance checks.
These changes cover 22 of 23 shortfalls. The remaining 43 ps deficit may
change with routing, so the new run must also check that endpoint.

[The bit 2 trial](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51941779305)
at `a3c3473` regressed to −0.5665 ns setup and +0.1147 ns hold.
Eight endpoints missed setup. All start at engine 0 bit 2. The new worst
path goes through `fanout1752`, `_24240_` and `_25042_/B1`, bypassing
the input we shortened. The root now drives six loads and 0.2457 pF,
up from four loads and 0.2220 pF. The two simultaneous edits do not
establish how much each contributed. Precheck and gate tests did not run.

Keep `dca0159` as the 50 MHz comparison point. It still needs 0.6163 ns
for the setup target. Compare both bit 2 branches and their load changes
before trying another route. The submission remains at 48 MHz.

## Comparing the two bit 2 branches

On run 51941779305, 23 of 38 sampled paths below +0.500 ns passed through
`_25042_/B1` on bit 2. The other 15 crossed `_24235_/B` on bit 7. The bit 2
path reached `_25042_/Y` at 8.24 ns, close to 8.19 ns on the previous route.
The endpoint changed because the remaining logic and routing also changed.
On 15 bit 2 paths the single-load NOR `_37717_` took 1.327 ns, up from
0.761 ns. Its load rose from 0.0298 to 0.0592 pF.

The shared-decode experiment keeps the previous changes and shortens
the two common input paths by two and three noninverting buffers. It
also changes the single-load NOR from drive 1 to drive 2 and checks every
connection. The three archived post-CTS DEFs passed the Tcl replay.
Deliberately changing the driver, distance limit or NOR load made it fail.
Both low-speed USB boundary tests passed at 20 ns. A fresh route must
measure any new loads on the upstream nets and check setup and hold.

[Run 51968541599](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51968541599)
reduced the sampled setup shortfalls from 38 to 14. One endpoint still failed,
at −0.0673 ns. Hold was +0.1134 ns. Routing DRC and LVS had zero errors.
Precheck and gate simulation were skipped after the setup failure.

## Three FIFO buffer trees

Of the 14 paths short of +0.500 ns, 11 cross five buffers between
`_24879_` and `_24882_`. Two cross a similar five-buffer chain between
`_25331_` and `_25334_`. The last path has +0.4421 ns slack and a
0.34 ns buffer between `_26787_` and `_27435_`. All three destinations
lie within 245 µm of their proposed sources. The connection checks passed
on all four 50 MHz post-CTS placements. This trial reconnects just the
three buffer inputs. The routed timing report must check for new critical
loads on the source branches.

[The first passing 50 MHz build](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51978007204)
at `eab8d16` measured +0.2168 ns setup and +0.1141 ns hold. All 10
prechecks, 30 baseline gate cases at 20 ns and 25 Manchester and Ethernet
cases at 25 ns passed. The 48 MHz USB enumeration test is clock-specific
and is outside that 30-case suite. The new layout and source are archived.
The setup margin still needs 0.2832 ns. Keep the 48 MHz submission.

Nine of the 11 sampled paths below +0.500 ns share fanout1392, with
0.460 ns cell delay. The remaining two share fanout1631, with only 20 µm
between its upstream driver and the target load. Bypass one noninverting
stage on each input and leave the other loads on their existing branches.
Both connection checks passed against the two most recent post-CTS DEFs.

## 27 December 2026 — 50 MHz load comparison

[The second layout](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51990062076)
at `d3e828a` passed CI with +0.1439 ns setup and +0.1125 ns hold.
All 10 prechecks, 30 baseline gate cases at 20 ns and 25 Manchester and
Ethernet cases at 25 ns passed. The source, layout and reports are archived.

Neither targeted input appears among the nine sampled paths below +0.500 ns.
Seven now pass through `_24980_` from E0 instruction bit 1 and two through
`_24246_` from bit 7. The count fell from 11 to nine, but worst setup fell
by 0.0729 ns. Keep `eab8d16` as the best 50 MHz result. These layouts differ,
so neither run establishes repeatability for the other.

The common driver `_25109_` appears on nine of 11 paths in the first layout
and seven of nine in the second. Only four paths in each reach `_25111_/C`.
Before another run, compare the loads on all branches of that driver and
check bit 7 separately. A shortcut to that one pin leaves most paths intact.
Keep the verified 48 MHz release unchanged.

All seven bit 1 paths share fanout564 before splitting between the AND3
and AND4 inputs. Drive that buffer from `_25109_` to skip two stages
(0.644 ns on the worst path) while keeping its loads together. For both
bit 7 paths, drive `_24248_` from `_24231_` across 169 µm. The five
intervening buffers remain available to their other loads. Both archived
50 MHz post-CTS layouts passed the full Tcl connectivity replay. Check
the new source loads and all paths after routing.

[The shared branch run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52004270127)
at `85ccc7a` reached +0.1996 ns setup and +0.1129 ns hold. The bit 7 paths
cleared the target. Seven paths still need extra margin, all from E0 bit 1.
The worst now passes through `_24831_/B`, while another goes to `_24223_/A`.
Their common buffer fanout1755 drives eight loads and 0.239 pF. It takes
0.6255 ns on the worst path with a 0.7604 ns output transition.

Change only this buffer from drive 2 to 16. The upstream drive 16 buffer
takes 0.143 ns at 0.178 pF on this path. Check whether the stronger driver
saves 0.3004 ns after accounting for its input capacitance and placement.
The script checks the source and all eight loads, then compares the pin map
before and after resizing. It passed replay on three post-CTS layouts.

The shared branch run passed all 10 prechecks, 30 baseline gate tests and
25 Manchester and Ethernet cases. The archive contains all three reports.

[The stronger bit 1 driver](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52016550067)
at `bf4e9e9` cleared the seven bit 1 misses. Setup failed at −0.0133 ns,
with +0.1137 ns hold. All three paths below +0.500 ns now start at E0 bit 2.
The gate and precheck jobs were skipped.

The three paths share fanout1752 (0.500 ns) and fanout1388 (0.519 ns).
Apply the same checked drive change to fanout1752. Connect only the OR
input `_24833_/B` directly to `_24832_` across 50 µm to avoid the second
delay. The source and load checks passed on all four recent placements.
Check whether the new source loads affect other branches after routing.

[The bit 2 change](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52023321244)
at `5ca8008` reached +0.47136 ns setup and +0.1146 ns hold. One of 1,000
paths still misses the margin, E1 bit 1 to `_47075_/D`. The next path has
+0.60505 ns. The limiting path goes from `_26994_` through fanout1542,
`_26995_` and fanout1353 to `_27019_`. Those three buffers take 1.218 ns.
The endpoints are 38 µm apart. Reconnect only the destination buffer input.
All five recent post-CTS placements passed replay.

The [two clocked programs](../../docs/clocked-pins.md) passed RTL at 20 and
20.832 ns before this trial. An earlier APA102 loop reused the decremented
X register and stalled after 96 clocks. A separate Y counter fixed the
128-clock transfer. Neither program changes the hardware inputs to synthesis.

The bit 2 layout passed 30 baseline gate cases, 25 Manchester and Ethernet
cases and 10 prechecks. Its source, physical outputs and reports are archived.

[The engine 1 shortcut](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52034418635)
at `faa23a8` cleared that path. Setup fell to +0.37231 ns with +0.1140 ns
hold. Only E0 bit 1 to `_46759_/D` misses the target. The next path
has +0.66937 ns. Keep `5ca8008` as the fallback.

The final NOR input `_25337_/A` lies 28 µm from `_25298_`, but traverses
fanout770, `_25330_` and fanout704 (1.132 ns combined cell delay).
Move just this one input to the nearby buffer. All six recent post-CTS
layouts passed the buffer polarity, load and distance checks.

The engine 1 layout and the subsequent NOR layout each passed 30 baseline
gate tests at 50 MHz, 25 Manchester and Ethernet checks at 40 MHz and 10
prechecks. The NOR layout cleared the margin on all 1,000 sampled setup
paths. The worst path now starts at E1 bit 12. The next step was to repeat
the exact commit, preserving the first layout for independent protocol tests.

[The independent repeat](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52047971659)
used the same commit, `38378f8`, and passed all 30 baseline gate cases,
25 Manchester and Ethernet cases and 10 prechecks. Both runs measured
+0.618767 ns setup and +0.114219 ns hold. Netlists and LEFs were identical.
Only timestamps differed in the GDS, nominal SPEF and three SDF files.
This comparison checks repeatability. The simulations used functional
models without SDF annotation. Keep the electrical warnings visible.

### Delayed replay after 50 MHz signoff

Direct annotation of the release SDF crashed Icarus on the interconnect
section. A cell-only trial also exposed unsupported SRAM instance names and
timing checks. The [adapter](../sdf/README.md) keeps cell annotation and
models individual wire and SRAM output delays in a scratch netlist.
Local tests passed at both corners, eight per corner. The measured first
clock-buffer rising edge moved from 206 ps to 440 ps between corners.
These are delay simulations of the release, with no new GDS run.

## 28 December 2026 — electrical checks on the frozen route

OpenSTA reproduced +0.618767 ns slow setup and +0.114219 ns fast hold
using the archived release extraction. The largest absolute transition
and the worst ratio to the limit occurred on different nets.

* Doubling the six engine 1 SRAM address mux drives reduced the A_ADDR[2]
  transition from 1.339517 to 0.699026 ns. All six still exceeded 0.595200 ns.
  Slow counts stayed at 96 slew and four capacitance violations.
* Also changing the NOR4 at `_30729_` from drive 1 to 2 removed the three
  slew reports on `_00461_`. Slow counts fell to 93 and four. Both
  projected slacks stayed unchanged.

[The script](host-electrical.tcl) checks the release netlist digest.
Set PEX_FINAL to the extracted final directory, CORNER to slow or fast
and CELL_LIB to that corner's standard-cell Liberty. From the repository
root run `sta -no_init -exit tools/timing/host-electrical.tcl`.

Both experiments retained the original wire parasitics. They provide
no new routing, antenna, DRC or precheck evidence. Hold has only 14 ps
above the project floor. Keep the released geometry. Revisit output
buffer placement and the SRAM load model before another hardening run.

## Verification on the frozen release, 28 December

The [challenge log](../../docs/frozen-challenges.md) uses the unchanged
50 MHz netlist at 20 ns, 20.832 ns for USB and 25 ns for Ethernet.
No physical experiment or new slack measurement was needed. A qualifier
request exposed a missing STALL constant in the USB adapter. Joybus
needed time after the FIFO write for the peer monitor to arm. Both
changes were confined to software and firmware. The first gate comparison passed but its Ethernet assertion allowed
only 38 clocks where 384 were needed. Commit 5f86ac3 lengthened the
interpacket gap from 43 to 412 clocks and raised the check to 384.
The original run still covers the other six tests
independently of that timing correction.

## Version 1.8 firmware

[Run 52335236672](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52335236672) passed 26 cases per mode. The earlier comparison would have rejected a uniform one-clock ADB offset. The final checker records that offset and requires exact intervals.

The [follow-up](../../docs/after-v17.md) reuses the netlist from c6dc64e.
At 40 MHz, fixed ARP and echo replies now repeat with no host refill.
At 48 MHz, a four-byte USB response survives two missing ACKs.
At 50 MHz the first ADB setup drove a low pulse before attention.
Running to the blocking pull before pad assignment removed the extra
edge on RTL and gates. This exposed a startup error invisible to a decoder
that starts after loading. The new tests therefore watch ownership changes.
No routing, STA or electrical figures changed.

## 29 December 2026 — larger margins at 50 MHz

The experimental target is strictly above 1 ns setup and 0.5 ns hold on
the same extracted build. The v1.9 layout stays frozen. Replaying the
38378f8 netlist with its own SDC and nominal SPEF reproduced +0.618767 ns
slow setup and +0.114219 ns fast hold. With one path per endpoint pin
and 10,000 paths per group, OpenSTA reported 19 of 1,873 slow maximum
checks below 1 ns and 1,752 of 1,873 fast minimum checks below 0.5 ns.
Fourteen of the 19 setup destinations also missed the hold goal. Padding
every register input would directly delay the long paths.

Trial M1 keeps the original repair and the topology checks. It reuses
the drive changes and three branch edits from ddbebaa, whose extracted
wires under the 20 ns release SDC gave +0.830118/+0.113970 ns. A second
multi-corner post-CTS pass then requests 1.10 ns setup and 0.56 ns hold
before global routing. The extra 100 ps and 60 ps are provisional
allowances for routing. Setup violations remain disallowed during hold
repair. Check the actual inserted buffer count, congestion and extracted
paths before making another change. No change to RTL, timing exceptions,
clock uncertainty, period, tool versions or electrical limits.

### M1 stopped after extraction

[Run 52503559482](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52503559482)
at `a3cf9db` reached +0.5885 ns hold but failed setup at −1.3536 ns
with −39.0032 ns setup TNS. Of the 1,000 reported internal paths,
102 missed setup. Of those, 92 started at engine 1 instruction bit 3
and crossed `hold5757`. The worst ended at engine 1 SRAM address bit 4.
The timing summary identifies a shared branch but cannot isolate how
much of the loss came from the delay cell versus the new routing.

| Corner | Fanout, release → M1 | Slew | Capacitance |
|---|---:|---:|---:|
| Slow | 222 → 204 | 96 → 72 | 4 → 5 |
| Typical | 222 → 204 | 9 → 6 | 4 → 6 |
| Fast | 222 → 204 | 8 → 2 | 4 → 6 |

Utilization rose from 34.33% to 40.61%. Routing DRC, antenna and LVS
counts were zero. The setup failure skipped precheck and gate tests.
The increase from four to six capacitance violations at two corners
and the setup loss rule out repeating this broad repair. Keep v1.9.

### M2 — prioritize setup at 20 ns

The slow-corner sum fell from 322 to 281 reports in M1. Typical fell
from 235 to 216 and fast from 234 to 212. The increase in capacitance
reports warrants pin review alongside those reductions. Count reports
within a corner, since several may describe the same net.

Prefer setup above 1 ns with hold at least +0.100 ns. Return to the
release's original hold repair. Replay the ddbebaa netlist and its SPEF
with the 20 ns release SDC. For each slow maximum path, try stronger
versions of the same cells one at a time, undo each trial and check the
original slack before keeping the best improvement. Eight buffers took
the projection from +0.830118 to +1.102823 ns. Fast hold stayed at
+0.113970 ns. Slow slew and capacitance counts stayed at 81 and four
in this model. Routing can change all these values. Keep M1's extra
hold pass out of this trial so we can measure the setup changes alone.

### M1 shared delay sensitivity

The second repair inserted 4,662 delay buffers. On the slow worst
path, `hold5757` drives the B1 input of `_27892_` and `hold5758` follows
that gate. There are three more delay cells downstream on the path to
engine 1 SRAM address bit 4. We tested a noninverting `buf_2` in place
of each shared delay, retaining M1 wire parasitics.

| Model | Worst setup through hold5757 | Global setup | Setup TNS | Fast hold through hold5757 | Global hold |
|---|---:|---:|---:|---:|---:|
| Original | −1.353641 | −1.353641 | −39.003 | +1.384850 | +0.588522 |
| Change hold5757 | −0.827470 | −1.285621 | −13.187 | +1.191141 | +0.588522 |
| Change both | −0.300020 | −1.285621 | −9.473 | +0.996748 | +0.588522 |

All times are ns. After the first change, the engine 0 path to
`_46887_/D` limits setup. To reproduce the table, point PEX_FINAL at
M1's extracted final directory, set CORNER to slow then fast, and
set CELL_LIB to the corresponding standard cell Liberty file.
Run `sta -no_init -exit tools/timing/m1-hold.tcl` from the project root.

A wider screen considered 373 delay cells on paths below +1.05 ns
in the first 1,000 reported slow paths. In descending order of path
count, keep a smaller buffer only if fast hold stays above +0.58850 ns.
The 293 accepted substitutions still left −0.239105 ns setup.
Allowing +0.505 ns hold accepted 314 changes with the same setup miss.
These estimates do not justify a new route on M1.

### M2 result and M3 hypothesis

[M2](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52524977763)
at `d60c713` routed with +0.0634 ns setup and +0.1127 ns hold. The
setup projection missed by over 1 ns. Electrical counts were 219/88/7
slow, 219/14/7 typical and 219/9/7 fast (314, 240 and 235 reports).
DRC, LVS and antenna counts were zero. The previous 20 ns reference
[d8692d3](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52126108801)
achieved +0.830116/+0.113970 ns but had one Metal3 antenna violation.
Neither supersedes v1.9.

The eight worst paths start at E1 instruction bit 2. On the worst,
the signal reaches `_26974_/X` at 6.740235 ns and passes fanout1698,
`_26986_` and fanout1543 before reaching `_27460_/B` at 8.284300 ns.
The adjacent NOR input `_27463_/B` already receives the same bit via
one buffer. The two cells are 5.70 µm apart before legalization.
The archived reference with M2 cell sizes estimates 0.244 ns from the
root to the nearer buffer output versus 1.455 ns to fanout1543.
Those estimates justify testing one connection. They do not predict
the new routed slack. M3 checks adjacency, noninverting ancestry,
fanout and distance before moving only the OR input to the NOR's net.

### M3 result at 50 MHz

[Run 52544740191](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52544740191)
at 3d54f42 passed hardening, timing, precheck and functional gate tests.
The single E1 bit 2 connection change on top of M2 moved the two worst
paths to E0 instruction bit 1. They end at `_46224_/D` and `_46192_/D`
with +0.82400 and +0.83842 ns setup. The next path has +1.05270 ns.
Worst hold was +0.1142 ns. Setup and hold TNS, DRC, LVS and antenna
counts were zero.

| Corner | Fanout | Slew | Capacitance | Total |
|---|---:|---:|---:|---:|
| Slow | 225 | 92 | 3 | 320 |
| Typical | 225 | 10 | 3 | 238 |
| Fast | 225 | 8 | 3 | 236 |

Compared with the frozen release, slow fanout rose by three, slew fell
by four and capacitance fell by one. The total fell from 322 to 320.
M3 gained about 0.205 ns of setup with similar hold. The first run was 0.176 ns short of 1 ns setup and below the secondary 0.5 ns hold
goal. Before another change, inspect the shared portion of the two E0
paths against extracted delays and check the shortest paths through any
proposed edit. The v1.9 archive remains unchanged.

## 30 December 2026 · M4 slew screen

The [OpenSTA screen](m4-screen.tcl) uses M3's extracted wires and the
original corner libraries. Set PEX_FINAL to the extracted final folder,
CORNER to slow, typ or fast, and CELL_LIB to its standard cell library.
Run `sta -no_init -exit tools/timing/m4-screen.tcl` from the project root.

| Cumulative driver changes | Slow slew | Typical slew | Fast slew |
|---|---:|---:|---:|
| M3 | 92 | 10 | 8 |
| 16 NOR gates | 42 | 10 | 8 |
| Two enable buffers | 40 | 9 | 7 |
| Seven address selectors | 37 | 4 | 1 |

Each step retained +0.824000 ns slow setup, +0.114207 ns fast hold
and three capacitance warnings per corner. The local placement replay
on the M3 step 39 database passed all pin maps and legal placement.
The screen keeps existing wires, so another route is needed to measure
the real result, including antenna loads, fanout and coupling changes.
No SRAM limits, clocks, tools or RTL changed.

### M4 and M5 at 50 MHz

[M4](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52622496461) gained 131 ps of setup over M3. Hold fell by 8 ps to +0.106630 ns. The slow corner went from 320 to 256 warnings. Slew improved from 92 to 41, but capacitance rose from three to eight. An [independent repeat](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52655181354) checks the same commit.

M5 tests five drive changes. Four stronger output registers cover four overloaded nets. A stronger NOR on the E0 instruction bit 7 path targets setup. Run tools/timing/m5-screen.tcl with PEX_FINAL set to the extracted M4 final directory, CORNER set to slow, typ or fast and CELL_LIB pointing at the corresponding standard cell library. The fixed M4 parasitics predict +1.038783 ns setup and +0.106630 ns hold. A further buffer change left both limits unchanged, so we dropped it. The placement replay passed legalization. Only a fresh route can establish the new loads and margins.

### Why M5 stays off the submission

The M4 repeat matched the first netlist, LEF, timestamp-normalized geometry and parasitics, 24 timing metrics and [slow pin report](m4-electrical.tsv). The final metrics give +0.954945 ns setup. Local OpenSTA replay gave +0.954943 ns.

[M5](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52655869510) cleared the 1 ns setup target with +1.035691 ns setup and +0.114132 ns hold. TNS was zero. Its [254 slow warnings](m5-electrical.tsv) span 237 nets. All four output overloads disappeared. The remaining four capacitance warnings are SRAM outputs. The [85 replay cases](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52669621887) and [20 transaction records](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52669617326) passed. All 20 records matched M3 gates and RTL byte for byte.

The green workflow hid one antenna violation. In step 49 the summary shows a partial ratio of 196.62, but the detailed report gives a cumulative Metal3 ratio of 221.21 against 200 on net `_17390_` at `_39450_/A1`. Step 45 had reported no violations before detailed routing. M6 adds one antenna diode beside that input after checking all four original connections. A local placement replay on the M5 checkpoint passed with the diode 3.84 µm from the input cell origin. Check the detailed antenna report again after routing. Keep M3 in the submission.

### M6 protects the Metal3 input at 50 MHz

The [second M5 build](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52669521723) reproduced the antenna violation. Both builds matched on netlist, LEF, normalized GDS and SPEF, 24 timing metrics and the slow pin report. Neither qualifies as a clean layout.

[M6](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52675487342) added one diode to the original four pins of `_17390_`. The final DEF places it 3.84 µm from the sink cell origin. The last antenna check reports zero nets and pins. Routing DRC, LVS and TNS are zero. All ten prechecks, 30 baseline gate tests and 25 Ethernet cases passed. The [slow report](m6-electrical.tsv) has 257 warnings, 63 fewer than M3. Capacitance increased from three pins to five. Four are SRAM outputs. The other is `_46875_/Q` at 0.300154 pF against 0.300000 pF. Include it even though rounding to three decimals hides the excess.

| Corner | Setup ns | Hold ns | Fanout | Slew | Capacitance |
|---|---:|---:|---:|---:|---:|
| Slow | 1.155103 | 0.622223 | 211 | 41 | 5 |
| Typical | 8.269605 | 0.296438 | 211 | 4 | 5 |
| Fast | 12.369444 | 0.113862 | 211 | 0 | 5 |

Use `python3 tools/timing/check_route.py GDS_logs.zip` to check the final antenna report, physical metrics and timing margins. It rejects both M5 archives. The [independent M6 run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52684221896) uses the same 20 ns constraint. No frequency increase or submission change is part of this experiment.

### M6 repeat and firmware checks

[Run 52684221896](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52684221896) rebuilt `f92f4a9` at 50 MHz. Both runs passed 10 prechecks, 30 gate tests at 50 MHz and 25 Ethernet tests at 40 MHz. The checker found zero antenna violations in both final reports. The two netlists and LEFs match byte for byte. The GDS geometry and nominal SPEF match after removing timestamps. The slow pin lists and 24 timing metrics match. The netlist SHA-256 is `cb1cc08f6e3eea19776fefc9f4e8cac2dcb7cbbaf07eac174b615df17ef40897`.

The [protocol replay](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52686138154) passed 85 cases, including five full-speed USB cases at 48 MHz and 15 sigrok cases. The [extended M6 run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52686133565) matched its 53 records against SRAM RTL. Those same 53 records also matched [M3](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52685734390). These are functional simulations. The suites overlap.

M6 exceeds the 1 ns setup target by 155 ps. Its hold slack exceeds the 100 ps floor by 13.862 ps and falls short of the 500 ps stretch goal by 386.138 ps. [Main revision b9ff933](https://github.com/shadow30812/tt-pex-jsc/commit/b9ff933e31ad3b6092e960d8f0e57d36e7bbfa98) promotes M6. The previous M3 submission is archived separately.

The independent [H1 hold trial](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52699908234) added 44 capture buffers. It raised fast hold to +0.145415 ns but cut slow setup to +0.603508 ns. Slow electrical warnings rose to 262. The setup floor for these experiments is 1 ns. H1 stops here and stays off main.

## 1 January 2027 · N1 rejected

[Run 53115380447](https://github.com/shadow30812/tt-pex-jsc/actions/runs/53115380447)
failed slow setup. No repeat. The GDS log archive matched the GitHub
digest. Detailed antenna, DRC and LVS counts were zero. Precheck and gate
jobs were skipped. The other four workflows passed.

| Corner | Setup ns | Hold ns | Fanout | Slew | Cap | Total | M6 total |
|---|---:|---:|---:|---:|---:|---:|---:|
| Slow | −5.288794 | 0.575228 | 228 | 98 | 0 | 326 | 257 |
| Typical | 4.315657 | 0.287824 | 228 | 8 | 0 | 236 | 220 |
| Fast | 9.893429 | 0.102137 | 228 | 0 | 0 | 228 | 216 |

Slow setup TNS was −475.218 ns. The first failing path runs from E0
A_DOUT[0] through pex_sram_buf_15 to _47568_. The buffer added 0.224 ns
on that path. Several implementation changes were combined, so the
timing loss cannot be attributed to the buffer alone. The placement
selected 27 buffers. Only the two A_REN transitions exceeded SRAM tables
at 0.804212 and 0.768402 ns against 0.595200 ns. All SRAM output loads
were in range. The slow warning total rose by 69 and hold was only
0.002137 ns above the floor. Stop this physical trial. Any future study
should separate the RTL and placement changes and rederive the critical
paths before another route. Preserve M6 and its SPI guard.
