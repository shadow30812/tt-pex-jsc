# Start with one pin

This is the guided edition. Record your start time and include the warm-up
in your log. Keep your own files inside the extracted pex-task directory.
The packet has everything you need except Python 3.10 or newer.

## Try an unrelated example

Open a terminal in the directory containing lamp.pex. Run the following
command. On Windows you can replace `python3` with `py -3`.

```sh
python3 -m pexasm lamp.pex -o lamp.hex
```

Open lamp.hex as text. You should see three lines, 7001, 7061 and f020.
The numbers encode instructions. To change the program, edit lamp.pex.
The assembler checks the text and creates machine words. It does not
simulate the circuit.

Read first-pin.md to see how SET chooses a pin. In this extracted packet,
use the command above and open isa.md locally for the SET table.
Try changing the output to zero. Then choose pin 5 instead of 6.
Which change appears in lamp.hex? Which one appears in lamp_config.py?

## Read the wire contract

Open TASK.md. Record the time. Think of the peer as a second device
running independently. It sends a byte, then waits. Here is one example
of a peer sending a single bit. Time runs from left to right.

```text
clock   _____|‾‾‾‾‾|_____
data      < stable >       may change here
             ↑     ↑
           rises  falls
```

The harness loads your program and sets up the shared wire. You supply
the program and its configuration. Write down what the peer does, what
your engine can observe, and when the engine must stay silent. Keep the
timing units visible. A chip clock and an engine tick have different
durations with the divider enabled.

Use SYNTAX.md for spellings and isa.md for the precise effect of each
instruction. Save your first draft separately before editing. Include any
assembler messages in your log. Returning an incomplete attempt is fine.
The task sets the time limit and publication choices.
