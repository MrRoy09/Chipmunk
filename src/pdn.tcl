# Power grid for a tile with kit SRAM blocks.
# The first part is LibreLane 3.1.0rc1's scripts/openroad/common/pdn_cfg.tcl (Apache-2.0) cut
# down to what a Tiny Tapeout IHP tile uses: Metal4 stripes only, no ring. The stock script ends
# with a grid for blocks that joins Metal4 to TopMetal1. A tile may not use TopMetal1, so that
# grid is empty and the step fails (PDN-0232, PDN-0233; trial 1).
#
# Trial 2 gave each block its own Metal4 stripes on top of its supply columns: pdngen drops them,
# because the block's own Metal4 is in the way, and fails the same way.
#
# Trial 3 (the method thomasgilbert481/tt_um_loom and TeslaCoilerOW describe): let the tile's
# stripes run through the block, lined up with its supply columns.
# In the block (RM_IHPSG13_1P_64x16_c2.lef) a VDD! column and the VSS! column next to it are
# 5.62 um apart and 2.81 wide; the pattern repeats every 11.24 um, with a break in the middle.

source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
source $::env(SCRIPTS_DIR)/openroad/common/set_global_connections.tcl
set_global_connections

set_voltage_domain -name CORE -power $::env(VDD_NET) -ground $::env(GND_NET)

define_pdn_grid -name stdcell_grid -starts_with POWER -voltage_domain CORE -pins $::env(PDN_VERTICAL_LAYER)
add_pdn_stripe -grid stdcell_grid -layer $::env(PDN_VERTICAL_LAYER) -width $::env(PDN_VWIDTH) \
    -pitch $::env(PDN_VPITCH) -offset $::env(PDN_VOFFSET) -spacing $::env(PDN_VSPACING) -starts_with POWER
add_pdn_stripe -grid stdcell_grid -layer $::env(PDN_RAIL_LAYER) -width $::env(PDN_RAIL_WIDTH) -followpins
add_pdn_connect -grid stdcell_grid -layers "$::env(PDN_RAIL_LAYER) $::env(PDN_VERTICAL_LAYER)"

# Trial 3: no grid for the blocks. pdngen cuts the tile's stripes around every instance that is
# FIXED, but refuses to start unless every block is FIXED (PDN-0234, PDN-0235). So this replaces
# the pdngen command that LibreLane calls next with its own steps, and marks the blocks PLACED
# only while the stripes are drawn.
#
# Placement rule this needs, found by trial (9 to 12): pdngen keeps a stripe over a block only
# if cell rows are left between the block and the tile's top or bottom edge, outside the block's
# 10 um halo. Three rows (two rails of each supply) are enough; one row is not; two were not
# tried. With fewer, the stripe starts at the first rail past the block, with trimming on or off.
# So a block's bottom edge is at y >= 26.46 and its top edge at y <= 684.28 in an 8x4 tile.
proc pdngen { args } {
    set blocks {}
    foreach inst [[ord::get_db_block] getInsts] {
        if { [[$inst getMaster] isBlock] } { lappend blocks $inst [$inst getPlacementStatus] }
    }
    pdn::check_design_state
    pdn::check_setup
    foreach { inst was } $blocks { $inst setPlacementStatus PLACED }
    pdn::build_grids [expr { [lsearch $args -skip_trim] < 0 }]
    foreach { inst was } $blocks { $inst setPlacementStatus $was }
    pdn::write_to_db 1 ""
    pdn::reset_shapes
}
