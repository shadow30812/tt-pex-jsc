"""pexsim: cycle-accurate golden model of the PEX protocol-emulator chip.

Written from docs/isa.md and docs/regs.yaml only. See sw/README.md for the API and
docs/spec_questions.md for every reading of the spec this model had to choose.
"""

from . import regs
from .chip import Chip
from .crc import PRESETS, CrcUnit, bitrev
from .engine import Engine, Fifo

__all__ = ["Chip", "Engine", "Fifo", "CrcUnit", "PRESETS", "bitrev", "regs"]
