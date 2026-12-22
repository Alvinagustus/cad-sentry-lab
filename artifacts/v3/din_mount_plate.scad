// DIN 35mm top-hat rail mounting plate clip - refined
// Bounding box: 48 (X) x 42 (Y) x 14 (Z), rests on Z=0, centered on XY origin
$fn = 32;
eps = 0.5;

plate_x = 48;
plate_y = 42;
plate_t = 4;

hole_d  = 3.4;
hole_px = 36;
hole_py = 28;

jaw_span  = 35.2;
rail_half = jaw_span/2;   // 17.6
back_h    = 14;
wall      = 2.5;

hook_y0  = rail_half;     // 17.6
latch_y0 = -rail_half;    // -17.6

lip_len = 2.5;
lip_t   = 2.0;
lip_z0  = back_h - lip_t; // 12

// Upper hook root shoulder (wider base for stiffness)
shoulder_h = 4.0;         // Z extent above plate
shoulder_w = 5.0;         // Y depth of shoulder

// Lower latch pry tab slot
pry_slot_w = 6.0;         // X width of pry slot
pry_slot_h = 3.0;         // Z height of pry slot
pry_slot_z = plate_t + 1.0; // slot bottom Z

module plate() {
    translate([-plate_x/2, -plate_y/2, 0])
        cube([plate_x, plate_y, plate_t]);
}

module device_holes() {
    for (sx = [-1, 1], sy = [-1, 1]) {
        translate([sx*hole_px/2, sy*hole_py/2, -eps])
            cylinder(h = plate_t + 2*eps, d = hole_d);
    }
}

// Upper rigid hook (+Y) with wider root shoulder
module upper_hook() {
    // vertical wall
    translate([-plate_x/2, hook_y0, plate_t - eps])
        cube([plate_x, wall, back_h - plate_t + eps]);
    // inward lip
    translate([-plate_x/2, hook_y0 - lip_len, lip_z0])
        cube([plate_x, lip_len + eps, lip_t]);
    // wider root shoulder (stiffener), overlaps plate and wall
    translate([-plate_x/2, hook_y0 - shoulder_w, plate_t - eps])
        cube([plate_x, shoulder_w + wall, shoulder_h + eps]);
}

// Lower spring latch (-Y) with pry tab slot
module lower_latch() {
    translate([-plate_x/2, latch_y0 - wall, plate_t - eps])
        cube([plate_x, wall, back_h - plate_t + eps]);
    translate([-plate_x/2, latch_y0 - eps, lip_z0])
        cube([plate_x, lip_len + eps, lip_t]);
}

// Central stiffening web
module web() {
    translate([-plate_x/2, -rail_half + 1.0, plate_t - eps])
        cube([plate_x, jaw_span - 2.0, 3.0 + eps]);
}

difference() {
    union() {
        plate();
        upper_hook();
        lower_latch();
        web();
    }
    device_holes();
    // open rail channel above web
    translate([-plate_x/2 - eps, -rail_half + 0.2, plate_t + 3.0])
        cube([plate_x + 2*eps, jaw_span - 0.4, back_h]);
    // pry tab slot through lower latch arm (X-centered, pierces arm in Y)
    translate([-pry_slot_w/2, latch_y0 - wall - eps, pry_slot_z])
        cube([pry_slot_w, wall + 2*eps, pry_slot_h]);
}
