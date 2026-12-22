$fn = 32;
W = 80; D = 28; H = 20;
wall_t = 4; floor_t = 4; back_t = 4;
corner_r = 4; edge_r = 3;
n_slots = 5; slot_open = 5.5; pocket_d = 7.5; pocket_z = 11; slot_top = H + 1;
usable = W - 2*wall_t;
pitch = usable / n_slots;
x0 = -W/2 + wall_t + pitch/2;
eps = 0.5;
screw_x = 30; screw_y = D/2;
hole_d = 4.4; csk_d = 8.5; csk_h = 2.5;

module body() {
  translate([-W/2, 0, 0]) rotate([90, 0, 0])
  linear_extrude(height = D, convexity = 10)
  offset(r = corner_r) translate([corner_r, corner_r])
  square([W - 2*corner_r, H - 2*corner_r]);
}

module y_round() {
  rotate([0, 90, 0]) linear_extrude(height = W + 2, center = true, convexity = 10)
  offset(r = edge_r) translate([edge_r, edge_r])
  square([D - 2*edge_r, H - 2*edge_r]);
}

module slot_cutter(xc) {
  translate([xc, -eps, 0]) rotate([-90, 0, 0])
  linear_extrude(height = D + 2*eps, convexity = 10)
  union() {
    translate([0, pocket_z]) circle(d = pocket_d);
    polygon(points = [[-pocket_d/2, pocket_z], [pocket_d/2, pocket_z],
                      [slot_open/2, slot_top], [-slot_open/2, slot_top]]);
    polygon(points = [[-slot_open/2 - 1.2, slot_top], [slot_open/2 + 1.2, slot_top],
                      [slot_open/2, slot_top - 1.2], [-slot_open/2, slot_top - 1.2]]);
    translate([-slot_open/2, slot_top - slot_open/2]) circle(d = slot_open);
    translate([ slot_open/2, slot_top - slot_open/2]) circle(d = slot_open);
  }
}

module channel_cutter() {
  translate([-W/2 + wall_t, back_t, floor_t]) rotate([-90, 0, 0])
  linear_extrude(height = D - back_t + eps, convexity = 10)
  offset(r = 2) translate([2, 2])
  square([W - 2*wall_t - 4, H - floor_t - 2]);
}

module screw_cut(xc) {
  translate([xc, screw_y, -eps]) cylinder(h = floor_t + 2*eps, d = hole_d);
  translate([xc, screw_y, -eps]) cylinder(h = csk_h + eps, d1 = csk_d, d2 = hole_d);
}

difference() {
  intersection() { body(); y_round(); }
  channel_cutter();
  for (i = [0 : n_slots - 1]) slot_cutter(x0 + i*pitch);
  screw_cut(-screw_x);
  screw_cut( screw_x);
}
