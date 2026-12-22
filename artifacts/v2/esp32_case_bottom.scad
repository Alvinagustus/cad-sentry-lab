// ESP32 compact enclosure - bottom shell (v2)
// Outer: 76 x 46 x 22 mm, open top, 3 mm walls, 3 mm floor,
// 2 mm outer corner rounding, 2 mm internal vertical ribs,
// USB cutout 14 x 8 mm, 4 fused standoffs.

// ---- parameters ----
outer_x   = 76;
outer_y   = 46;
outer_z   = 22;
wall_t    = 3;
floor_t   = 3;
corner_r  = 2;       // outer corner rounding

usb_w     = 14;      // cutout width (along Y)
usb_h     = 8;       // cutout height (along Z)
usb_zc    = 9;       // cutout center height

stand_od  = 6;
stand_h   = 6;       // above floor
pilot_d   = 2.2;
pilot_dep = 5;
span_x    = 58;      // standoff rectangle
span_y    = 30;

rib_w     = 2;       // rib thickness
rib_h     = 8;       // rib height above floor
rib_len   = 10;      // rib length along wall

eps       = 0.5;
$fn       = 48;

// ---- derived ----
inner_x = outer_x - 2*wall_t;   // 70
inner_y = outer_y - 2*wall_t;   // 40
cav_h   = outer_z - floor_t;    // 19

// rounded outer profile (2D), extruded to full height
module outer_body() {
    linear_extrude(height = outer_z)
        offset(r = corner_r, $fn = 32)
            offset(delta = -corner_r)
                square([outer_x, outer_y]);
}

module shell() {
    difference() {
        outer_body();
        // open top cavity
        translate([wall_t, wall_t, floor_t])
            cube([inner_x, inner_y, cav_h + eps], center = false);
        // USB cutout through X=0 wall
        translate([-eps, outer_y/2 - usb_w/2, usb_zc - usb_h/2])
            cube([wall_t + 2*eps, usb_w, usb_h], center = false);
    }
}

module standoffs() {
    for (sx = [-1, 1], sy = [-1, 1]) {
        translate([outer_x/2 + sx*span_x/2, outer_y/2 + sy*span_y/2, 0])
        difference() {
            translate([0, 0, floor_t - eps])
                cylinder(h = stand_h + eps, d = stand_od, center = false);
            translate([0, 0, floor_t + stand_h - pilot_dep])
                cylinder(h = pilot_dep + eps, d = pilot_d, center = false);
        }
    }
}

// internal vertical ribs: 2 mm thick, 8 mm tall, 10 mm long,
// centered on each wall, penetrating 0.5 mm into the wall
module ribs() {
    z0 = floor_t - eps;
    h  = rib_h + eps;
    // long walls (X direction), at y = wall_t and y = outer_y - wall_t
    for (yy = [wall_t, outer_y - wall_t])
        translate([outer_x/2 - rib_len/2, yy - rib_w/2, z0])
            cube([rib_len, rib_w, h]);
    // short walls (Y direction), at x = wall_t and x = outer_x - wall_t
    for (xx = [wall_t, outer_x - wall_t])
        translate([xx - rib_w/2, outer_y/2 - rib_len/2, z0])
            cube([rib_w, rib_len, h]);
}

union() {
    shell();
    standoffs();
    ribs();
}
