// Desk cable organizer comb - 5 top-entry slots
// Outer envelope: 80 (X) x 28 (Y) x 20 (Z), base on Z=0

$fn = 64;

W          = 80;
D          = 28;
H          = 20;
eps        = 0.5;

n_slots    = 5;
slot_pitch = 15.0;
slot_open  = 5.5;
pocket_d   = 7.5;
pocket_r   = pocket_d/2;
pocket_z   = 9.0;
corner_r   = 5.0;    // smoother outer profile corners
y_corner_r = 4.0;    // smoother Y-direction edge rounding
lead_in    = 1.0;    // top-of-slot lead-in chamfer

// M4 countersunk mounting holes (underside)
m4_hole_d  = 4.4;
m4_csk_d   = 8.5;
m4_csk_dep = 2.5;
m4_x       = 6.0;    // inset from each end
m4_y       = D/2;

module rounded_rect(w, h, r) {
    offset(r = r) offset(delta = -r) square([w, h], center = false);
}

// Profile in XY: X = width, Y = height (0..H)
module slot_profile() {
    union() {
        translate([0, pocket_z]) circle(r = pocket_r);
        hull() {
            translate([0, pocket_z]) circle(r = pocket_r);
            translate([0, H + eps]) square([slot_open, 0.6], center = true);
        }
        // lead-in chamfer: widen the mouth near the top surface
        hull() {
            translate([0, H - lead_in]) square([slot_open, 0.01], center = true);
            translate([0, H + eps]) square([slot_open + 2*lead_in, 0.01], center = true);
        }
    }
}

module body_2d() {
    difference() {
        rounded_rect(W, H, corner_r);
        for (i = [0 : n_slots - 1]) {
            x = (i - (n_slots - 1)/2) * slot_pitch;
            translate([W/2 + x, 0]) slot_profile();
        }
    }
}

// rotate([90,0,0]): profile X->X, profile Y->+Z, extrusion Z->-Y.
module body_3d() {
    translate([0, D, 0])
        rotate([90, 0, 0])
            linear_extrude(height = D, center = false)
                body_2d();
}

module xy_mask() {
    linear_extrude(height = H + 2*eps)
        rounded_rect(W, D, y_corner_r);
}

module m4_holes() {
    for (sx = [m4_x, W - m4_x]) {
        // through hole
        translate([sx, m4_y, -eps])
            cylinder(h = H + 2*eps, d = m4_hole_d);
        // countersink recess from underside
        translate([sx, m4_y, -eps])
            cylinder(h = m4_csk_dep + eps, d = m4_csk_d);
    }
}

difference() {
    intersection() {
        body_3d();
        translate([0, 0, -eps]) xy_mask();
    }
    m4_holes();
}
