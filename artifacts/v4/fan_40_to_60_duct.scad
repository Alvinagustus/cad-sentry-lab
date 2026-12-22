// 60mm -> 40mm axial fan transition duct (v5)
// Outer envelope: exactly 60 x 60 x 30 mm, base at Z=0
$fn = 48;
eps = 0.5;

// ---- Bottom flange (Z 0..5) ----
bot_w      = 60.0;
bot_r      = 4.0;
bot_t      = 5.0;
bot_bore   = 56.0;
bot_pitch  = 50.0;
bot_hole   = 4.4;

// ---- Top flange (Z 25..30) ----
top_w      = 40.0;
top_r      = 3.0;
top_t      = 5.0;
top_z0     = 30.0 - top_t;   // 25
top_bore   = 37.0;
top_pitch  = 32.0;
top_hole   = 3.4;

// ---- Loft ----
loft_z0    = 0.0;
loft_z1    = 30.0;
wall       = 2.5;

// Exact rounded square via hull of 4 corner cylinders
module rrect(w, r) {
    h = w / 2 - r;
    hull() {
        for (sx = [-1, 1], sy = [-1, 1])
            translate([sx * h, sy * h]) circle(r = r);
    }
}

// Outer loft: hull of bottom & top rounded squares
module outer_loft() {
    hull() {
        translate([0, 0, loft_z0])
            linear_extrude(height = 0.01) rrect(bot_w, bot_r);
        translate([0, 0, loft_z1 - 0.01])
            linear_extrude(height = 0.01) rrect(top_w, top_r);
    }
}

// Single continuous cone airway, open at both ends
module inner_airway() {
    hull() {
        translate([0, 0, -1.0])
            cylinder(h = 0.01, d = bot_bore);
        translate([0, 0, 31.0 - 0.01])
            cylinder(h = 0.01, d = top_bore);
    }
}

// Flange plates with thickened edges: inward boss rings inside envelope
module flanges() {
    linear_extrude(height = bot_t) rrect(bot_w, bot_r);
    difference() {
        cylinder(h = bot_t, d = bot_bore + 2 * 2.5);
        translate([0, 0, -1.0])
            cylinder(h = bot_t + 2.0, d = bot_bore);
    }
    translate([0, 0, top_z0])
        linear_extrude(height = top_t) rrect(top_w, top_r);
    difference() {
        translate([0, 0, top_z0])
            cylinder(h = top_t, d = top_bore + 2 * 2.0);
        translate([0, 0, top_z0 - 1.0])
            cylinder(h = top_t + 2.0, d = top_bore);
    }
}

difference() {
    // clip everything to the exact 60x60x30 envelope
    intersection() {
        union() {
            flanges();
            outer_loft();
        }
        translate([-30, -30, 0]) cube([60, 60, 30]);
    }
    // ---- continuous unobstructed airway ----
    inner_airway();

    // ---- bottom M4 holes ----
    for (sx = [-1, 1], sy = [-1, 1])
        translate([sx * bot_pitch / 2, sy * bot_pitch / 2, -eps])
            cylinder(h = bot_t + 2 * eps, d = bot_hole);

    // ---- top M3 holes ----
    for (sx = [-1, 1], sy = [-1, 1])
        translate([sx * top_pitch / 2, sy * top_pitch / 2, top_z0 - eps])
            cylinder(h = top_t + 2 * eps, d = top_hole);
}
