# Read-only trial of higher drive cells on a routed PEX layout.
# From the repository root, set FINAL to GDS_logs/runs/wokwi/final
# and SLOW_LIB to the pinned sg13cmos5l slow standard-cell Liberty.
# Run sta -no_init -exit tools/timing/size_screen.tcl
# No legalization, rerouting or hold analysis. Validate every choice in CI.
set base $::env(FINAL)
set lib $::env(SLOW_LIB)
read_liberty $lib
read_liberty [glob macro/*/*slow*.lib]
read_verilog [glob $base/nl/*.v]
link_design tt_um_shadow30812_pex
read_sdc [glob $base/sdc/*.sdc]
read_spef [glob $base/spef/nom/*.spef]
proc slack_ns {} {
    return [expr {1.e9 * [sta::worst_slack_cmd max]}]
}
set baseline [slack_ns]
puts "Baseline slack $baseline ns"
report_tns -digits 6
if {![info exists ::env(EXPECT_NS)] || abs($baseline - $::env(EXPECT_NS)) > 0.001} {
    error "Set EXPECT_NS to the original slow setup slack. Replay must agree within 1 ps."
}

# The top paths per endpoint can hide slower alternative inputs to a mux.
foreach pin [get_pins -hierarchical -filter {direction == output} */A_DOUT*] {
    puts "PIN [get_full_name $pin]"
    report_checks -through $pin -path_delay max -format end -digits 4
}

set fp [open $lib r]
while {[gets $fp line] >= 0} {
    if {[regexp {^\s*cell\s*\(sg13cmos5l_(\w+)_([0-9]+)\)} $line -> func size]} {
        lappend choices($func) $size
    }
}
close $fp
if {![array exists choices]} {error "No sg13cmos5l cells in $lib"}

# Try one swap at a time on the current worst data path. Check that undoing
# each swap restores the score. Only keep an improvement in global slack.
set changed {}
set tmp [file tempfile report]
close $tmp
for {set i 0} {$i < 30} {incr i} {
    set start [slack_ns]
    if {$start > 0.55} break
    set best $start
    set move {}
    report_checks -path_delay max -digits 6 -fields {cap slew fanout} > $report
    set f [open $report]
    while {[gets $f line] >= 0} {
        if {![regexp {([0-9.]+) +[0-9.]+ [\^v] (_[0-9]+_|fanout[0-9]+)/[XY] \(sg13cmos5l_(\w+)_([0-9]+)\)} $line -> delay inst func size]} continue
        if {$delay < 0.15 || $inst in $changed || ![info exists choices($func)]} continue
        set old sg13cmos5l_${func}_$size
        foreach s [lsort -integer $choices($func)] {
            if {$s <= $size} continue
            set new sg13cmos5l_${func}_$s
            replace_cell $inst $new
            set result [slack_ns]
            replace_cell $inst $old
            if {abs([slack_ns] - $start) > 0.0005} {error "Rollback failed at $inst"}
            if {$result > $best + 0.0001} {
                set best $result
                set move [list $inst $old $new]
            }
        }
    }
    close $f
    if {![llength $move]} break
    lassign $move inst old new
    replace_cell $inst $new
    lappend changed $inst
    puts "MOVE $inst $old $new $best"
    flush stdout
}
file delete $report
report_tns -digits 6
report_worst_slack -digits 6
exit
