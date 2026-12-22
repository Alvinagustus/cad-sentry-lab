// NEMA 17 L-bracket with side gusset ribs
// Envelope: 50 (X) x 50 (Y) x 45 (Z), resting on Z=0
$fn = 48;
eps = 0.5;

base_w  = 50;
base_d  = 50;
height  = 45;
plate_t = 4;

motor_x = 25;
motor_z = 23;
pilot_d = 23;
pitch   = 31;
m3_d    = 3.4;

slot_w   = 4.5;
slot_len = 12;
slot_x1  = 10;
slot_x2  = 40;
slot_y   = 30;

gusset_t   = 4;
gusset_len = 20;
gusset_h   = 20;
gusset_ov  = 0.5;

module base_plate() { cube([base_w, base_d, plate_t]); }
module face_plate() { cube([base_w, plate_t, height]); }

// right triangle in Y-Z plane, extruded along X
module gusset(x0) {
    translate([x0, 0, 0])
        linear_extrude(height = gusset_t)
            polygon(points = [
                [plate_t - gusset_ov, plate_t - gusset_ov],
                [plate_t + gusset_len, plate_t - gusset_ov],
                [plate_t - gusset_ov, plate_t + gusset_h]
            ]);
}

module slot_cutter(xc, yc) {
    hull() {
        translate([xc - (slot_len - slot_w)/2, yc, -eps])
            cylinder(h = plate_t + 2*eps, d = slot_w);
        translate([xc + (slot_len - slot_w)/2, yc, -eps])
            cylinder(h = plate_t + 2*eps, d = slot_w);
    }
}

difference() {
    union() {
        base_plate();
        face_plate();
        gusset(0);
        gusset(base_w - gusset_t);
    }

    translate([motor_x, -eps, motor_z])
        rotate([-90, 0, 0])
            cylinder(h = plate_t + 2*eps, d = pilot_d);

    for (dx = [-pitch/2, pitch/2], dz = [-pitch/2, pitch/2])
        translate([motor_x + dx, -eps, motor_z + dz])
            rotate([-90, 0, 0])
                cylinder(h = plate_t + 2*eps, d = m3_d);

    slot_cutter(slot_x1, slot_y);
    slot_cutter(slot_x2, slot_y);
}
