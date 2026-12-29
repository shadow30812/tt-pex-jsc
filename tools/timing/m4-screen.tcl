# Analysis only. Source the released extraction and matching Liberty files.
set base $::env(PEX_FINAL)
set corner $::env(CORNER)
read_liberty $::env(CELL_LIB)
read_liberty [glob macro/*/*${corner}*.lib]
set nl [glob $base/nl/*.v]
if {[lindex [exec sha256sum $nl] 0] ne "117e19cc6efe9ca71cb6d76751921fbebf4fb030d0867b9dbcc0594be79a1a5d"} {
 error "Expected M3"
}
read_verilog $nl
link_design tt_um_shadow30812_pex
read_sdc [glob $base/sdc/*.sdc]
read_spef [glob $base/spef/nom/*.spef]

proc inspect {label} {
 puts "STAGE $label"
 report_worst_slack -max -digits 6
 report_worst_slack -min -digits 6
 report_check_types -max_capacitance -max_slew -violators -digits 6
}
inspect ref
replace_cell _30678_ sg13cmos5l_nor4_2
replace_cell _30729_ sg13cmos5l_nor4_2
replace_cell _30764_ sg13cmos5l_nor4_2
replace_cell _30797_ sg13cmos5l_nor3_2
replace_cell _30808_ sg13cmos5l_nor3_2
replace_cell _30818_ sg13cmos5l_nor3_2
replace_cell _30828_ sg13cmos5l_nor3_2
replace_cell _30839_ sg13cmos5l_nor3_2
replace_cell _30850_ sg13cmos5l_nor3_2
replace_cell _30860_ sg13cmos5l_nor3_2
replace_cell _30869_ sg13cmos5l_nor3_2
replace_cell _32439_ sg13cmos5l_nor4_2
replace_cell _32562_ sg13cmos5l_nor4_2
replace_cell _32569_ sg13cmos5l_nor4_2
replace_cell _39185_ sg13cmos5l_nor4_2
replace_cell _26980_ sg13cmos5l_nor3_2
inspect nor
replace_cell _24026_ sg13cmos5l_buf_8
replace_cell fanout849 sg13cmos5l_buf_8
inspect buf
replace_cell _26618_ sg13cmos5l_mux2_2
replace_cell _28134_ sg13cmos5l_mux2_2
replace_cell _28229_ sg13cmos5l_mux2_2
replace_cell _28351_ sg13cmos5l_mux2_2
replace_cell _28432_ sg13cmos5l_mux2_2
replace_cell _28489_ sg13cmos5l_mux2_2
replace_cell _28560_ sg13cmos5l_mux2_2
inspect mux
exit
