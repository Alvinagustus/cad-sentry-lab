// Desk cable organizer comb - 5 top-entry slots (refined)
// Outer envelope: 80 (X) x 28 (Y) x 20 (Z), resting on Z=0

$fn = 48;

W = 80;      // X
D = 28;      // Y
H = 20;      // Z

wall_t   = 4.0;
floor_t  = 4.0;
back_t   = 4.0;
corner_r = 8.0;   // smoother outer vertical corners (was 6.0)
top_r    = 4.0;   // smoother outer top edges (was 3.0)
eps      = 0.5;

n_slots    = 5;
slot_open  = 5.5;
pocket_d   = 7.5;
pocket_z   = 11.0;
slot_pitch = W / n_slots;

pocket_r = pocket_d / 2;
open_r   = slot_open / 2;
blend_r  = 3.0;
blend_dx = open_r + blend_r;
blend_dz = sqrt(pow(pocket_r + blend_r, 2) - pow(blend_dx, 2));
blend_z  = pocket_z - blend_dz;

// lead-in chamfer at slot top
cham_h = 1.5;   // chamfer height
cham_w = 1.2;   // extra width per side at very top

// M4 countersunk mounting holes (underside)
m4_thru_d  = 4.4;
m4_cbore_d = 8.5;
m4_cbore_h = 2.5;
m4_x       = 10.0;   // inset from each end
m4_y       = D / 2;  // centered in Y

// 2D outer profile in XZ plane
module outer_profile() {
    offset(r = top_r)
    offset(delta = -top_r)
    square([W, H]);
}

// 2D slot cutter profile in XZ plane (with lead-in chamfer)
module slot_profile() {
    // main opening + pocket + blend fillets
    translate([-open_r, pocket_z])
        square([slot_open, H - pocket_z + 5]);
    translate([0, pocket_z]) circle(r = pocket_r);
    translate([ blend_dx, blend_z]) circle(r = blend_r);
    translate([-blend_dx, blend_z]) circle(r = blend_r);
    // lead-in chamfer: trapezoid widening toward the top
    polygon(points = [
        [-open_r,            H - cham_h],
        [ open_r,            H - cham_h],
        [ open_r + cham_w,   H + 1],
        [-open_r - cham_w,   H + 1]
    ]);
}

// Extrude an XZ-plane 2D shape along +Y by depth d.
module extrude_y(d) {
    translate([0, d, 0])
        rotate([90, 0, 0])
        linear_extrude(height = d)
            children();
}

difference() {
    // main body
    extrude_y(D)
        intersection() {
            outer_profile();
            offset(r = corner_r)
            offset(delta = -corner_r)
            square([W, H]);
        }

    // hollow channel: open at +Y (front) and +Z (top)
    translate([wall_t, back_t, floor_t])
        cube([W - 2*wall_t, D - back_t + eps, H - floor_t + eps]);

    // 5 slots with lead-in chamfer, cut through full Y depth
    for (i = [0 : n_slots - 1]) {
        xc = slot_pitch * (i + 0.5);
        translate([xc, -eps, 0])
            rotate([-90, 0, 0])
            linear_extrude(height = D + 2*eps)
                slot_profile();
    }

    // 2x M4 countersunk holes on underside base
    for (sx = [m4_x, W - m4_x]) {
        // through hole
        translate([sx, m4_y, -eps])
            cylinder(h = floor_t + 2*eps, d = m4_thru_d);
        // countersink recess from underside (Z=0 upward)
        translate([sx, m4_y, -eps])
            cylinder(h = m4_cbore_h + eps, d = m4_cbore_d);
    }
}
