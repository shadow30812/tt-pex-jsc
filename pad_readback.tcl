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
proc decode_loads {cell expected dbu {count 3}} {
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
    if {[lsort $types] ne [lsort $expected] || [llength $pins] != $count} { return {} }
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

# The 48 MHz paths with less than 0.5 ns slack cross these drivers.
# Require the expected load pins and number of remote sinks (>180 um).
# Preserve the short branches on the original driver.
# On 948fc43, _35204_/Y drives three loads 698-709 um away. Its
# 2.384 ns delay lies on the sole path below the 0.500 ns setup goal.
foreach {label name kind count loads} {
    select2 _34135_ nor2_1 1 {o21ai_1/A1 a22oi_1/A2}
    data9 _35517_ a221oi_1 3 {nand2b_1/A_N a21o_1/A2 nand2_1/B}
    select1 _27614_ nor2_1 2 {a221oi_1/A1 nand2_1/B a221oi_1/B1}
    merge1 _27699_ a21oi_1 2 {a21oi_1/A2 and4_1/D nand2_1/B nand4_1/D}
    fifoZero _35469_ a21oi_1 1 {nand2_1/B nand2_1/B}
    shiftBit0 _39026_ nand3_1 1 {a21oi_1/A2 a22oi_1/A2}
    fifoBit1 _33390_ a22oi_1 3 {nor2_1/B nor2_1/A a21oi_1/A2}
    fifoBit12B _35761_ a221oi_1 1 {nand3_1/B a221oi_1/B1}
    fifoBit12 _35687_ o21ai_1 3 {nand2_1/A o21ai_1/A2 o21ai_1/A2}
    fifoBit0 _35578_ a22oi_1 1 {o21ai_1/A1 inv_1/A}
    fifoLink _35204_ o21ai_1 3 {a21oi_1/A1 o21ai_1/A2 o21ai_1/A2}
    fifo12 _35289_ a22oi_1 3 {nor2_1/A a21o_1/A2 nor2_1/B}
    fifo13 _33318_ o21ai_1 2 {a21oi_1/A1 nand2_1/B}
    fifo6 _35428_ o21ai_1 3 {nand2_1/A o21ai_1/A2 o21ai_1/A2}
    shift7 _38953_ o21ai_1 2 {mux2_1/A1 o21ai_1/A2}
    word13 _35680_ inv_1 1 {o21ai_1/A1 o21ai_1/A2}
    decode1 _28454_ nor3_1 3 {nor4_1/A nor3_1/A nor2_1/A nor2_1/B}
    cross0 _33149_ o21ai_1 3 {nand3_1/B a21oi_1/B1 o21ai_1/A2}
    cross2 _33438_ nor2b_1 1 {a21oi_1/B1}
    shift0 _38808_ a21oi_1 4 {a21oi_1/A1 mux2_1/A0 nor2_1/B o21ai_1/A2}
} {
    set cell [$block findInst $name]
    if {$cell eq "NULL" || [[$cell getMaster] getName] ne "sg13cmos5l_$kind"} {
        error "Missing $label driver $name"
    }
    set targets [decode_loads $cell $loads [$block getDbUnitsPerMicron] $count]
    if {![llength $targets]} { error "Unexpected $label loads" }
    dict set groups $label [list $cell $targets]
}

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
    if {[llength [$outnet getITerms]] != 1 + [llength $targets]} { error "Unexpected decode load count" }
    puts "Buffered $label from [$cell getName] to [llength $targets] loads"
}

# Reconnect only buffer inputs. Trace every hop to prove that both ends
# carry the same polarity and that each original branch retains a load.
proc shortcut {root leaf hops max_um} {
    global block
    set src [$block findInst $root]
    set dst [$block findInst $leaf]
    if {$src eq "NULL" || $dst eq "NULL"} { error "Missing $root or $leaf" }
    set distance [expr {abs([[$src getBBox] xMin]-[[$dst getBBox] xMin]) +
                        abs([[$src getBBox] yMin]-[[$dst getBBox] yMin])}]
    if {$distance > $max_um * [$block getDbUnitsPerMicron]} { error "Long $root to $leaf" }
    set cell $dst
    for {set i 0} {$i <= $hops} {incr i} {
        if {![regexp {^sg13cmos5l_buf_(2|4|8|16)$} [[$cell getMaster] getName]]} {
            error "Unexpected cell [$cell getName] on $leaf"
        }
        set net [[$cell findITerm A] getNet]
        if {$net eq "NULL" || [llength [$net getBTerms]]} { error "Bad net at $leaf" }
        set drivers {}
        foreach term [$net getITerms] {
            if {[[$term getMTerm] getIoType] eq "OUTPUT"} { lappend drivers $term }
        }
        if {[llength $drivers] != 1} { error "Expected one driver at [$net getName]" }
        set pin [lindex $drivers 0]
        set cell [$pin getInst]
        if {[[$pin getMTerm] getName] ne "X" ||
            ![regexp {^sg13cmos5l_buf_(2|4|8|16)$} [[$cell getMaster] getName]]} {
            error "Unexpected driver on [$net getName]"
        }
    }
    set sink [$dst findITerm A]
    set old [$sink getNet]
    if {[$cell getName] ne $root || [llength [$old getITerms]] < 3 ||
        [llength [$net getITerms]] > 8} { error "Unexpected tree for $root to $leaf" }
    $sink disconnect
    $sink connect $net
    if {[[$sink getNet] getName] ne [$net getName]} { error "Reconnect failed for $leaf" }
    puts "Bypassed $hops buffers from $root to $leaf"
}

# Post-CTS buffer chains shared by all 66 sampled paths short of 0.5 ns
# at 20.832 ns. Original root-X to leaf-A delays were 3.92, 2.23 and
# 1.26–1.39 ns respectively. Keep the original trees for all other loads.
shortcut _26973_ _27429_ 10 200
shortcut _26974_ _27016_ 5 250
shortcut _24222_ _24293_ 3 800

# The 20.832 ns report exposed bit 1 at the same FIFO endpoints.
# Its root and final buffer are 203 um apart, with 3.65 ns between
# root X and the last intervening buffer X in the extracted path.
shortcut _26972_ _27428_ 11 250

# Trace both candidate nets back to their first common buffer. Stop at
# any inversion, logic gate, port, ambiguous driver or disconnected pin.
proc buffer_depth {net root} {
    for {set depth 0} {$depth <= 16} {incr depth} {
        if {$net eq "NULL" || [llength [$net getBTerms]]} { error "Not an internal net" }
        set drivers {}
        foreach term [$net getITerms] {
            if {[[$term getMTerm] getIoType] eq "OUTPUT"} { lappend drivers $term }
        }
        if {[llength $drivers] != 1} { error "Expected a single driver for [$net getName]" }
        set pin [lindex $drivers 0]
        set cell [$pin getInst]
        if {[[$pin getMTerm] getName] ne "X" ||
            ![regexp {^sg13cmos5l_buf_(2|4|8|16)$} [[$cell getMaster] getName]]} {
            error "Not a noninverting buffer on [$net getName]"
        }
        if {[$cell getName] eq $root} { return $depth }
        set net [[$cell findITerm A] getNet]
    }
    error "Cannot trace to $root"
}

proc retap {root tap leaf type port max_um} {
    global block
    set src [$block findInst $tap]
    set dst [$block findInst $leaf]
    if {$src eq "NULL" || $dst eq "NULL" ||
        [[$dst getMaster] getName] ne "sg13cmos5l_$type"} { error "Unexpected $tap to $leaf" }
    set pin [$dst findITerm $port]
    if {[[$pin getMTerm] getIoType] ne "INPUT"} { error "Expected input $leaf/$port" }
    set old [$pin getNet]
    set new [[$src findITerm X] getNet]
    set before [buffer_depth $old $root]
    set after [buffer_depth $new $root]
    set span [expr {abs([[$src getBBox] xMin]-[[$dst getBBox] xMin]) +
                    abs([[$src getBBox] yMin]-[[$dst getBBox] yMin])}]
    if {$after >= $before || $span > $max_um * [$block getDbUnitsPerMicron] ||
        [llength [$old getITerms]] < 3 || [llength [$new getITerms]] > 8} {
        error "Unsafe tap $tap to $leaf/$port"
    }
    $pin disconnect
    $pin connect $new
    if {[[$pin getNet] getName] ne [$new getName]} { error "Bad tap $leaf/$port" }
    puts "Retapped $leaf/$port via $tap from depth $before to $after"
}

# Both NAND inputs can select the same long path to the opposite TX FIFO.
retap _26973_ _27429_ _27040_ nand2_1 B 120
retap _26972_ _27428_ _27040_ nand2_1 A 80
retap _26972_ _27428_ _28468_ a221oi_1 C1 130
retap _24222_ _24293_ _25042_ a21oi_1 A2 160
retap _24221_ _24221_ _25042_ a21oi_1 A1 160

# Shorten the inverted decode branch on both sides of the inverter.
retap _26981_ _26981_ _27612_ inv_1 A 110
retap _27613_ _27613_ _27614_ nor2_1 B 280

# The bit 0 branch to the XNOR loops back to within 15 um of its
# upstream buffer. Keep the other loads on their existing trees.
shortcut _26981_ _27001_ 5 50

# The last four shortfalls outside the bit 6 cone share these two
# inputs. Trace to the original driver before using the nearer output.
retap _24230_ _24230_ _24841_ nor2b_1 B_N 100
retap _26974_ _27016_ _26988_ inv_1 A 100

# In the first 48 MHz pass these three branches account for all ten
# sampled endpoints below +0.5 ns. Trace back to the same source on each.
retap _26788_ _26788_ _33708_ nand3_1 A 210
shortcut _24239_ _24414_ 3 450
retap _26974_ _27016_ _27890_ nor2_1 B 100

# At 20 ns, 18 sampled shortfalls cross two heavily loaded first-stage
# fanout cells on E0 bit 13. Keep the nearest logic on the preceding taps.
retap _24884_ _24884_ _24887_ nor2_1 A 75
retap _24888_ _24888_ _25057_ a22oi_1 A2 35

# All 17 E1 bit 0 shortfalls enter this XOR via an eight-load buffer.
retap _26981_ _26981_ _27859_ xor2_1 A 200

# The bit 0 NAND is 11 um from its upstream driver. Bit 1's select
# sits beside the other mux already driven directly by _24223_.
# Thirteen short paths share this input. The full drive chain
# crosses three buffers even though the root already spans 1 mm.
retap _24239_ _24239_ _24781_ and2_1 B 660
retap _24221_ _24221_ _24769_ nand2_2 A 20
retap _24223_ _24223_ _24574_ mux2_1 S 670

# On a3c3473 the 23 short bit 2 paths and 15 short bit 7 paths
# each traverse one of these loads. Prove common polarity before retapping.
retap _24239_ _24239_ _25042_ a21oi_1 B1 590
retap _24233_ _24233_ _24235_ nand2_1 B 280

# Fifteen bit 2 endpoints crossed this single-load NOR at 1.327 ns.
# Check every signal and rail before and after changing only its drive.
proc pin_map {inst} {
    set result {}
    foreach pin [$inst getITerms] {
        set net [$pin getNet]
        if {$net eq "NULL"} { error "Disconnected NOR pin" }
        lappend result [list [[$pin getMTerm] getName] [$net getName]]
    }
    return [lsort $result]
}
set gate [$block findInst _37717_]
set load [$block findInst _37722_]
if {$gate eq "NULL" || $load eq "NULL" ||
    [[$gate getMaster] getName] ne "sg13cmos5l_nor4_1" ||
    [[$load getMaster] getName] ne "sg13cmos5l_a221oi_1"} { error "Unexpected bit 2 NOR topology" }
set wire [[$gate findITerm Y] getNet]
if {$wire eq "NULL" || [llength [$wire getBTerms]] || [llength [$wire getITerms]] != 2 ||
    [$wire getName] ne [[[$load findITerm A1] getNet] getName]} { error "Unexpected bit 2 NOR load" }
set larger [[[$gate getMaster] getLib] findMaster sg13cmos5l_nor4_2]
if {$larger eq "NULL"} { error "Missing NOR4 drive variant" }
set mapping [pin_map $gate]
$gate swapMaster $larger
if {[[$gate getMaster] getName] ne "sg13cmos5l_nor4_2" || [pin_map $gate] ne $mapping} {
    error "NOR resize changed connectivity"
}
puts "Resized [$gate getName] with unchanged connections"

# On 70ccd4e all 14 paths short of +0.5 ns use one of these
# noninverting trees. Only reconnect the final buffer input.
shortcut _24879_ _24882_ 5 255
shortcut _25331_ _25334_ 5 250
shortcut _26787_ _27435_ 1 175

# eab8d16: nine bit 1 paths traverse fanout1392 (0.460 ns),
# two bit 2 paths traverse fanout1631. Preserve their other loads.
retap _24566_ _24566_ _24570_ nor2_1 A 235
retap _24240_ _24240_ _24774_ nor2_1 B 25

# d3e828a: keep both sinks of fanout564 together (7 paths).
# The other two paths cross the bit 7 tree into _24248_.
shortcut _25109_ fanout564 2 105
shortcut _24231_ _24248_ 5 175

proc strengthen_tree {name source_name expected} {
    global block
    set driver [$block findInst $name]
    if {$driver eq "NULL" || [[$driver getMaster] getName] ne "sg13cmos5l_buf_2"} {
        error "Unexpected $name driver"
    }
    set upstream [$block findInst $source_name]
    set input [[$driver findITerm A] getNet]
    set output [[$driver findITerm X] getNet]
    if {$upstream eq "NULL" || $input eq "NULL" || $output eq "NULL" ||
        [$input getName] ne [[[$upstream findITerm X] getNet] getName] ||
        [llength [$output getBTerms]]} { error "Unexpected $name driver nets" }
    set actual {}
    lappend expected $name/X
    foreach term [$output getITerms] {
        lappend actual "[[$term getInst] getName]/[[$term getMTerm] getName]"
    }
    if {[lsort $actual] ne [lsort $expected]} { error "Unexpected $name loads" }
    set large_buf [[[$driver getMaster] getLib] findMaster sg13cmos5l_buf_16]
    if {$large_buf eq "NULL"} { error "Missing buf_16" }
    set original [pin_map $driver]
    $driver swapMaster $large_buf
    if {[[$driver getMaster] getName] ne "sg13cmos5l_buf_16" || [pin_map $driver] ne $original} {
        error "$name buffer resize changed connectivity"
    }
    puts "Resized $name with unchanged connections"
}

# Both eight-load trees appear on the worst paths in consecutive runs.
strengthen_tree fanout1755 _24222_ {_24831_/B _24799_/C _24788_/B1 _24783_/B _24759_/A _24749_/B_N _24565_/B _24223_/A}
strengthen_tree fanout1752 _24239_ {_24980_/D _24831_/C _24783_/D _24766_/B _24579_/A _24571_/B _24563_/S _24240_/A}

# Avoid the 0.519 ns fanout1388 stage on the nearby OR input only.
retap _24832_ _24832_ _24833_ or2_1 B 55

# The only path below +0.500 ns in 5ca8008 makes a 3-buffer
# detour between these engine 1 buffers, only 38 um apart.
shortcut _26994_ _27019_ 3 45

# faa23a8: one NOR input is 28 um from the upstream buffer.
retap _25298_ _25298_ _25337_ nor4_1 A 30

# Slow paths in 52060174204. Use only higher-drive versions of the same
# function. M2 uses eight stronger buffers selected by extracted delay.
# Reject a changed topology instead of resizing an unrelated gate.
foreach {name old new} {
    _34814_ nor4_1 nor4_2
    _35727_ nand2b_1 nand2b_2
    _42343_ nor2_1 nor2_2
    _25042_ a21oi_1 a21oi_2
    _33364_ nor2_1 nor2_2
    fanout1756 buf_2 buf_16
    _26973_ buf_4 buf_16
    _26772_ buf_2 buf_16
    fanout565 buf_2 buf_16
    _24230_ buf_4 buf_16
    _24228_ buf_8 buf_16
    _26974_ buf_4 buf_16
    fanout604 buf_2 buf_16
    fanout911 buf_2 buf_4
    fanout669 buf_2 buf_4
    fanout1387 buf_2 buf_4
    _46877_ dfrbpq_1 dfrbpq_2
    _46878_ dfrbpq_1 dfrbpq_2
    _46879_ dfrbpq_1 dfrbpq_2
    _46881_ dfrbpq_1 dfrbpq_2
    _32728_ nor2b_1 nor2b_2
    _30678_ nor4_1 nor4_2
    _30729_ nor4_1 nor4_2
    _30764_ nor4_1 nor4_2
    _30797_ nor3_1 nor3_2
    _30808_ nor3_1 nor3_2
    _30818_ nor3_1 nor3_2
    _30828_ nor3_1 nor3_2
    _30839_ nor3_1 nor3_2
    _30850_ nor3_1 nor3_2
    _30860_ nor3_1 nor3_2
    _30869_ nor3_1 nor3_2
    _32439_ nor4_1 nor4_2
    _32562_ nor4_1 nor4_2
    _32569_ nor4_1 nor4_2
    _39185_ nor4_1 nor4_2
    _26980_ nor3_1 nor3_2
    _24026_ buf_2 buf_8
    fanout849 buf_2 buf_8
    _26618_ mux2_1 mux2_2
    _28134_ mux2_1 mux2_2
    _28229_ mux2_1 mux2_2
    _28351_ mux2_1 mux2_2
    _28432_ mux2_1 mux2_2
    _28489_ mux2_1 mux2_2
    _28560_ mux2_1 mux2_2
} {
    set gate [$block findInst $name]
    if {$gate eq "NULL" || [[$gate getMaster] getName] ne "sg13cmos5l_$old"} {
        error "Unexpected driver $name, expected $old"
    }
    set drive_master [[[$gate getMaster] getLib] findMaster sg13cmos5l_$new]
    if {$drive_master eq "NULL"} { error "Missing drive variant $new" }
    set original [pin_map $gate]
    $gate swapMaster $drive_master
    if {[[$gate getMaster] getName] ne "sg13cmos5l_$new" || [pin_map $gate] ne $original} {
        error "Drive change on $name altered connectivity"
    }
    puts "Resized $name from $old to $new with unchanged connections"
}

# 52081838881: these three branches cover 11, 5 and 2 paths below
# +0.500 ns. The fourth source uses the 0.184 pF fanout1387 above.
retap _26974_ _27016_ _27463_ nor2_1 B 230
retap _24231_ _24231_ _25503_ nor2_1 A 130
shortcut _24293_ _24483_ 5 250

# M2: the B inputs on these adjacent OR and NOR gates carry IR[2].
# Reuse the checked local tap at the NOR instead of crossing three buffers.
set adjacent [$block findInst _27463_]
set target [$block findInst _27460_]
if {$adjacent eq "NULL" || $target eq "NULL" ||
    [[[$adjacent findITerm B] getNet] getName] ne [[[[$block findInst _27016_] findITerm X] getNet] getName]} {
    error "IR bit 2 local branch moved"
}
set distance [expr {abs([[$adjacent getBBox] xMin] - [[$target getBBox] xMin]) +
                    abs([[$adjacent getBBox] yMin] - [[$target getBBox] yMin])}]
if {$distance > 10 * [$block getDbUnitsPerMicron]} { error "IR bit 2 sinks no longer adjacent" }
retap _26974_ _27016_ _27460_ or2_1 B 235

# M5, step 49: cumulative Metal3 ratio 221.21 (limit 200) at this input.
# Keep the original driver and all sinks. Add one local discharge path.
set victim [$block findNet _17390_]
set sink [$block findInst _39450_]
if {$victim eq "NULL" || $sink eq "NULL" ||
    [[$sink getMaster] getName] ne "sg13cmos5l_a221oi_1" ||
    [llength [$victim getBTerms]] != 0} { error "M6 antenna target changed" }
set expected {_25165_/X _31794_/A1 _39450_/A1 fanout1604/A}
set pins {}
foreach term [$victim getITerms] {
    lappend pins "[[$term getInst] getName]/[[$term getMTerm] getName]"
}
if {[lsort $pins] ne $expected} { error "Unexpected _17390_ pins: $pins" }
set diode_master [[[$sink getMaster] getLib] findMaster sg13cmos5l_antennanp]
if {$diode_master eq "NULL"} { error "Missing antenna protection cell" }
set diode [odb::dbInst_create $block $diode_master pex_m6_antenna]
foreach pin {VDD VSS A} {
    set net $victim
    if {$pin ne "A"} { set net [[$sink findITerm $pin] getNet] }
    if {$net eq "NULL"} { error "Missing $pin connection for M6" }
    [$diode findITerm $pin] connect $net
    if {[[$diode findITerm $pin] getNet] ne $net} { error "M6 connection failed on $pin" }
}
$diode setOrient [$sink getOrient]
$diode setLocation [[$sink getBBox] xMax] [[$sink getBBox] yMin]
$diode setPlacementStatus PLACED

# H1. Pad only the 44 capture branches below 0.150 ns on M6.
# Do not delay other loads even when a source net fans out.
set h1_targets {
    _47976_ {net3667}
    _47778_ {_00427_}
    _47394_ {_00043_}
    _47777_ {_00426_}
    _47779_ {_00428_}
    _47775_ {_00424_}
    _46887_ {_01323_}
    _46186_ {_00622_}
    _47288_ {_01724_}
    _47011_ {_01447_}
    _46218_ {_00654_}
    _46220_ {_00656_}
    _46188_ {_00624_}
    _47824_ {_00473_}
    _47243_ {_01679_}
    _47814_ {_00463_}
    _47071_ {_01507_}
    _47133_ {_01569_}
    _46179_ {_00615_}
    _46211_ {_00647_}
    _47281_ {_01717_}
    _47968_ {_00017_}
    _47121_ {_01557_}
    _46192_ {_00628_}
    _47790_ {_00439_}
    _46314_ {_00750_}
    _47207_ {_01643_}
    _46221_ {_00657_}
    _47772_ {_00421_}
    _47693_ {_00342_}
    _46189_ {_00625_}
    _46980_ {_01416_}
    _46792_ {_01228_}
    _46180_ {_00616_}
    _46224_ {_00660_}
    _46317_ {_00753_}
    _47214_ {_01650_}
    _46349_ {_00785_}
    _46307_ {_00743_}
    _47786_ {_00435_}
    _47935_ {_00584_}
    _47286_ {_01722_}
    _46212_ {_00648_}
    _47784_ {_00433_}
}
if {[llength $h1_targets] != 88} {error "Expected 44 M6 hold endpoints"}
foreach {reg source} $h1_targets {
    set ff [$block findInst $reg]
    if {$ff eq "NULL" || [[$ff getMaster] getName] ne "sg13cmos5l_dfrbpq_1"} {
        error "H1 unexpected capture cell $reg"
    }
    set entry [$ff findITerm D]
    set oldnet [readback_net $source]
    if {[$entry getNet] ne $oldnet} {
        error "H1 expected $source on $reg/D, found [[$entry getNet] getName]"
    }
    set before [llength [$oldnet getITerms]]
    set master [[[$ff getMaster] getLib] findMaster sg13cmos5l_buf_2]
    if {$master eq "NULL"} {error "Missing H1 buffer"}
    set buffer [odb::dbInst_create $block $master pex_h1$reg]
    set short [odb::dbNet_create $block pex_h1${reg}n]
    $buffer setOrient [$ff getOrient]
    $buffer setLocation [[$ff getBBox] xMax] [[$ff getBBox] yMin]
    $buffer setPlacementStatus PLACED
    $entry disconnect
    [$buffer findITerm A] connect $oldnet
    [$buffer findITerm X] connect $short
    $entry connect $short
    foreach port {VDD VSS} {
        set supply [[$ff findITerm $port] getNet]
        if {$supply eq "NULL"} {error "H1 missing $port on $reg"}
        [$buffer findITerm $port] connect $supply
    }
    if {[llength [$oldnet getITerms]] != $before ||
        [[$buffer findITerm A] getNet] ne $oldnet ||
        [readback_sink $short sg13cmos5l_dfrbpq_1 D] ne $entry ||
        [readback_sink $short sg13cmos5l_buf_2 X] ne [$buffer findITerm X]} {
        error "H1 branch check failed on $reg"
    }
}
puts "H1 checked 44 M6 capture branches"

source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
write_views
