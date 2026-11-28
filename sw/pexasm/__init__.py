"""pexasm: two-pass assembler and static timing checker for the PEX ISA (docs/isa.md)."""

from .asm import AsmError, Program, assemble, assemble_all, evaluate
from .timing import describe_rate

__all__ = ["AsmError", "Program", "assemble", "assemble_all", "evaluate", "describe_rate"]
