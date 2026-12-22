// 60mm -> 40mm axial fan transition duct (v3)
// Outer envelope: exactly 60 x 60 x 30 mm, base at Z=0
$fn = 48;
eps = 0.5;

// ---- bottom flange ----
base_w      = 60;
base_h      = 5;
base_bore   = 56;
base_pitch  = 50;
base_hole   = 4.4;
base_corner = 6;
base_rim_w  = 2.0;   // rim ring width (inside 60x60 footprint)
base_rim_h  = 1.0;   // rim height above plate

// ---- top flange ----
top_w       = 40;
top_h       = 5;
top_z0      = 30 - top_h;
top_bore    = 37;
top_pitch   = 32;
top_hole    = 3.4;
top_corner  = 4;
top_rim_w   = 1.5;
top_rim_h   = 1.0;

// ---- loft ----
loft_bot_w  = 56;
loft_top_w  = top_w;

module rrect(w, r) {
    offset(r = r) offset(delta = -r) square([w, w], center = true);
}

// bottom flange: 60x60 plate + rim ring hugging the airway, clipped to footprint
module bottom_flange() {
    linear_extrude(height = base_h) rrect(base_w, base_corner);
    intersection() {
        translate([0, 0, base_h - 0.5])
            linear_extrude(height = base_rim_h + 0.5)
                difference() {
                    circle(d = base_bore + 2 * base_rim_w);
                    circle(d = base_bore);
                }
        // keep rim strictly inside the 60x60 rounded footprint
        linear_extrude(height = base_h + base_rim_h + 1)
            rrect(base_w, base_corner);
    }
}

// top flange: 40x40 plate + rim ring, clipped to footprint
module top_flange() {
    translate([0, 0, top_z0]) linear_extrude(height = top_h) rrect(top_w, top_corner);
    intersection() {
        translate([0, 0, top_z0 - 0.5])
            linear_extrude(height = top_rim_h + 0.5)
                difference() {
                    circle(d = top_bore + 2 * top_rim_w);
                    circle(d = top_bore);
                }
        translate([0, 0, top_z0 - 1])
            linear_extrude(height = top_h + top_rim_h + 2)
                rrect(top_w, top_corner);
    }
}

// outer loft, clipped to Z 0..30
module loft_outer() {
    intersection() {
        hull() {
            translate([0, 0, 0]) linear_extrude(height = 0.01) rrect(loft_bot_w, base_corner);
            translate([0, 0, 30]) linear_extrude(height = 0.01) rrect(loft_top_w, top_corner);
        }
        translate([0, 0, 15]) cube([80, 80, 30], center = true);
    }
}

// inner airway: single continuous cone, over-extended past both faces
module loft_inner() {
    hull() {
        translate([0, 0, -1]) cylinder(h = 0.01, d = base_bore);
        translate([0, 0, 31]) cylinder(h = 0.01, d = top_bore);
    }
}

module base_holes() {
    for (sx = [-1, 1], sy = [-1, 1])
        translate([sx * base_pitch / 2, sy * base_pitch / 2, -eps])
            cylinder(h = base_h + 2 * eps, d = base_hole);
}

module top_holes() {
    for (sx = [-1, 1], sy = [-1, 1])
        translate([sx * top_pitch / 2, sy * top_pitch / 2, top_z0 - eps])
            cylinder(h = top_h + 2 * eps, d = top_hole);
}

difference() {
    union() {
        bottom_flange();
        top_flange();
        loft_outer();
    }
    loft_inner();
    base_holes();
    top_holes();
}
