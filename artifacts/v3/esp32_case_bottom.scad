// ESP32 compact enclosure - bottom shell (v2: rounded corners, ribs, wider USB)
$fn = 32;
eps = 0.5;

// ---- outer envelope ----
outer_x = 76;
outer_y = 46;
outer_z = 22;
corner_r = 2;      // outer corner rounding (inside envelope)

// ---- walls / floor ----
wall_t = 3;
floor_t = 3;

// ---- USB cutout (through X=0 wall) ----
usb_w = 14;        // along Y
usb_h = 8;         // along Z
usb_zc = 9;        // center height

// ---- PCB standoffs ----
st_od = 6;
st_h = 6;
st_pilot_d = 2.2;
st_pilot_depth = 5;
pcb_span_x = 58;
pcb_span_y = 30;

// ---- ribs ----
rib_w = 2;         // rib thickness
rib_h = 10;        // rib height above floor

// ---- derived ----
inner_x = outer_x - 2*wall_t;   // 70
inner_y = outer_y - 2*wall_t;   // 40
st_x = pcb_span_x/2;            // 29
st_y = pcb_span_y/2;            // 15

// rounded outer profile (2D)
module outer_profile() {
    offset(r = corner_r)
        offset(delta = -corner_r)
            square([outer_x, outer_y], center = false);
}

// inner cavity profile: outer profile inset by wall_t
module inner_profile() {
    offset(r = corner_r - wall_t)
        offset(delta = -(corner_r - wall_t))
            square([outer_x - 2*wall_t, outer_y - 2*wall_t], center = false);
}

module shell() {
    difference() {
        // outer block with rounded corners
        linear_extrude(height = outer_z)
            outer_profile();

        // open top cavity (pierces top by eps)
        translate([wall_t, wall_t, floor_t])
            linear_extrude(height = outer_z - floor_t + eps)
                inner_profile();

        // USB cutout through X=0 wall
        translate([-eps, outer_y/2 - usb_w/2, usb_zc - usb_h/2])
            cube([wall_t + 2*eps, usb_w, usb_h], center = false);

        // standoff pilot holes (blind)
        for (sx = [-1, 1], sy = [-1, 1])
            translate([outer_x/2 + sx*st_x, outer_y/2 + sy*st_y,
                       floor_t + st_h - st_pilot_depth])
                cylinder(h = st_pilot_depth + eps, d = st_pilot_d, center = false);
    }
}

module standoffs() {
    for (sx = [-1, 1], sy = [-1, 1])
        translate([outer_x/2 + sx*st_x, outer_y/2 + sy*st_y, floor_t - eps])
            cylinder(h = st_h + eps, d = st_od, center = false);
}

// vertical ribs: 2 mm wide, from floor up rib_h, embedded into walls by 1 mm
module ribs() {
    z0 = floor_t - eps;
    h  = rib_h + eps;
    emb = 1.0;   // embed into wall
    // ribs parallel to X axis (attach to Y walls)
    for (sy = [-1, 1])
        translate([wall_t + 6, outer_y/2 + sy*(inner_y/2 - rib_w/2) - rib_w/2, z0])
            cube([inner_x - 12, rib_w, h], center = false);
    // ribs parallel to Y axis (attach to X walls)
    for (sx = [-1, 1])
        translate([outer_x/2 + sx*(inner_x/2 - rib_w/2) - rib_w/2, wall_t + 6, z0])
            cube([rib_w, inner_y - 12, h], center = false);
}

// ribs must reach into the walls: extend them outward by emb
module ribs2() {
    z0 = floor_t - eps;
    h  = rib_h + eps;
    emb = 1.0;
    // along X, touching Y walls
    for (sy = [-1, 1])
        translate([wall_t + 6, outer_y/2 + sy*(inner_y/2 + emb) - rib_w/2, z0])
            cube([inner_x - 12, rib_w + emb, h], center = false);
    // along Y, touching X walls
    for (sx = [-1, 1])
        translate([outer_x/2 + sx*(inner_x/2 + emb) - rib_w/2, wall_t + 6, z0])
            cube([rib_w + emb, inner_y - 12, h], center = false);
}

union() {
    shell();
    standoffs();
    ribs2();
}
