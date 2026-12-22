// NEMA 17 L-bracket with side gussets
// Outer envelope: 50 (X) x 50 (Y) x 45 (Z), resting on Z=0
// Base plate: X[0,50] Y[0,50] Z[0,4]
// Faceplate : X[0,50] Y[0,4]  Z[0,45]

$fn = 48;
eps = 0.5;

// ---- parameters ----
base_w   = 50;    // X
base_d   = 50;    // Y
height   = 45;    // Z
plate_t  = 4;     // leg thickness

// NEMA 17 faceplate features
motor_x  = 25;
motor_z  = 23;
pilot_d  = 23;
pitch    = 31;
m3_d     = 3.4;

// base plate slots
slot_w   = 4.5;
slot_len = 12;
slot_x1  = 10;
slot_x2  = 40;
slot_y   = 30;

// gussets
gusset_t = 4;     // thickness in X
gusset_h = 30;    // height along Z (from base top)
gusset_l = 20;    // leg length along Y (from faceplate inner face)

// ---- solid body ----
module body() {
    // base plate
    cube([base_w, base_d, plate_t]);
    // vertical faceplate
    cube([base_w, plate_t, height]);
}

// ---- gussets: right triangle in Y-Z plane, extruded along X ----
// profile: vertical edge at Y=plate_t, horizontal edge at Z=plate_t
module gusset_profile() {
    polygon(points = [
        [plate_t, plate_t],
        [plate_t + gusset_l, plate_t],
        [plate_t, plate_t + gusset_h]
    ]);
}

module gussets() {
    // left gusset: X[0,4]
    translate([0, 0, 0])
        rotate([90, 0, 90])
            linear_extrude(height = gusset_t)
                gusset_profile();
    // right gusset: X[46,50]
    translate([base_w - gusset_t, 0, 0])
        rotate([90, 0, 90])
            linear_extrude(height = gusset_t)
                gusset_profile();
}

// ---- cutters ----
module faceplate_cuts() {
    translate([motor_x, -eps, motor_z])
        rotate([-90, 0, 0])
            cylinder(h = plate_t + 2*eps, d = pilot_d);

    for (dx = [-pitch/2, pitch/2], dz = [-pitch/2, pitch/2])
        translate([motor_x + dx, -eps, motor_z + dz])
            rotate([-90, 0, 0])
                cylinder(h = plate_t + 2*eps, d = m3_d);
}

module base_slots() {
    for (sx = [slot_x1, slot_x2])
        translate([sx, slot_y, -eps])
            hull() {
                translate([0, -(slot_len - slot_w)/2, 0])
                    cylinder(h = plate_t + 2*eps, d = slot_w);
                translate([0,  (slot_len - slot_w)/2, 0])
                    cylinder(h = plate_t + 2*eps, d = slot_w);
            }
}

difference() {
    union() {
        body();
        gussets();
    }
    faceplate_cuts();
    base_slots();
}
