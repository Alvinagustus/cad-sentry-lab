$fn = 32;
eps = 0.5;

plate_x = 48;
plate_y = 42;
plate_t = 4;

hole_d  = 3.4;
hole_px = 36;
hole_py = 28;

jaw_span  = 35.2;
lip_clear = 1.4;
rail_h    = 7.5;
lip_t     = 1.0;
lip_depth = 1.0;

hook_w     = 40;
hook_z0    = plate_t - eps;
hook_z1    = 14;
hook_y_out = plate_y/2;
hook_y_in  = jaw_span/2;
hook_lip_z = plate_t + rail_h - lip_t;

sh_w  = 46;
sh_y0 = hook_y_in - 3.0;
sh_z1 = 9.0;

latch_w     = 40;
latch_th    = 3.0;
latch_z0    = plate_t - eps;
latch_z1    = 14;
latch_y_out = -plate_y/2;
latch_y_in  = -jaw_span/2;

module plate() {
    cube([plate_x, plate_y, plate_t], center=false);
}

module hook() {
    translate([-hook_w/2, hook_y_in, hook_z0])
        cube([hook_w, hook_y_out - hook_y_in + eps, hook_z1 - hook_z0]);
    translate([-hook_w/2, hook_y_in - lip_depth - lip_clear, hook_lip_z])
        cube([hook_w, lip_depth + lip_clear + eps, hook_z1 - hook_lip_z]);
    translate([-sh_w/2, sh_y0, hook_z0])
        cube([sh_w, hook_y_out - sh_y0 + eps, sh_z1 - hook_z0]);
}

module latch() {
    translate([-latch_w/2, latch_y_out - eps, latch_z0])
        cube([latch_w, (latch_y_in - latch_y_out) + 2*eps, latch_z1 - latch_z0]);
    translate([-latch_w/2, latch_y_in - eps, hook_lip_z])
        cube([latch_w, lip_depth + lip_clear + eps, latch_z1 - hook_lip_z]);
}

module latch_relief() {
    translate([-latch_w/2 - eps, latch_y_out + latch_th, latch_z0 - eps])
        cube([latch_w + 2*eps, 1.2, latch_z1 - latch_z0 + 2*eps]);
}

module pry_slot() {
    translate([-6, latch_y_out - eps, 11.0])
        cube([12, 6, 4]);
}

difference() {
    union() {
        plate();
        hook();
        latch();
    }
    for (sx = [-1, 1], sy = [-1, 1])
        translate([sx*hole_px/2, sy*hole_py/2, -eps])
            cylinder(h = plate_t + 2*eps, d = hole_d);
    latch_relief();
    pry_slot();
}
