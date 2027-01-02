# Pulse-width to pulse-distance translation

One 41-word program runs continuously on engine 0 of the [live Acorn
image](../live/README.md). After the Pi loads the program over UART,
the only input needed for each transaction is the waveform on GPIO3.
The Pi reads status after each observation window. It never writes
payloads over UART or resets the engine between frames.

* GPIO3 (J5, G1) carries a byte and its complement, most significant bit
  first. A 7 ms cell starts low for 1 ms for one or 4 ms for zero.
* GPIO4 (H5, G0) carries the byte least significant bit first. A 4 ms
  low and 2 ms high precede eight 1 ms low marks. Each high space lasts
  1 ms for zero or 3 ms for one. A final 1 ms low terminates the frame.
* A flipped final complement bit and a missing second byte each require
  silence. The next request replays the same command with a correct
  complement. The probe allows 65 ms of idle after each request.

The firmware samples each bit once and times out between pulses. It
assumes a scheduled sender that waits through the response. A paired
bit error can preserve the complement. This is a custom digital test,
without a standards compliance claim. Input timestamps record when
the Pi returned from each GPIO write. Only the response uses kernel
edge timestamps. Neither is an independent analyzer capture.

Run from the repository root. The PEX cycle model uses the same image
words and scales the divider from 5000 to 2 and the 14 ms timeout
from 700000 to 280 clocks. The default sequence matches the Pi probe.
The longer run exercises every byte with both faults and a valid frame.

```sh
PYTHONPATH=sw python3 fpga/translate/build.py | diff - fpga/translate/images.json
PYTHONPATH=sw python3 fpga/translate/local.py
PYTHONPATH=sw python3 fpga/translate/local.py --all
python3 fpga/translate/check.py path/to/results.jsonl
```

## Physical runs on Sycamore, 2 January 2027 UTC

Each session sent the same ten requests plus eight bytes from the frozen
Pebble packet manifest digest. The receiver and translator ran uninterrupted
within a session. All four sessions used the same previously built FPGA
image and ended with GPIO released and the lab PCI device restored.
The [raw logs](evidence) retain failures. Run `python3 fpga/translate/replay.py`
and `python3 fpga/translate/slow.py` to check the historical outcomes.

| Pi scheduling | Within all limits | Expected output or silence |
|---|---:|---:|
| Busy wait | 15/18 | 17/18 |
| Sleep between edges | 14/18 | 18/18 |
| Absolute cell deadlines | 14/18 | 18/18 |
| Absolute deadlines, 5× durations | 17/18 | 18/18 |

Ten requests are the original model fixture. The extra eight use digest
prefix 29826dad0d9503ba. All strict failures occurred on sender timing.
In the first run 29 hex received no reply after an intended 1 ms low
lasted about 3.014 ms. At the slower setting the divider and timer
prescaler scale by five with identical instruction words. A low for 95 hex
lasted 22.90 ms against the allowed 19–22.5 ms, although the decoded
reply was correct. The Pi cannot guarantee a compliant stimulus.
The repeated inputs do not constitute 72 independent trials.
