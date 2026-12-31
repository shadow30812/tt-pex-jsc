set dir [file dirname [file normalize [info script]]]
set src [file normalize $dir/../../src]
set_param general.maxThreads 4
file copy -force $dir/boot.hex .
read_verilog [concat [glob $src/pex_*.v] $src/tt_um_shadow30812_pex.v $dir/../gateway/adapter.v $dir/top.v]
read_xdc $dir/../gateway/acorn.xdc
synth_design -top top -part xc7a200tfbg484-3 -verilog_define {PEX_CODEC1 PEX_SRAM}
set_property CFGBVS VCCO [current_design]
set_property CONFIG_VOLTAGE 3.3 [current_design]
opt_design
place_design
route_design
report_utilization -hierarchical -file resources.rpt
report_timing_summary -report_unconstrained -file timing.rpt
report_route_status -file route.rpt
report_drc -file drc.rpt
write_checkpoint -force routed.dcp
foreach type {max min} {
  set path [get_timing_paths -delay_type $type -max_paths 1]
  if {![llength $path] || [get_property SLACK $path] < 0} { error "Timing failed: $type" }
}
set_property BITSTREAM.GENERAL.COMPRESS TRUE [current_design]
write_bitstream -force gateway.bit
