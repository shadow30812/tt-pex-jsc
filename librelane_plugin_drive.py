"""Size a long instruction-path driver before OpenROAD legalizes the rows."""
import os

from librelane.steps import Step
from librelane.steps.odb import OdbpyStep


@Step.factory.register()
class SizeLongNor(OdbpyStep):
    id = "Project.SizeLongNor"
    name = "Size long NOR driver"

    def get_script_path(self):
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "odb_drive.py")
