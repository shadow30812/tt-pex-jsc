# Glossary
<!-- summary: Every term and abbreviation used in these pages, in alphabetical order, with a one-line definition and the chapter that explains it. -->

Each entry ends with the chapter where the term is explained in full.

| Term | Meaning | Ch. |
|---|---|---|
| **ACK / NACK** | In I2C, the receiver pulls SDA low on the ninth clock to acknowledge a byte; SDA left high is a NACK | 14 |
| **Antenna effect** | Charge collected by long wires during etching damaging a transistor gate; fixed with diodes | 7 |
| **anyconst / anyseq** | Formal free values chosen once / every cycle; used to track one arbitrary data word | 13 |
| **Artifact** | Files saved from a CI job for download | 16 |
| **ASIC** | Application-specific integrated circuit: a chip made for one design | 1 |
| **Assertion** | A property that must always hold (`assert`) | 13 |
| **Autopull / autopush** | A PEX engine refills its OSR from the TX FIFO, or empties its ISR to the RX FIFO, automatically at a bit threshold | 9 |
| **Baud** | Symbols per second; equals bits per second for two-level signals | 14 |
| **BFM** | Bus functional model: testbench code that speaks a protocol | 10 |
| **Bit stuffing** | Inserting a 0 after a run of 1s so the line keeps transitioning | 15 |
| **Black box** | A module declared with ports only, so synthesis does not build it (macros) | 8 |
| **Blocking (instruction)** | An instruction that waits for a condition; the PC holds until it is met | 9 |
| **BMC** | Bounded model checking: formal search for a failure within k cycles of reset | 13 |
| **Bring-up** | Getting a new chip working, one thing at a time | 17 |
| **Buffer** | A cell that repeats a signal to drive more load or a long wire | 1, 4 |
| **CDC** | Clock domain crossing: a signal passing between unrelated clocks | 5 |
| **CI** | Continuous integration: automatic build and test on every push | 16 |
| **Clock enable** | A one-cycle pulse that lets flops on the main clock update at a slower rate | 3 |
| **Clock gating** | Switching a clock off to save power; needs special cells | 3 |
| **Clock-to-Q (clock-to-out)** | Delay from a clock edge to a flop's (or macro's) output changing | 1, 4 |
| **Clock stretching** | An I2C target holding SCL low to make the controller wait | 14 |
| **CMOS** | Logic built from complementary pMOS pull-up and nMOS pull-down networks | 1 |
| **cocotb** | Python framework for writing HDL testbenches as coroutines | 11 |
| **Congestion** | More wires wanted through an area than it has routing tracks | 6 |
| **Constrained random** | Random stimulus limited to legal, interesting values | 10 |
| **Corner (PVT)** | A combination of process, voltage and temperature at which timing is analysed | 4 |
| **Counterexample** | The input sequence a formal tool returns when a property fails | 13 |
| **Cover** | A formal statement asking for a trace where something happens; shows it is reachable | 13 |
| **Coverage** | How much of the design (lines, branches, toggles) the tests exercised | 12 |
| **CPOL / CPHA** | SPI clock idle level and sampling edge; together the SPI mode | 14 |
| **CRC** | Cyclic redundancy check: polynomial-division checksum, computed by an LFSR | 15 |
| **CTS** | Clock tree synthesis: building the buffered clock network | 6 |
| **Decap** | Filler cell with a capacitor between VDD and VSS | 6 |
| **DEF** | Design exchange format: placement and routing of a design | 7 |
| **Delta cycle** | A round of process evaluation at one simulated time | 11 |
| **Density (target)** | How tightly global placement may pack cells locally | 6 |
| **Design rules** | The foundry's geometric constraints on layout shapes | 1, 7 |
| **Die** | One chip cut from a wafer | 1 |
| **Differential pair** | Two wires carrying a signal and its inverse | 15 |
| **Directed test** | A test with hand-chosen stimulus for a specific case | 10 |
| **DRC** | Design rule check: does every shape obey the rules | 7 |
| **DUT** | Design under test | 10 |
| **Edge detection** | Comparing a synchronised signal with its previous value to get one-cycle edge pulses | 5 |
| **Engine** | One of PEX's two small protocol processors | 9 |
| **EOP** | End of packet; in USB, SE0 for two bits then J | 15 |
| **Event-driven simulator** | Simulator that processes value changes from a time-ordered queue (Icarus) | 11 |
| **Fanout** | The number of inputs a signal drives | 1, 4 |
| **FIFO** | First-in first-out queue | 3 |
| **Filler cell** | Empty cell that keeps row layers continuous | 6 |
| **Floorplan** | Die size, core area, rows and macro positions | 6 |
| **fmax** | The highest clock frequency at which every path meets setup | 4 |
| **Formal verification** | Proving properties for all inputs mathematically | 13 |
| **Foundry** | The factory that makes chips (IHP for PEX) | 2 |
| **FPGA** | A chip of configurable logic loaded with a bitstream | 1 |
| **Framing error** | A UART frame whose stop bit is not high | 14 |
| **FST / VCD** | Waveform dump file formats (compressed / text) | 11 |
| **FWFT** | First-word fall-through: a FIFO whose output shows the oldest word without a read request | 3 |
| **Gate-level simulation (GLS)** | Simulating the synthesised netlist with cell models | 7, 11 |
| **GDS (GDSII)** | The layout file format masks are made from | 7 |
| **Glitch filter** | Accepts an input change only after it is stable for L cycles | 5 |
| **Global / detailed placement** | Rough wirelength-driven spreading / legal snapping to rows | 6 |
| **Global / detailed routing** | Planning nets through a coarse grid / drawing exact wires and vias | 6 |
| **Golden model** | An independent reference implementation used as the answer key | 9, 10 |
| **Hardening** | Tiny Tapeout's word for running the RTL-to-GDS flow | 6 |
| **Hold time / hold violation** | Data must stay stable after the clock edge; a too-fast path breaks it at any clock speed | 4 |
| **Host** | The microcontroller that configures PEX over SPI (the demo board's RP2350) | 2, 9 |
| **I2C** | Two-wire open-drain bus with addressing and ACKs | 14 |
| **IHP** | The German research foundry that makes SG13CMOS5L | 1, 2 |
| **Invariant** | An assertion that describes reachable states, needed for k-induction | 13 |
| **IR drop** | Voltage lost along the power grid's resistance | 7 |
| **ISA** | Instruction set architecture: the hardware/software contract | 9 |
| **ISS** | Instruction-set simulator | 9 |
| **J / K / SE0** | USB line states of the D+/D− pair | 15 |
| **Jitter** | Variation of an edge's timing from its ideal position | 3, 9 |
| **k-induction** | Formal proof for all time: base case by BMC, plus an inductive step | 13 |
| **Latch** | Level-sensitive storage; inferred by incomplete combinational code | 3 |
| **Latch-up** | A parasitic short between supplies; prevented by tap cells | 6 |
| **LEF** | Library exchange format: abstract outline and pins of a cell or macro | 7, 8 |
| **LFSR** | Linear-feedback shift register; computes CRCs | 15 |
| **Liberty (.lib)** | Cell timing and power tables per corner | 4, 7 |
| **LibreLane** | The open-source RTL-to-GDS flow Tiny Tapeout uses | 6 |
| **Line code** | Mapping of bits to line levels (NRZ, NRZI, Manchester) | 15 |
| **Lint** | Static check of RTL for suspicious code | 3 |
| **Lockstep** | Running RTL and model together and comparing every cycle | 10 |
| **LVS** | Layout versus schematic: does the layout implement the netlist | 7 |
| **Macro** | A pre-made layout block placed as a unit (SRAM) | 8 |
| **Manchester** | Line code with a transition in the middle of every bit | 15 |
| **Mask** | A plate that defines one manufacturing layer's pattern | 1 |
| **Metastability** | A flop stuck between 0 and 1 after a badly timed input change | 5 |
| **Moore / Mealy** | FSMs whose outputs depend on state only / on state and inputs | 3 |
| **MOSFET (nMOS, pMOS)** | The transistor used as a switch in digital logic | 1 |
| **MPW / shuttle** | Multi-project wafer: many designs sharing one mask set | 2 |
| **MTBF** | Mean time between failures, here of a synchroniser | 5 |
| **Mutation testing** | Deliberately breaking the design to check the tests notice | 12 |
| **Netlist** | A list of cells and their connections | 3, 6 |
| **NRZ / NRZI** | Level = bit / transition = 0 line codes | 15 |
| **Open drain** | An output that only pulls low; a pull-up resistor provides the high | 14 |
| **Overflow** | Global routing demand beyond a tile's track capacity | 6 |
| **Parasitics / extraction (SPEF)** | Wire resistance and capacitance computed from layout | 6, 7 |
| **PDK** | Process design kit: rules, models, cell libraries for a process | 1 |
| **PDN** | Power distribution network: stripes and rails delivering VDD and VSS | 6 |
| **PIO** | The RP2040's programmable I/O state machines; PEX's model | 9 |
| **Pin owner** | In PEX, who drives a pin: nobody, host GPIO, or an engine | 9 |
| **Precheck** | Tiny Tapeout's checks on a submitted layout | 7 |
| **Property** | A formal statement about behaviour over time | 13 |
| **Push-pull** | An output that actively drives both levels | 14 |
| **Regression** | The full test set, re-run after every change | 10 |
| **Reset synchroniser** | Asynchronous assert, synchronous release of reset | 5 |
| **Retire** | When a PEX instruction completes and its effects happen | 9 |
| **RTL** | Register-transfer level description of hardware | 3 |
| **SAT / SMT solver** | Program that finds inputs satisfying a formula, or proves none exist | 13 |
| **Scoreboard** | Store of expected results compared with actual results | 10 |
| **SDC** | Synopsys design constraints: clocks and I/O timing | 7 |
| **SDF** | Standard delay format: delays for timing simulation | 7 |
| **Seed** | The starting value of a random generator; makes random tests reproducible | 10 |
| **Setup time / setup violation** | Data must arrive before the clock edge; a too-slow path breaks it | 4 |
| **Side-set** | Pin bits in every PEX instruction, applied as it issues | 9 |
| **Signoff** | The final checks before tape-out | 7 |
| **Skew** | Difference in clock arrival between flops | 4 |
| **Slack (WNS, TNS)** | Timing margin; worst / total negative slack | 4 |
| **Slew** | A signal's transition time | 1, 4 |
| **SPI** | Four-wire synchronous full-duplex bus | 14 |
| **SRAM** | Static RAM: dense 6-transistor bit cells in an array | 8 |
| **STA** | Static timing analysis: checking every path's delay from tables | 4 |
| **Standard cell** | A pre-designed gate or flop of fixed height that tools place in rows | 1 |
| **Synchroniser** | Two flops in a row that let an asynchronous input settle | 5 |
| **Synthesis** | Turning RTL into a netlist of cells | 3, 6 |
| **Tap cell / end cap** | Cells that tie wells to supplies / finish rows | 6 |
| **Tape-out** | Sending the final layout to the foundry | 2 |
| **Testbench** | Code around the DUT that drives and checks it | 10 |
| **Tick** | A cycle on which a PEX engine's divider fires and the engine acts | 3, 9 |
| **Tile** | Tiny Tapeout's unit of area | 2 |
| **Tiny Tapeout (TT)** | Shared shuttle putting hundreds of small designs on one die | 2 |
| **Trap** | A PEX engine halting on an undefined instruction | 9 |
| **UART** | Asynchronous serial link with start and stop bits | 14 |
| **USB low speed** | 1.5 Mbit/s differential USB with NRZI, stuffing and CRC | 15 |
| **Utilisation** | Logic cell area ÷ core area | 1, 6 |
| **uv** | Python package and environment manager | 16 |
| **VDD / VSS** | Supply and ground | 1 |
| **Via** | A vertical connection between metal layers | 1 |
| **Wafer** | The round silicon disc many dies are made on | 1 |
| **Worktree** | A second checkout of a git repository in another folder | 16 |
| **WS2812** | Chainable RGB LED with a pulse-width coded one-wire input | 14 |
| **X / Z** | Unknown / high-impedance values in 4-state simulation | 11 |
