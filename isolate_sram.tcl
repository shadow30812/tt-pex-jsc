# Apply after hold repair. New synthesis changes instance identities, so
# inspect live SRAM nets and their pin spans instead of reusing M6 ECOs.
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
read_current_odb
set block [ord::get_db_block]
set count 0
set checked 0
set seen {}
foreach cell [$block getInsts] {
    if {[[$cell getMaster] getName] ne "RM_IHPSG13_1P_64x16_c2"} { continue }
    foreach term [$cell getITerms] {
        set pin [[$term getMTerm] getName]
        if {![regexp {^A_(DIN|DOUT|ADDR)\[} $pin]} { continue }
        incr checked
        set net [$term getNet]
        if {$net eq "NULL" || [llength [$net getBTerms]]} { error "Invalid SRAM net at $pin" }
        if {[dict exists $seen [$net getName]]} { continue }
        set xs {}
        set ys {}
        set drivers {}
        foreach endpoint [$net getITerms] {
            lassign [$endpoint getAvgXY] valid x y
            if {!$valid} { error "Missing pin coordinates on [$net getName]" }
            lappend xs $x
            lappend ys $y
            if {[[$endpoint getMTerm] getIoType] eq "OUTPUT"} { lappend drivers $endpoint }
        }
        if {[llength $drivers] != 1} { error "Expected one driver on [$net getName]" }
        set driver [lindex $drivers 0]
        set type [[[$driver getInst] getMaster] getName]
        set span [expr {([tcl::mathfunc::max {*}$xs] - [tcl::mathfunc::min {*}$xs] +
                         [tcl::mathfunc::max {*}$ys] - [tcl::mathfunc::min {*}$ys]) /
                         [$block getDbUnitsPerMicron]}]
        if {[string match A_DOUT* $pin]} {
            if {$span < 260} { continue }
        } elseif {$span < 240 || [regexp {^sg13cmos5l_buf_(4|8|16)$} $type]} {
            continue
        }
        dict set seen [$net getName] 1
        incr count
        set master [[[[$driver getInst] getMaster] getLib] findMaster sg13cmos5l_buf_4]
        if {$master eq "NULL"} {
            foreach lib [[ord::get_db] getLibs] {
                set master [$lib findMaster sg13cmos5l_buf_4]
                if {$master ne "NULL"} { break }
            }
        }
        if {$master eq "NULL"} { error "Missing isolation buffer" }
        set buf [odb::dbInst_create $block $master pex_sram_buf_$count]
        set stub [odb::dbNet_create $block pex_sram_stub_$count]
        lassign [$driver getAvgXY] ok x y
        if {$driver eq $term} { set y [[$cell getBBox] yMax] }
        $buf setLocation $x $y
        $buf setPlacementStatus PLACED
        set loads [llength [$net getITerms]]
        $driver disconnect
        $driver connect $stub
        foreach {port wire} [list A $stub X $net VDD [$block findNet VPWR] VSS [$block findNet VGND]] {
            if {$wire eq "NULL"} { error "Missing $port net" }
            [$buf findITerm $port] connect $wire
            if {[[[$buf findITerm $port] getNet] getName] ne [$wire getName]} { error "Connection failed" }
        }
        if {[llength [$stub getITerms]] != 2 || [llength [$net getITerms]] != $loads} {
            error "Load count changed"
        }
        puts "SRAM buffer $count [$cell getName]/$pin $type span $span um net [$net getName]"
    }
}
if {$checked != 76} { error "Unexpected SRAM pin count $checked" }
puts "SRAM isolation $count buffers for $checked pins"
source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
write_views
