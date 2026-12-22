# The 23 ns fast-corner report measures 85.75 ps from raw[23] to s1[23].
# Pad just the branch into the readback AND gate, before global routing.
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
read_current_odb
set block [ord::get_db_block]

proc readback_sink {net type port} {
    if {$net eq "NULL" || [llength [$net getITerms]] != 2 || [llength [$net getBTerms]]} {
        error "Expected one source and one sink on pin 23 readback"
    }
    foreach pin [$net getITerms] {
        if {[[[$pin getInst] getMaster] getName] eq $type && [[$pin getMTerm] getName] eq $port} {
            return $pin
        }
    }
    error "No $type/$port on [$net getName]"
}

# The DEF writer may escape the brackets in flattened scalar names.
proc readback_net {name} {
    set net [$::block findNet $name]
    if {$net eq "NULL"} {
        set net [$::block findNet [string map [list {[} {\[} {]} {\]}] $name]]
    }
    if {$net eq "NULL"} { error "Missing $name" }
    return $net
}
set raw [readback_net {u_pins.raw[23]}]
set delay [[readback_sink $raw sg13cmos5l_dlygate4sd3_1 A] getInst]
set branch [[$delay findITerm X] getNet]
set sink [readback_sink $branch sg13cmos5l_and2_1 B]
set gate [$sink getInst]
set capture [[readback_sink [[$gate findITerm X] getNet] sg13cmos5l_dfrbpq_1 D] getInst]
if {[[[$capture findITerm Q] getNet] getName] ne [[readback_net {u_pins.s1[23]}] getName]} {
    error "Unexpected pin 23 capture register"
}

set master [[[$delay getMaster] getLib] findMaster sg13cmos5l_buf_2]
if {$master eq "NULL"} { error "Missing readback buffer" }
set buf [odb::dbInst_create $block $master pex_pad_readback23]
set link [odb::dbNet_create $block pex_readback23_delayed]
$buf setLocation [[$delay getBBox] xMin] [[$delay getBBox] yMin]
$buf setPlacementStatus PLACED
$sink disconnect
[$buf findITerm A] connect $branch
[$buf findITerm X] connect $link
$sink connect $link
foreach {port rail} {VDD VPWR VSS VGND} {
    set supply [$block findNet $rail]
    if {$supply eq "NULL"} { error "Missing supply $rail" }
    [$buf findITerm $port] connect $supply
}
readback_sink $branch sg13cmos5l_buf_2 A
readback_sink $link sg13cmos5l_and2_1 B
puts "Padded [$delay getName] to [$gate getName] on virtual pin 23"
# In the 23 ns report, all 23 paths below the 22 ns setup margin share
# one of these two drivers. Identify each load cluster before changing it.
proc decode_loads {cell expected dbu} {
    set net [[$cell findITerm Y] getNet]
    if {$net eq "NULL" || [llength [$net getBTerms]] ||
        [llength [$net getITerms]] != 1 + [llength $expected]} { return {} }
    set pins {}
    set types {}
    set x [[$cell getBBox] xMin]
    set y [[$cell getBBox] yMin]
    foreach pin [$net getITerms] {
        set other [$pin getInst]
        if {[$other getName] eq [$cell getName]} { continue }
        set dist [expr {abs([[$other getBBox] xMin] - $x) + abs([[$other getBBox] yMin] - $y)}]
        set kind [[$other getMaster] getName]
        lappend types "[string range $kind 11 end]/[[$pin getMTerm] getName]"
        if {$dist > 180 * $dbu} { lappend pins $pin }
    }
    if {[lsort $types] ne [lsort $expected] || [llength $pins] != 3} { return {} }
    return $pins
}
set groups [dict create]
foreach cell [$block getInsts] {
    switch -- [[$cell getMaster] getName] {
        sg13cmos5l_xnor2_1 {
            set label bit0
            set expected {nor3_1/C o21ai_1/A1 nor2_1/B nor4_1/C}
        }
        sg13cmos5l_o21ai_1 {
            set label bit2
            set expected {a221oi_1/B2 a22oi_1/A1 mux2_1/A1}
        }
        default { continue }
    }
    set targets [decode_loads $cell $expected [$block getDbUnitsPerMicron]]
    if {![llength $targets]} { continue }
    if {[dict exists $groups $label]} { error "Ambiguous $label decode net" }
    dict set groups $label [list $cell $targets]
}
if {[dict size $groups] != 2} { error "Expected two decode nets" }

# Keep the near NOR4 directly on the XNOR. The other three loads on each
# net use a buffer next to the driver. The subsequent DPL legalizes both.
dict for {label group} $groups {
    lassign $group cell targets
    set origin [[$cell findITerm Y] getNet]
    set strong [[[$cell getMaster] getLib] findMaster sg13cmos5l_buf_4]
    if {$strong eq "NULL"} { error "Missing decode buffer" }
    set repeater [odb::dbInst_create $block $strong pex_decode_$label]
    set outnet [odb::dbNet_create $block pex_decode_loads_$label]
    $repeater setLocation [[$cell getBBox] xMin] [[$cell getBBox] yMin]
    $repeater setPlacementStatus PLACED
    [$repeater findITerm A] connect $origin
    [$repeater findITerm X] connect $outnet
    foreach {port rail} {VDD VPWR VSS VGND} {
        [$repeater findITerm $port] connect [$block findNet $rail]
    }
    foreach pin $targets {
        $pin disconnect
        $pin connect $outnet
        if {[[$pin getNet] getName] ne [$outnet getName]} { error "Load reconnection failed" }
    }
    if {[llength [$outnet getITerms]] != 4} { error "Unexpected decode load count" }
    puts "Buffered $label from [$cell getName] to [llength $targets] loads"
}

source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
write_views
