# Your first output pin

Suppose you want to drive G6 high. The assembler needs two pieces of information. Which pin does the program control? What value should it send?

Save this as `lamp.pex`.

```text
.program lamp
.config set_base=6 set_count=1
    set pins, 1
    set pindirs, 1
    halt
```

From the repository root, run `PYTHONPATH=sw python3 -m pexasm lamp.pex -o lamp.hex`. The assembler writes three instructions. The first two lines describe the program and its configuration. They take no instruction slots.

- `set_base=6` starts the group at G6. `set_count=1` makes it one pin wide.
- `pins` is a literal keyword. It tells SET to write the group. The number after the comma is the value to write. Changing it to zero keeps the same pin and changes the level.
- `pindirs` controls the direction of that same group. A one enables a push-pull output. The example sets the value first so the pin starts driving at the intended level.

The host loads the configuration and instructions, assigns G6 to this engine and starts it. This example assumes ordinary push-pull operation without inversion. Assembling a file alone does none of those things.

## Why the manual shows a number

In the [SET table](isa.md#59-set-7), the number beside each destination is its encoding in the instruction word. You type the name. The assembler puts the number in the word. In particular, destination code zero means the configured group of pins. It says nothing about where that group starts.

## What changes on a shared wire?

An open-drain output can pull the wire low or let go. A pull-up brings a released wire high if nobody else holds it low. In this mode the hardware uses the output value instead of the direction bit to decide when to pull low.

| Value written to pins | Open drain | Open drain with output inversion |
|---|---|---|
| 0 | Pull low | Release |
| 1 | Release | Pull low |

A read samples the actual wire. Another device can hold it low while you release it. Input instructions have their own base, `in_base`. Setting the output group does not move the input group.
