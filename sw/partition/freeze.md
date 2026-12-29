# Holdout rule

Use the decimal ID of the first GitHub Actions pex push run on the commit
containing this rule as the seed. Take the first 18 bytes of SHA-256 of
that ASCII string without a newline. Emit those bytes as UART 8N1 after
a rising edge at G8. Allow 800 chip clocks through the last stop bit.
The search must choose the split without edits to the compiler. Decode
at G13, check all 18 bytes and report failures. This is a held-out input
and framing test by the implementer. The human exercise is separate.
