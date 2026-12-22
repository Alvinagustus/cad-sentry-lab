// DIN rail (35mm top-hat) mounting plate clip - refined
// Bounding box: 48 (X) x 42 (Y) x 14 (Z), rests on Z=0
$fn = 32;
eps = 0.5;

plate_w = 48;
plate_d = 42;
plate_t = 4;
total_h = 14;

hole_d  = 3.4;
hole_px = 36;
hole_py = 28;

rail_w     = 35.0;
rail_lip_t = 1.0;
rail_h     = 7.5;
lip_clear  = 1.4;

rail_yc  = plate_d/2;            // 21
rail_y0  = rail_yc - rail_w/2;   // 3.5
rail_y1  = rail_yc + rail_w/2;   // 38.5
rail_top = plate_t + rail_h;     // 11.5

hook_w  = 12;
latch_w = 12;

module plate() { cube([plate_w, plate_d, plate_t]); }

// ---- Upper rigid hook (+Y side) with wider root shoulder ----
module upper_hook() {
    post_th = 3.0;
    post_y1 = plate_d;               // 42
    post_y0 = post_y1 - post_th;     // 39.0
    x0 = plate_w/2 - hook_w/2;
    // vertical post
    translate([x0, post_y0, plate_t - eps])
        cube([hook_w, post_th, total_h - plate_t + eps]);
    // hook lip over rail top flange, top capped exactly at total_h
    lip_len = lip_clear + rail_lip_t + 0.8;
    lip_z0  = rail_top - rail_lip_t; // 10.5
    translate([x0, post_y0 - lip_len, lip_z0 - eps])
        cube([hook_w, lip_len + post_th, (total_h - lip_z0) + eps]);
    // wider root shoulder: block wider in X, merging post to plate
    shoulder_w = hook_w + 8;         // 20
    sx0 = plate_w/2 - shoulder_w/2;
    translate([sx0, post_y0 - 1.0, plate_t - eps])
        cube([shoulder_w, post_th + 1.0, 4.0 + eps]);
    // gusset triangle in Y-Z, apex toward -Y, within Y<=42,Z<=14
    translate([x0, post_y0, plate_t - eps])
        linear_extrude(height = hook_w)
            polygon(points=[[0,0],[-4,0],[0,4]]);
}

// ---- Lower spring latch (-Y side) with pry-tab slot ----
module lower_latch() {
    arm_th  = 2.5;
    arm_y0  = rail_y0 - lip_clear;   // 2.1
    arm_len = 10;
    x0 = plate_w/2 - latch_w/2;
    translate([x0, arm_y0, plate_t - eps])
        cube([latch_w, arm_len, arm_th + eps]);
    jaw_len = lip_clear + rail_lip_t + 0.8;
    translate([x0, arm_y0 + arm_len - jaw_len, plate_t + 0.2])
        cube([latch_w, jaw_len, arm_th]);
    translate([x0, arm_y0, plate_t - eps])
        cube([latch_w, 3, arm_th + eps]);
    // pry tab: outward lip at arm tip, kept within Y>=0
    translate([x0, arm_y0 - 1.5, plate_t + 0.2])
        cube([latch_w, 1.5, arm_th]);
}

module rail_pocket() {
    translate([-eps, rail_y0, plate_t - eps])
        cube([plate_w + 2*eps, rail_w, rail_h + 2*eps]);
}

// pry-tab slot: cut through latch arm near tip for screwdriver release
module pry_slot() {
    slot_w = 4;
    slot_y = 1.5;
    slot_z = 3.0;
    x0 = plate_w/2 - slot_w/2;
    translate([x0, rail_y0 - lip_clear + 1.0, plate_t - eps])
        cube([slot_w, slot_y, slot_z + eps]);
}

difference() {
    union() {
        plate();
        upper_hook();
        lower_latch();
    }
    for (sx = [-1, 1], sy = [-1, 1])
        translate([plate_w/2 + sx*hole_px/2, plate_d/2 + sy*hole_py/2, -eps])
            cylinder(h = plate_t + 2*eps, d = hole_d);
    rail_pocket();
    pry_slot();
}
