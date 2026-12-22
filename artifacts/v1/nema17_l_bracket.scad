// Parametric NEMA 17 L-bracket with reinforcing gussets
// Outer envelope: 50 (X) x 50 (Y) x 45 (Z), resting on Z=0

eps        = 0.5;
plate_t    = 4.0;
base_w     = 50.0;
base_d     = 50.0;
height     = 45.0;

pilot_d    = 23.0;
pitch      = 31.0;
m3_d       = 3.4;
face_cx    = 25.0;
face_cz    = 23.0;

slot_w     = 4.5;
slot_len   = 12.0;
slot_x1    = 10.0;
slot_x2    = 40.0;
slot_cy    = 30.0;

gusset_t   = 4.0;    // thickness in X
gusset_h   = 30.0;   // vertical reach (Z)
gusset_d   = 26.0;   // horizontal reach along Y from faceplate
gusset_ov  = 0.5;    // overlap into parent solids

$fn = 48;

module l_bracket() {
    difference() {
        union() {
            cube([base_w, base_d, plate_t]);
            cube([base_w, plate_t, height]);

            // ---- Two triangular gussets at outer X edges ----
            // Profile in X-Z plane (points are [X,Z]); extrude along +Y.
            // Right triangle: vertical leg on faceplate inner face (Y=plate_t),
            // horizontal leg along base top (Z=plate_t), hypotenuse between.
            for (gx = [0, base_w - gusset_t]) {
                translate([gx, plate_t - gusset_ov, 0])
                    linear_extrude(height = gusset_d + gusset_ov)
                        polygon(points = [
                            [0, plate_t - gusset_ov],
                            [gusset_t, plate_t - gusset_ov],
                            [0, gusset_h]
                        ]);
            }
        }

        translate([face_cx, -eps, face_cz])
            rotate([-90, 0, 0])
                cylinder(h = plate_t + 2*eps, d = pilot_d);

        for (dx = [-pitch/2, pitch/2])
            for (dz = [-pitch/2, pitch/2])
                translate([face_cx + dx, -eps, face_cz + dz])
                    rotate([-90, 0, 0])
                        cylinder(h = plate_t + 2*eps, d = m3_d);

        for (sx = [slot_x1, slot_x2])
            translate([sx, slot_cy, -eps])
                hull() {
                    translate([0, -(slot_len - slot_w)/2, 0])
                        cylinder(h = plate_t + 2*eps, d = slot_w);
                    translate([0,  (slot_len - slot_w)/2, 0])
                        cylinder(h = plate_t + 2*eps, d = slot_w);
                }
    }
}

l_bracket();
