// MM. Exact v03 join geometry; provisional bench fit for wearables.
use <v03_reference.scad>
part="left"; $fn=42;
floor=2.4; gap=.30; rail=1.6;
imu_cfg=[61,26.2,18.6,6.4,8];
led_cfg=[36,21,18,6.8,8];
buz_cfg=[90,24,19,8.8,8];
module end_manager(x,l,w,h,exit) {
 difference() {
  translate([x,-w/2-rail,floor-.02]) cube([rail,w+2*rail,h+.02]);
  translate([x-.1,-exit/2,floor+.5]) cube([rail+.2,exit,h+.1]);
 }
}
module bay(c) {
 x=c[0]; l=c[1]; w=c[2]; h=c[3]; exit=c[4];
 // Side columns and overhang form a straight slide track, open at the rear.
 for(s=[-1,1]) scale([1,s,1]) {
   translate([x-l/2-rail,w/2,floor-.02]) cube([l+2*rail,rail,h+3.92]);
   translate([x-l/2-rail,w/2-1.45,floor+h+2.15]) cube([l+2*rail,2.95,1.55]);
 }
 // Front stop catches the lid; cable notch below maintains access.
 end_manager(x-l/2-rail,l,w,h+1.95,exit);
 // Rear end retains board below the lid but lets wires pass.
 end_manager(x+l/2,l,w,h-.25,exit);
}
module temple(left) {
 if(left) mirror([0,1,0]) body(true); else body(false);
}
module body(left) {
 difference() {
  union() {
    linear_extrude(floor) union(){rr(110,26,4);ear(4);}
    if(left) bay(imu_cfg); else {bay(led_cfg);bay(buz_cfg);}
    // Tether anchor hole sits in the solid arm, beyond the fixed M3 joint.
   }
  for(x=[6,16])translate([x,0,-.2]) cylinder(d=3.4,h=3);
  for(y=[-7,7]) translate([107,y,-.2]) hull() 
     for(x=[-1.3,1.3])translate([x,0,0])cylinder(d=2.2,h=3);
  // Paired tie slots at each lid's insertion end. Use a removable soft tie
  // across the lid as a positive stop, rather than relying on slide friction.
  for(c=left?[imu_cfg]:[led_cfg,buz_cfg])
   for(s=[-1,1])translate([c[0]+c[1]/2-2,s*(c[2]/2+1.4),-.2])hull()
     for(x=[-1.3,1.3])translate([x,0,0])cylinder(d=2.05,h=3);
 }
}
module lid(c,kind) {
 l=c[1];w=c[2];
 difference() {
  union() {
   translate([-l/2,-w/2+gap,0]) cube([l+1.7,w-2*gap,1.8]);
   translate([l/2+1.5,-4,0]) hull(){cylinder(r=1.5,h=1.8);translate([2.2,8,0])cylinder(r=1.5,h=1.8);}
  }
  if(kind=="led") cylinder(d=6,h=3,center=true);
  if(kind=="buzz") for(p=[[-3,0],[0,0],[3,0],[0,-3],[0,3]])translate([p[0],p[1],0]) cylinder(d=1.7,h=4,center=true);
 }
}
module installed(c,kind){
 translate([c[0]+.30,0,floor+c[3]+.15]) lid(c,kind);
}
module mnt(L){
  if(L) multmatrix([[0,0,-1,-71.5],[0,-1,0,12],[1,0,0,4.2],[0,0,0,1]]) temple(true);
  else multmatrix([[0,0,1,71.5],[0,1,0,12],[1,0,0,4.2],[0,0,0,1]]) temple(false);
}
if(part=="left")temple(true);
if(part=="right")temple(false);
if(part=="imu_lid")lid(imu_cfg,"imu");
if(part=="led_lid")lid(led_cfg,"led");
if(part=="buzzer_lid")lid(buz_cfg,"buzz");
if(part=="joint_overlap")intersection(){frame();union(){mnt(true);mnt(false);}}
if(part=="lid_overlap")intersection(){union(){body(true); translate([0,40,0])body(false);}union(){installed(imu_cfg,"imu");translate([0,40,0]){installed(led_cfg,"led");installed(buz_cfg,"buzz");}}}
