// Desk Cable Organizer Comb - 5 slots (refined v2)
// Outer envelope: 80 (X) x 28 (Y) x 20 (Z), resting on Z=0

$fn = 48;

base_w = 80; base_d = 28; height = 20;

// smoother outer edges
corner_r = 8;    // XY corner radius
top_r    = 5;    // top edge rounding

// slots
n_slots     = 5;
slot_open_w = 5.5;
pocket_d    = 7.5;
pocket_r    = pocket_d/2;
pocket_z    = 9.0;
chamfer     = 1.2;

end_margin = 10.0;
slot_pitch = (base_w - 2*end_margin)/(n_slots-1);
first_x    = end_margin;

// M4 countersunk
m4_thru_d = 4.4; m4_cb_d = 8.5; m4_cb_depth = 2.5; m4_x = 30.0;

eps = 0.5;

// ---- body: straight walls to (height-top_r), then rounded cap to full height ----
module rounded_body() {
    // main prism
    linear_extrude(height = height - top_r)
        offset(r = corner_r)
            square([base_w-2*corner_r, base_d-2*corner_r], center=true);
    // rounded top cap: hull of full footprint at z=(height-top_r) and inset at z=height
    translate([0,0,height-top_r])
        hull() {
            linear_extrude(height=0.01)
                offset(r=corner_r)
                    square([base_w-2*corner_r, base_d-2*corner_r], center=true);
            translate([0,0,top_r])
                linear_extrude(height=0.01)
                    offset(r=corner_r-top_r)
                        square([base_w-2*corner_r-2*top_r, base_d-2*corner_r-2*top_r], center=true);
        }
}

// ---- slot cutter ----
module slot_cutter(x) {
    translate([x,0,0]) rotate([90,0,0])
        linear_extrude(height=base_d+2*eps, center=true)
            slot_profile();
}
module slot_profile() {
    hull() {
        translate([0,pocket_z]) circle(r=pocket_r);
        translate([-slot_open_w/2, pocket_z])
            square([slot_open_w, (height+eps)-pocket_z]);
    }
    // lead-in chamfer at top
    translate([0, height-chamfer])
        polygon(points=[[-slot_open_w/2,0],[slot_open_w/2,0],
                        [slot_open_w/2+chamfer, chamfer+eps],
                        [-slot_open_w/2-chamfer, chamfer+eps]]);
}

// ---- M4 countersunk hole (recess from underside Z=0) ----
module m4_hole(x) {
    translate([x,0,0]) {
        translate([0,0,-eps]) cylinder(h=height+2*eps, d=m4_thru_d);
        translate([0,0,-eps]) cylinder(h=m4_cb_depth+eps, d1=m4_cb_d, d2=m4_thru_d);
    }
}

difference() {
    rounded_body();
    for (i=[0:n_slots-1]) slot_cutter(first_x-base_w/2+i*slot_pitch);
    m4_hole(-m4_x);
    m4_hole( m4_x);
}
