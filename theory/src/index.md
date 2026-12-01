# PEX theory

These pages teach the theory behind everything the PEX project actually does, from a single
transistor to a verified, hardened chip layout and the protocols it speaks. They are written
for a reader who knows **basic digital electronics** (gates, flip-flops, binary, Boolean
algebra) and **basic Verilog** (modules, `always @(posedge clk)`, `assign`, blocking and
non-blocking assignment), and who has **never** seen the ASIC flow or a verification
methodology.

The [guide](../../guide/README.md) says *how* to rebuild and continue PEX step by step. These
pages say *why*: what each term means, what problem each tool solves, and what can go wrong.
Every chapter ends its sections with a green **In PEX** box that points to where the idea
appears in this repository, so theory and practice stay connected.

## How to read

Read in order the first time; each chapter assumes the earlier ones. Chapters 1 to 8 are the
chip (how silicon is made and how RTL becomes a layout), 9 is the processor at the heart of
PEX, 10 to 13 are verification, 14 and 15 are the protocols, and 16 to 17 are the engineering
around it. Chapter 18 shows how to read every report the flow and the tests produce, and
chapter 19 is a glossary you can jump to at any time.

Boxes you will see:

> **Note** Background or a deeper aside. Safe to skip on a first read.

> **In PEX** Where the idea appears in this project, with file names.

> **Pitfall** A mistake that is easy to make, often one this project actually made.

> **Try it** A command or experiment to run yourself.

## Chapters

<!-- cards -->

## Rebuilding these pages

The sources are Markdown files in `theory/src/`. After editing one:

```bash
python3 theory/build.py
```

The pages are written to `theory/html/`; open `theory/html/index.html` in a browser. The
build needs only Python 3. The **Contents** button at the top of each page shows or hides the
chapter list (hidden by default on phones).

For reading on a phone or offline, the whole book is also one PDF,
[`theory/pex_theory.pdf`](../../theory/pex_theory.pdf) (dark theme) or
[`theory/pex_theory_light.pdf`](../../theory/pex_theory_light.pdf) (light theme): small pages,
with a chapter outline. To rebuild it (needs Chrome or Chromium):

```bash
python3 theory/build.py --pdf
```
