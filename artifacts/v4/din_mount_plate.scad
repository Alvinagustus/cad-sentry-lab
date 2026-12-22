// DIN 35mm top-hat rail mounting plate clip
// Plate flat on Z=0, rail features on +Z side, centered on X=0,Y=0
$fn = 32;
eps = 0.5;

// ---- overall envelope ----
plate_x = 48;
plate_y = 42;
plate_t = 4;          // plate thickness Z=0..4
total_h = 14;         // total Z

// ---- device mounting holes (M3) ----
hole_d = 3.4;
hole_grid_x = 36;
hole_grid_y = 28;

// ---- DIN rail geometry (35 mm top-hat, EN 60715) ----
jaw_span = 35.2;      // inner jaw span along Y
lip_clear = 1.4;      // lip clearance
rail_lip_t = 1.0;     // lip flange thickness

// ---- hook / latch placement (rail centered on Y=0) ----
jaw_in = jaw_span/2;          // 17.6
hook_h = total_h - plate_t;   // 10 mm tall
feat_x = plate_x - 8;         // 40 mm feature length along X
feat_x0 = -feat_x/2;
hook_outer = plate_y/2;       // 21.0
hook_wall_eff = hook_outer - jaw_in;   // 3.4 mm actual wall

// ---- upper hook root shoulder (wider stiffening) ----
shoulder_h = 4.0;             // shoulder height above plate
shoulder_w = 6.0;             // extra width beyond wall (inward)
shoulder_x = feat_x;          // full feature length

// ---- lower latch pry tab slot ----
pry_slot_w = 6.0;             // slot width along X
pry_slot_h = 3.0;             // slot height (Z)
pry_slot_z = plate_t + 2.0;   // slot bottom Z

// ---- upper fixed hook (+Y side) ----
module upper_hook() {
    // vertical wall
    translate([feat_x0, jaw_in, plate_t - eps])
        cube([feat_x, hook_wall_eff, hook_h + eps]);
    // inward lip at top
    translate([feat_x0, jaw_in - lip_clear, total_h - rail_lip_t - 1.0])
        cube([feat_x, lip_clear + hook_wall_eff, rail_lip_t + 1.0]);
    // wider root shoulder (stiffening), overlaps wall and plate
    translate([feat_x0, jaw_in - shoulder_w, plate_t - eps])
        cube([shoulder_x, shoulder_w + hook_wall_eff, shoulder_h + eps]);
}

// ---- lower spring latch jaw (-Y side) ----
module lower_latch() {
    // vertical spring arm
    translate([feat_x0, -jaw_in - hook_wall_eff, plate_t - eps])
        cube([feat_x, hook_wall_eff, hook_h + eps]);
    // inward lip at top
    translate([feat_x0, -jaw_in - hook_wall_eff, total_h - rail_lip_t - 1.0])
        cube([feat_x, lip_clear + hook_wall_eff, rail_lip_t + 1.0]);
}

difference() {
    union() {
        translate([-plate_x/2, -plate_y/2, 0])
            cube([plate_x, plate_y, plate_t], center=false);
        upper_hook();
        lower_latch();
    }
    // four M3 device mounting holes
    for (sx = [-1, 1], sy = [-1, 1]) {
        translate([sx * hole_grid_x/2, sy * hole_grid_y/2, -eps])
            cylinder(h = plate_t + 2*eps, d = hole_d);
    }
    // pry tab slot through lower latch arm (X-direction through slot)
    translate([-pry_slot_w/2, -jaw_in - hook_wall_eff - eps, pry_slot_z])
        cube([pry_slot_w, hook_wall_eff + 2*eps, pry_slot_h]);
}
