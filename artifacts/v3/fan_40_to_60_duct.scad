// 60mm -> 40mm axial fan transition duct
// Bounding box: 60 x 60 x 30 mm, base at Z=0
$fn = 48;
eps = 0.5;

total_h   = 30.0;
base_w    = 60.0;
base_d    = 60.0;

// bottom flange (Z 0..5)
bot_fl_t   = 5.0;
bot_corner = 4.0;
bot_bore   = 56.0;
bot_pitch  = 50.0;
bot_hole   = 4.4;

// top flange (Z 25..30)
top_fl_t   = 5.0;
top_w      = 40.0;
top_d      = 40.0;
top_corner = 3.5;
top_bore   = 37.0;
top_pitch  = 32.0;
top_hole   = 3.4;

// duct
duct_z0    = 4.0;
duct_z1    = 26.0;
out_bot_d  = bot_bore + 2.0;   // 58
out_top_d  = top_bore + 2.0;   // 39

module rrect(w, d, r) {
    offset(r = r) offset(delta = -r) square([w, d], center = true);
}

difference() {
    union() {
        linear_extrude(height = bot_fl_t)
            rrect(base_w, base_d, bot_corner);

        translate([0, 0, total_h - top_fl_t])
            linear_extrude(height = top_fl_t)
                rrect(top_w, top_d, top_corner);

        hull() {
            translate([0, 0, duct_z0])
                cylinder(h = 0.01, d = out_bot_d);
            translate([0, 0, duct_z1])
                cylinder(h = 0.01, d = out_top_d);
        }
    }

    // straight bore through bottom flange (56)
    translate([0, 0, -eps])
        cylinder(h = bot_fl_t + 2 * eps, d = bot_bore);

    // straight bore through top flange (37)
    translate([0, 0, total_h - top_fl_t - eps])
        cylinder(h = top_fl_t + 2 * eps, d = top_bore);

    // continuous inner cone through duct zone: 56 at Z=5 -> 37 at Z=25
    hull() {
        translate([0, 0, bot_fl_t - eps])
            cylinder(h = 0.01, d = bot_bore);
        translate([0, 0, total_h - top_fl_t + eps])
            cylinder(h = 0.01, d = top_bore);
    }

    // 4x M4 bottom mount holes
    for (sx = [-1, 1], sy = [-1, 1])
        translate([sx * bot_pitch / 2, sy * bot_pitch / 2, -eps])
            cylinder(h = bot_fl_t + 2 * eps, d = bot_hole);

    // 4x M3 top mount holes
    for (sx = [-1, 1], sy = [-1, 1])
        translate([sx * top_pitch / 2, sy * top_pitch / 2, total_h - top_fl_t - eps])
            cylinder(h = top_fl_t + 2 * eps, d = top_hole);
}
