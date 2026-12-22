// ESP32 PCB Enclosure - Bottom Shell (refined)
// Outer: 76 x 46 x 22 mm, open top cavity, 2mm outer corner rounding

// ---- Parameters ----
outer_x   = 76.0;
outer_y   = 46.0;
outer_z   = 22.0;
wall_t    = 3.0;
floor_t   = 3.0;
corner_r  = 2.0;
eps       = 0.5;

// USB cutout
usb_w     = 14.0;   // along Y
usb_h     = 8.0;    // along Z
usb_zc    = 9.0;    // center height

// Standoffs
so_od     = 6.0;
so_h      = 6.0;
so_pilot_d= 2.2;
so_pilot_depth = 5.0;
so_pitch_x = 58.0;
so_pitch_y = 30.0;

// Ribs
rib_w     = 2.0;    // rib thickness
rib_h     = 8.0;    // rib height above floor

$fn = 40;

// ---- Rounded outer profile (2D) ----
module rounded_rect(w, d, r) {
    hull() {
        translate([r, r])       circle(r=r, $fn=32);
        translate([w-r, r])     circle(r=r, $fn=32);
        translate([r, d-r])     circle(r=r, $fn=32);
        translate([w-r, d-r])   circle(r=r, $fn=32);
    }
}

// Inner cavity profile (rounded, offset inward by wall_t)
module inner_rect(w, d, r) {
    hull() {
        translate([r, r])       circle(r=r, $fn=32);
        translate([w-r, r])     circle(r=r, $fn=32);
        translate([r, d-r])     circle(r=r, $fn=32);
        translate([w-r, d-r])   circle(r=r, $fn=32);
    }
}

// ---- Main body ----
difference() {
    // Outer shell with rounded corners
    linear_extrude(height=outer_z)
        rounded_rect(outer_x, outer_y, corner_r);

    // Inner cavity (open top), rounded inner corners
    translate([0, 0, floor_t])
        linear_extrude(height=outer_z - floor_t + eps)
            translate([wall_t, wall_t])
                inner_rect(outer_x - 2*wall_t, outer_y - 2*wall_t, corner_r);

    // USB cutout through X=0 wall
    translate([-eps, outer_y/2 - usb_w/2, usb_zc - usb_h/2])
        cube([wall_t + 2*eps, usb_w, usb_h], center=false);

    // Standoff pilot holes (blind)
    for (sx = [-so_pitch_x/2, so_pitch_x/2])
        for (sy = [-so_pitch_y/2, so_pitch_y/2])
            translate([outer_x/2 + sx, outer_y/2 + sy, floor_t + so_h - so_pilot_depth])
                cylinder(h = so_pilot_depth + eps, d = so_pilot_d, center=false);
}

// ---- Standoffs (fused into floor) ----
for (sx = [-so_pitch_x/2, so_pitch_x/2])
    for (sy = [-so_pitch_y/2, so_pitch_y/2])
        translate([outer_x/2 + sx, outer_y/2 + sy, floor_t - eps])
            cylinder(h = so_h + eps, d = so_od, center=false);

// ---- Internal vertical ribs (2mm wide, between corners and floor) ----
// Ribs run along inner walls, fused into floor and wall.
// Inner cavity bounds: x in [wall_t, outer_x-wall_t], y in [wall_t, outer_y-wall_t]
// Place ribs on all four inner walls, centered between corner regions.
rib_len = 20.0;  // rib length along wall

// Ribs on +Y and -Y inner walls (run along X)
for (ry = [wall_t, outer_y - wall_t - rib_w])
    translate([outer_x/2 - rib_len/2, ry, floor_t - eps])
        cube([rib_len, rib_w, rib_h + eps], center=false);

// Ribs on +X and -X inner walls (run along Y)
for (rx = [wall_t, outer_x - wall_t - rib_w])
    translate([rx, outer_y/2 - rib_len/2, floor_t - eps])
        cube([rib_w, rib_len, rib_h + eps], center=false);
