"""Size a long instruction-path driver before OpenROAD legalizes the rows."""
import os

from librelane.steps import Step
from librelane.steps.openroad import DetailedPlacement, OpenROADStep, ResizerTimingPostCTS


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
class RepairMargins(ResizerTimingPostCTS):
    """Run the pinned multi-corner repair after the checked branch edits."""

    id = "Project.RepairMargins"
    name = "Repair setup and hold margins at 50 MHz"

    def prepare_env(self, env, state):
        # Preserve the first pass and the topology checked by pad_readback.
        # Override only the second resizer process, before Tcl loads _env.tcl.
        env = super().prepare_env(env, state)
        if float(env["CLOCK_PERIOD"]) != 20.0:
            raise ValueError("Margin experiment requires a 20 ns period")
        env.update(
            PL_RESIZER_SETUP_SLACK_MARGIN="1.10",
            PL_RESIZER_HOLD_SLACK_MARGIN="0.56",
            PL_RESIZER_ALLOW_SETUP_VIOS="0",
        )
        return env
