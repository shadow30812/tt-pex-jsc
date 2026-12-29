# OpenSTA sensitivity check on M1 only. No layout or netlist is written.
set base $::env(PEX_FINAL)
set corner $::env(CORNER)
read_liberty $::env(CELL_LIB)
read_liberty [glob macro/*/*${corner}*.lib]
set nl [glob $base/nl/*.v]
if {[lindex [exec sha256sum $nl] 0] ne "fd881bf27fc651ffb1a7aa0fb44b914663cf24fbf27b7e3b8014c476fa354e1c"} {
    error "Expected the M1 netlist from run 52503559482"
}
read_verilog $nl
link_design tt_um_shadow30812_pex
read_sdc [glob $base/sdc/*.sdc]
read_spef [glob $base/spef/nom/*.spef]
proc measure {tag} {
 puts "STAGE $tag"
 report_worst_slack -max -digits 6
 report_worst_slack -min -digits 6
 foreach mode {min max} {
  report_checks -through [get_pins hold5757/X] -path_delay $mode -digits 6 -fields {net fanout cap slew} -group_path_count 1
 }
}
measure original
report_tns -max -digits 6
replace_cell hold5757 sg13cmos5l_buf_2
measure first
report_tns -max -digits 6
replace_cell hold5758 sg13cmos5l_buf_2
measure pair
report_tns -max -digits 6
exit
