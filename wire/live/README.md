# Live wire lab

From the repository root run `python3 wire/live/server.py` and open the
printed loopback URL. Stop with Ctrl+C. Python standard library and the
repository sources suffice. Run `python3 -m unittest wire.live.test_live`
for the HTTP and model checks.

Edit the [wire declaration](../language.md), then compile and simulate.
Try BUSY once with retry set to 1 and then 0. Expand pin transitions to
inspect command and reply bits in transmission order. Data and selector
inputs are decimal. Each request starts a fresh Python cycle model.
The final SELECT fall marks the end of peripheral activity. The compiler's
delivery bound covers the handoff to the I²C engine as well. These are
simulation results only.
