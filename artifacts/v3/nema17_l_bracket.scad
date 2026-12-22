// NEMA 17 stepper motor L-bracket with edge gussets
// Envelope: 50 (X) x 50 (Y) x 45 (Z), resting on Z = 0
$fn = 48;
eps = 0.5;

bracket_w = 50;   // X
bracket_d = 50;   // Y
bracket_h = 45;   // Z
plate_t   = 4;    // both legs

motor_cx  = 25;
motor_cz  = 23;
pilot_d   = 23;
m3_d      = 3.4;
m3_off    = 31 / 2;   // 15.5

slot_w    = 4.5;
slot_len  = 12;
slot_cx   = [10, 40];
slot_cy   = 30;

corner_r  = 3;

// gussets flush to outer edges X=0..4 and X=46..50
gusset_t   = 4;    // X thickness
gusset_len = 20;   // Y reach from faceplate
gusset_h   = 20;   // Z height above base plate

module rounded_rect(w, d, r) {
    offset(r = r) offset(r = -r) square([w, d], center = false);
}

difference() {
    union() {
        // horizontal base plate
        linear_extrude(height = plate_t)
            rounded_rect(bracket_w, bracket_d, corner_r);

        // vertical faceplate
        linear_extrude(height = bracket_h)
            rounded_rect(bracket_w, plate_t, corner_r);

        // two right-triangular gussets, flush with outer X edges
        for (gx = [0, bracket_w - gusset_t]) {
            translate([gx, plate_t - eps, plate_t - eps])
                linear_extrude(height = gusset_t)
                    polygon(points = [[0,0],[gusset_len,0],[0,gusset_h]]);
        }
    }

    // pilot bore
    translate([motor_cx, -eps, motor_cz])
        rotate([-90, 0, 0]) cylinder(h = plate_t + 2*eps, d = pilot_d);

    // 4x M3 clearance holes
    for (sx = [-1, 1], sz = [-1, 1])
        translate([motor_cx + sx*m3_off, -eps, motor_cz + sz*m3_off])
            rotate([-90, 0, 0]) cylinder(h = plate_t + 2*eps, d = m3_d);

    // 2x M4 slots
    for (cx = slot_cx)
        translate([cx, slot_cy, -eps])
            linear_extrude(height = plate_t + 2*eps)
                hull() {
                    translate([0, -(slot_len - slot_w)/2]) circle(d = slot_w);
                    translate([0,  (slot_len - slot_w)/2]) circle(d = slot_w);
                }
}
