// ESP32 compact enclosure - bottom shell (v7)
// Units: mm. Base on Z=0, open top cavity.

/* ---------- Parameters ---------- */
outer_x   = 76.0;
outer_y   = 46.0;
height    = 22.0;
wall_t    = 3.0;
floor_t   = 3.0;
corner_r  = 2.0;

// USB cutout (through X=0 wall)
usb_w     = 14.0;
usb_h     = 8.0;
usb_zc    = 9.0;

// PCB standoffs
st_od     = 6.0;
st_h      = 6.0;
st_pilot_d= 2.2;
st_pilot_dep = 5.0;
st_pitch_x = 58.0;
st_pitch_y = 30.0;

// Internal ribs
rib_w     = 2.0;
rib_h     = 8.0;
rib_len   = 6.0;

eps = 0.5;
$fn = 40;

/* ---------- Derived ---------- */
cav_x = outer_x - 2*wall_t;
cav_y = outer_y - 2*wall_t;
st_x  = st_pitch_x/2;
st_y  = st_pitch_y/2;

module shell_2d() {
    offset(r = corner_r)
        offset(delta = -corner_r)
            square([outer_x, outer_y]);
}

module standoff(px, py) {
    translate([px, py, floor_t - eps])
        cylinder(h = st_h + eps, d = st_od);
}

module pilot(px, py) {
    translate([px, py, floor_t + st_h - st_pilot_dep])
        cylinder(h = st_pilot_dep + eps, d = st_pilot_d);
}

// Rib on a Y wall: extends inward from inner face, centered in X
module rib_y(y_inner, dir) {
    translate([outer_x/2 - rib_len/2, y_inner - dir*eps, floor_t - eps])
        cube([rib_len, rib_w + eps, rib_h + eps]);
}

// Rib on an X wall: extends inward from inner face, centered in Y
module rib_x(x_inner, dir) {
    translate([x_inner - dir*eps, outer_y/2 - rib_len/2, floor_t - eps])
        cube([rib_w + eps, rib_len, rib_h + eps]);
}

difference() {
    union() {
        linear_extrude(height = height)
            shell_2d();

        rib_y(wall_t, -1);
        rib_y(outer_y - wall_t, +1);
        rib_x(wall_t, -1);
        rib_x(outer_x - wall_t, +1);

        for (sx = [-1, 1], sy = [-1, 1])
            standoff(sx*st_x, outer_y/2 + sy*st_y);
    }

    // Open top cavity
    translate([wall_t, wall_t, floor_t])
        cube([cav_x, cav_y, height - floor_t + eps]);

    // USB cutout through X=0 wall
    translate([-eps, outer_y/2 - usb_w/2, usb_zc - usb_h/2])
        cube([wall_t + 2*eps, usb_w, usb_h]);

    for (sx = [-1, 1], sy = [-1, 1])
        pilot(sx*st_x, outer_y/2 + sy*st_y);
}
