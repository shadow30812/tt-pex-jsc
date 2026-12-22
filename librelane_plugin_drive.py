"""Size a long instruction-path driver before OpenROAD legalizes the rows."""
import os

from librelane.steps import Step
from librelane.steps.openroad import OpenROADStep


@Step.factory.register()
class SizeLongNor(OpenROADStep):
    id = "Project.SizeLongNor"
    name = "Size long NOR driver"

    def get_script_path(self):
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "size_long_nor.tcl")
