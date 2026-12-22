// 60mm -> 40mm axial fan transition duct (v2)
// Bounding box: 60 x 60 x 30 mm, resting on Z=0

$fn = 48;

// ---- Global envelope ----
total_h   = 30.0;
base_w    = 60.0;
top_w     = 40.0;
flange_t  = 5.0;   // bottom 0..5, top 25..30
eps       = 0.5;

// ---- Bottom flange ----
bot_bore  = 56.0;
bot_corner_r = 6.0;
bot_pitch = 50.0;
bot_hole_d = 4.4;

// ---- Top flange ----
top_bore  = 37.0;
top_corner_r = 4.0;
top_pitch = 32.0;
top_hole_d = 3.4;

// ---- Loft ----
loft_z0 = flange_t;              // 5
loft_z1 = total_h - flange_t;    // 25

module rrect(w, r) {
    offset(r = r) square([w - 2*r, w - 2*r], center = true);
}

// ---- Outer solid ----
module outer_solid() {
    linear_extrude(height = flange_t)
        rrect(base_w, bot_corner_r);
    hull() {
        translate([0,0,loft_z0 - eps])
            linear_extrude(height = eps)
                rrect(base_w, bot_corner_r);
        translate([0,0,loft_z1])
            linear_extrude(height = eps)
                rrect(top_w, top_corner_r);
    }
    translate([0,0,loft_z1])
        linear_extrude(height = flange_t)
            rrect(top_w, top_corner_r);
}

// ---- Inner airway: single continuous cone from 56 (z=0) to 37 (z=30) ----
// One hull spanning the full height guarantees an unobstructed open loft.
module inner_void() {
    hull() {
        translate([0,0,-eps])
            cylinder(h = eps, d = bot_bore);
        translate([0,0,total_h])
            cylinder(h = eps, d = top_bore);
    }
}

// ---- Mount holes ----
module mount_holes() {
    for (sx = [-1,1], sy = [-1,1])
        translate([sx*bot_pitch/2, sy*bot_pitch/2, -eps])
            cylinder(h = flange_t + 2*eps, d = bot_hole_d);
    for (sx = [-1,1], sy = [-1,1])
        translate([sx*top_pitch/2, sy*top_pitch/2, loft_z1 - eps])
            cylinder(h = flange_t + 2*eps, d = top_hole_d);
}

// ---- Thickened flange edge lips (added material, inside envelope) ----
// Small raised rim on each flange face to stiffen the thin edge.
module flange_lips() {
    // bottom lip: ring just inside the outer edge, raised 1.5 mm
    translate([0,0,flange_t - eps])
        linear_extrude(height = 1.5 + eps)
            difference() {
                rrect(base_w, bot_corner_r);
                offset(r = -3.0) rrect(base_w, bot_corner_r);
            }
    // top lip: ring just inside the outer edge, raised 1.5 mm downward
    translate([0,0,loft_z1 - 1.5])
        linear_extrude(height = 1.5 + eps)
            difference() {
                rrect(top_w, top_corner_r);
                offset(r = -3.0) rrect(top_w, top_corner_r);
            }
}

difference() {
    union() {
        outer_solid();
        flange_lips();
    }
    inner_void();
    mount_holes();
}
