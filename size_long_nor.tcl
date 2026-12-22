# Read the timing libraries as well as the database before swapping a live cell.
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
read_current_odb

set block [ord::get_db_block]
set dbu [$block getDbUnitsPerMicron]
set min_span [expr {500 * $dbu}]
set matches {}
foreach inst [$block getInsts] {
    if {[[$inst getMaster] getName] ne "sg13cmos5l_nor3_1"} { continue }
    set net [[$inst findITerm Y] getNet]
    if {$net eq "NULL" || [llength [$net getBTerms]] || [llength [$net getITerms]] != 6} { continue }
    set xs {}
    set mux 0
    foreach pin [$net getITerms] {
        set cell [$pin getInst]
        lappend xs [[$cell getBBox] xMin]
        if {[[$cell getMaster] getName] eq "sg13cmos5l_mux2_1" && [[$pin getMTerm] getName] eq "A1"} {
            set mux 1
        }
    }
    set xs [lsort -integer $xs]
    if {$mux && [lindex $xs end] - [lindex $xs 0] > $min_span} { lappend matches $inst }
}
if {[llength $matches] != 1} { error "Expected one long NOR-to-mux net, found [llength $matches]" }
set long_nor [lindex $matches 0]

proc connections {cell} {
    set result {}
    foreach pin [$cell getITerms] {
        set net [$pin getNet]
        lappend result [list [[$pin getMTerm] getName] [expr {$net eq "NULL" ? "" : [$net getName]}]]
    }
    return [lsort $result]
}
# The shared decode path crosses the die twice. Match both ends by cell
# type, load pins and placement distance, independent of synthesized names.
proc long_output {inst span loads} {
    set net [[$inst findITerm Y] getNet]
    if {$net eq "NULL" || [llength [$net getBTerms]]} { return 0 }
    set sinks {}
    set x [[$inst getBBox] xMin]
    set reach 0
    foreach pin [$net getITerms] {
        set sink [$pin getInst]
        if {[$sink getName] eq [$inst getName]} { continue }
        set reach [expr {max($reach, abs([[$sink getBBox] xMin] - $x))}]
        lappend sinks "[[$sink getMaster] getName]/[[$pin getMTerm] getName]"
    }
    return [expr {$reach > $span && [lsort $sinks] eq [lsort $loads]}]
}

set pairs {}
set fifo_drivers {}
foreach cell [$block getInsts] {
    switch -- [[$cell getMaster] getName] {
        sg13cmos5l_nor3_1 {
            if {![long_output $cell [expr {300*$dbu}] {sg13cmos5l_o21ai_1/A1}]} { continue }
            set input_net [[$cell findITerm A] getNet]
            foreach pin [$input_net getITerms] {
                set src [$pin getInst]
                if {[[$src getMaster] getName] ne "sg13cmos5l_nand2_1" ||
                    [[$pin getMTerm] getName] ne "Y"} { continue }
                if {[long_output $src [expr {300*$dbu}] {sg13cmos5l_nor3_1/A sg13cmos5l_a21oi_1/B1}]} {
                    lappend pairs [list $src $cell]
                }
            }
        }
        sg13cmos5l_a21oi_1 {
            if {[long_output $cell [expr {500*$dbu}] {sg13cmos5l_inv_1/A sg13cmos5l_a21o_1/A2 sg13cmos5l_nand2_1/B}]} {
                lappend fifo_drivers $cell
            }
        }
    }
}
if {[llength $pairs] != 1 || [llength $fifo_drivers] != 1} {
    error "Expected one decode pair and one FIFO driver, found [llength $pairs] and [llength $fifo_drivers]"
}

proc strengthen {driver} {
    set master [$driver getMaster]
    set variant [regsub {_1$} [$master getName] _2]
    set stronger [[$master getLib] findMaster $variant]
    if {$stronger eq "NULL"} { error "Missing $variant" }
    set before [connections $driver]
    $driver swapMaster $stronger
    if {[[$driver getMaster] getName] ne $variant || [connections $driver] ne $before} {
        error "Driver swap failed or pin connectivity changed"
    }
    puts "Resized [$driver getName] to $variant"
}
foreach driver [list $long_nor {*}[lindex $pairs 0] [lindex $fifo_drivers 0]] {
    strengthen $driver
}
write_views
