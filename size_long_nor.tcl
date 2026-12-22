# Read the timing libraries as well as the database before swapping a live cell.
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
read_current_odb

set block [ord::get_db_block]
set min_span [expr {500 * [$block getDbUnitsPerMicron]}]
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
set driver [lindex $matches 0]
set stronger [[[$driver getMaster] getLib] findMaster sg13cmos5l_nor3_2]
if {$stronger eq "NULL"} { error "Missing NOR3 drive variant" }

proc connections {cell} {
    set result {}
    foreach pin [$cell getITerms] {
        set net [$pin getNet]
        lappend result [list [[$pin getMTerm] getName] [expr {$net eq "NULL" ? "" : [$net getName]}]]
    }
    return [lsort $result]
}
set before [connections $driver]
$driver swapMaster $stronger
if {[[$driver getMaster] getName] ne [$stronger getName] || [connections $driver] ne $before} {
    error "Driver swap failed or pin connectivity changed"
}
puts "Resized [$driver getName] to [$stronger getName]"
write_views
