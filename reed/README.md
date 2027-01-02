# Reedlink

[Specification](packet/spec.md) · [contract](packet/README.md) · [first hand-in](reed.pex)

One length word followed by up to three payload words fills at most four
FIFO slots. The peer grants or denies the request during one arbitration
pulse. On denial E0 drains the input and reports zero. On grant it inserts
7D before original 7D or 7E bytes. The three-byte test 7D 7D 7E expands
to six bytes. It took 561 model samples through HALT, the longest observed
in this set. Each invocation starts from reset. This tests a grant input,
not distributed multi-master contention.

The independent checker decodes the pad trace and verifies every phase.
The model checks FIFO ordering and HALT timing. HDL compares pads aligned
at FRAME and checks the final status and FIFO levels via SPI. Run
`make echo-challenge` or `make echo-gates` from the repository root.
