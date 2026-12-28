# Reopen the implementation checkpoint after the initial routing step.
open_checkpoint routed.dcp
set_property CFGBVS VCCO [current_design]
set_property CONFIG_VOLTAGE 3.3 [current_design]
report_drc -file final-drc.rpt
report_timing_summary -report_unconstrained -file final-timing.rpt
set_property BITSTREAM.GENERAL.COMPRESS TRUE [current_design]
write_bitstream -force pex47-welland.bit
