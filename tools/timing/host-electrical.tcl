# Analysis only. Source the released extraction and matching Liberty files.
set base $::env(PEX_FINAL)
set corner $::env(CORNER)
read_liberty $::env(CELL_LIB)
read_liberty [glob macro/*/*${corner}*.lib]
set nl [glob $base/nl/*.v]
if {[lindex [exec sha256sum $nl] 0] ne "a9d249cb5790de1627e06834f977f7d91934c819e6bb67f1d5dd308089dcf9dd"} {
 error "Expected the archived 50 MHz netlist"
}
read_verilog $nl
link_design tt_um_shadow30812_pex
read_sdc [glob $base/sdc/*.sdc]
read_spef [glob $base/spef/nom/*.spef]
proc measure {label} {
 puts "STAGE $label"
 report_worst_slack -max -digits 6
 report_worst_slack -min -digits 6
 report_check_types -max_slew -max_capacitance -violators -digits 6
}
measure baseline
foreach inst {_28134_ _28229_ _28351_ _28432_ _28489_ _28560_} {
 replace_cell $inst sg13cmos5l_mux2_2
}
measure address
replace_cell _30729_ sg13cmos5l_nor4_2
measure both
exit
