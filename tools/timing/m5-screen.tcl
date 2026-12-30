set corner $::env(CORNER)
set dir $::env(PEX_FINAL)
read_liberty $::env(CELL_LIB)
read_liberty [glob macro/*/*${corner}*.lib]
set nl [glob $dir/nl/*.v]
if {[lindex [exec sha256sum $nl] 0] ne "665408e279301414088857db4a2005fcff9f3f83416760e5b21d3336ad9f0200"} {
 error "Expected M4 netlist"
}
read_verilog $nl
link_design tt_um_shadow30812_pex
read_sdc [glob $dir/sdc/*.sdc]
read_spef [glob $dir/spef/nom/*.spef]
proc screen {tag} {
 puts "STAGE $tag"
 report_worst_slack -max -digits 6
 report_worst_slack -min -digits 6
 report_check_types -max_capacitance -max_slew -violators -digits 6
}
screen base
foreach n {_46877_ _46878_ _46879_ _46881_} {replace_cell $n sg13cmos5l_dfrbpq_2}
screen dff
replace_cell _32728_ sg13cmos5l_nor2b_2
screen nor
exit
