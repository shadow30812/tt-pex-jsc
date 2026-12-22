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
source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
write_views
