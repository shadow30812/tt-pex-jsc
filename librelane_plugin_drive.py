"""Size a long instruction-path driver before OpenROAD legalizes the rows."""
import os

from librelane.steps import Step
from librelane.steps.openroad import DetailedPlacement, OpenROADStep


@Step.factory.register()
class SizeLongNor(OpenROADStep):
    id = "Project.SizeLongNor"
    name = "Size long NOR driver"

    def get_script_path(self):
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "size_long_nor.tcl")


@Step.factory.register()
class PadVirtualReadback(DetailedPlacement):
    id = "Project.PadVirtualReadback"
    name = "Pad the short virtual pin 23 readback path"

    def get_script_path(self):
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "pad_readback.tcl")


@Step.factory.register()
class IsolateSRAM(DetailedPlacement):
    id = "Project.IsolateSRAM"
    name = "Isolate long SRAM nets after hold repair"

    def get_script_path(self):
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "isolate_sram.tcl")
