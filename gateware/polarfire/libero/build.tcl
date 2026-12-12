# build.tcl: synthesis, place and route, and timing of pf_rx_top (the 75.50
# receive chain) on a PolarFire SoC die. Run by ../Makefile in build/<name>/:
#
#   libero SCRIPT:build.tcl "SCRIPT_ARGS:<die> <package> <speed> <NR> <stage> <rtl dir> <polarfire dir>"
#
# stage is synth (synthesis only) or pnr (synthesis, place and route, timing).
# The HL2 sources are included from the source tree (radio.v excepted: see the Makefile), so their `include files and ROM
# images resolve from the source tree.

lassign $argv die pkg speed nr stage rtl pf

set prj  pf_rx
set top  pf_rx_top
file delete -force ./$prj
new_project -name $prj -location ./$prj -family PolarFireSoC -die $die -package $pkg \
    -die_voltage 1.0 -speed $speed -part_range EXT -hdl VERILOG
project_settings -verilog_mode SYSTEM_VERILOG

set r $rtl/radio_openhpsdr1
set n $rtl/nco
# The PLL: 76.8 MHz in, clk (76.8) and clk_2x (153.6) out, edge-aligned, as a
# real board would make them from the AD9866's clock.
create_and_configure_core -core_vlnv {Actel:SgCore:PF_CCC:*} -component_name {pf_rx_ccc} -params {\
    "PLL_IN_FREQ_0:76.8" \
    "GL0_0_IS_USED:true" "GL0_0_OUT_FREQ:76.8" "GL0_0_PLL_PHASE:0" \
    "GL1_0_IS_USED:true" "GL1_0_OUT_FREQ:153.6" "GL1_0_PLL_PHASE:0" \
    "GL2_0_IS_USED:false" "GL3_0_IS_USED:false" \
    "PLL_VCO_MODE_0:MIN_JITTER" }

# hl2_rx.v (made by the Makefile) holds the 75.50 macros and includes the HL2 sources.
foreach f [list $pf/rtl/pf_rx_top.v [file normalize ./hl2_rx.v]] { create_links -hdl_source $f }
build_design_hierarchy
set_root -module "$top\::work"

# Synplify also gets the macros (as hl2_rx.v defines them), the include path
# (Synplify reads the NCO's $readmemb ROM images from rtl/nco through it) and NR.
set fh [open ./synplify_opts.tcl w]
puts $fh "set_option -hdl_define -set \"CIC_SHARED=1 CIC_FIR=1 CIC_N6=1 CIC_FIR_HB=1\""
puts $fh "set_option -include_path \"$rtl;$r;$n\""
puts $fh "set_option -hdl_param -set NR $nr"
close $fh
configure_tool -name {SYNTHESIZE} -params "SYNPLIFY_TCL_FILE:[file normalize ./synplify_opts.tcl]" -params {ROM_TO_LOGIC:false}

# The clocks come from the PLL's own constraints: derive_constraints_sdc writes
# them (76.8 MHz at clk_ref, and both PLL outputs) to <top>_derived_constraints.sdc.
derive_constraints_sdc
set c ./$prj/constraint/${top}_derived_constraints.sdc
foreach tool {SYNTHESIZE PLACEROUTE VERIFYTIMING} {
    organize_tool_files -tool $tool -file $c -module "$top\::work" -input_type {constraint}
}

# Timing-driven placement, and the router fixes hold (the clk -> clk_2x
# crossings into the NCOs need it).
configure_tool -name {PLACEROUTE} -params {TDPR:true} -params {REPAIR_MIN_DELAY:true}

if {[catch {run_tool -name {SYNTHESIZE}} err]} { puts "BUILD SYNTHESIZE failed: $err"; save_project; exit 1 }
puts "BUILD SYNTHESIZE ok"
if {$stage eq "pnr"} {
    if {[catch {run_tool -name {PLACEROUTE}} err]} { puts "BUILD PLACEROUTE failed: $err"; save_project; exit 1 }
    puts "BUILD PLACEROUTE ok"
    if {[catch {run_tool -name {VERIFYTIMING}} err]} { puts "BUILD VERIFYTIMING failed: $err" } else { puts "BUILD VERIFYTIMING ok" }
}
save_project
puts "BUILD finished"
