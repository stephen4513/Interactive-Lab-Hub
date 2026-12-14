// millimeters; retains v03 M3 hole coordinates and mounting planes.
use <v03_reference.scad>
use <WakeFrame_festive.scad>
part="front"; $fn=56;
floor=2.4; imu_cfg=[61,26.2,18.6,6.4,8];centers=[43,97];
thick=4.6;standoff=1.8;nut_AF=5.75;nut_recess=2.55;
module slim_outline(){
 rr(23,19,3);
 // Smoothly tapered ear curve. No sharp hooked tip.
 trail=[[17,0,8.2],[33,0,6.8],[62,0,5.8],[99,0,5.5],[111,-1.5,5.0],[123,-4.5,4.5],[135,-11,4.1],[146,-20,3.6],[151,-23,3.3]];
 for(i=[0:len(trail)-2])hull()for(j=[i,i+1])translate([trail[j][0],trail[j][1]])circle(r=trail[j][2]);
}
module nose_arch(){
 arch=[[-15,11.5],[-10,14.2],[-5,17.4],[0,18.8],[5,17.4],[10,14.2],[15,11.5]];
 for(i=[0:len(arch)-2])hull()for(j=[i,i+1])translate(arch[j])circle(r=j==0||j==len(arch)-1?3.45:2.7);
}
module new_outline(){
 union(){
  for(x=[-35,35])translate([x,0])difference(){eye_shape();eye_shape(false);}
  nose_arch();
  for(s=[-1,1])translate([s*68,12])hull()for(dx=[-3,3],dy=[-5,5])translate([dx,dy])circle(r=2.6);
 }
}
module front(){
 difference(){
  union(){
   linear_extrude(4)new_outline();
   for(s=[-1,1])translate([s>0?68:-71.2,4,3.99])cube([3.2,16,22.01]);
  }
  for(s=[-1,1],z=[10.2,20.2])translate([s*69.6,12,z])rotate([0,90,0])cylinder(d=3.4,h=6,center=true);
 }
}
module left_body() {
 difference() {
  union() {
    linear_extrude(floor) union(){slim_outline();translate([45,0])rr(33,25.8,3);translate([104,-.5])rr(7,19,3);}
    bay(imu_cfg);
    // Tether anchor hole sits in the solid arm, beyond the fixed M3 joint.
   }
  for(x=[6,16])translate([x,0,-.2]) cylinder(d=3.4,h=3);
  for(y=[-7,7]) translate([107,y,-.2]) hull() 
     for(x=[-1.3,1.3])translate([x,0,0])cylinder(d=2.2,h=3);
  // Paired tie slots at each lid's insertion end. Use a removable soft tie
  // across the lid as a positive stop, rather than relying on slide friction.
  for(c=[imu_cfg])
   for(s=[-1,1])translate([c[0]+c[1]/2-2,s*(c[2]/2+1.4),-.2])hull()
     for(x=[-1.3,1.3])translate([x,0,0])cylinder(d=2.05,h=3);
 }
}
module plate(){
 union(){
  linear_extrude(2.4) union(){slim_outline();translate([65,0])rr(10,12,3);}
  for(c=centers)translate([c-19,0,0])linear_extrude(thick)rr(38,26,3);
  for(c=centers, dx=[-16,16], y=[-8,8])translate([c+dx,y,thick-.02])
   cylinder(d=7.8,h=standoff+.02);
 }
}
module slot(x,y){
 translate([x,y,-.2])hull()for(d=[-1.9,1.9])translate([d,0,0])cylinder(d=2.2,h=8);
}
module right(){
 difference() {
  plate();
  for(x=[6,16])translate([x,0,-.2])cylinder(d=3.4,h=3);
  for(c=centers,dx=[-16,16],y=[-8,8]){
   translate([c+dx,y,-.1])cylinder(d=3.35,h=8);
   translate([c+dx,y,-.12])rotate([0,0,30])
     cylinder(d=nut_AF/cos(30),h=nut_recess+.12,$fn=6);
  }
  for(y=[-3,3])slot(70,y);
 }
}

module left(){mirror([0,1,0])left_body();}
module mounted_left(){multmatrix([[0,0,-1,-71.5],[0,-1,0,12],[1,0,0,4.2],[0,0,0,1]])left();}
module mounted_right(){multmatrix([[0,0,1,71.5],[0,1,0,12],[1,0,0,4.2],[0,0,0,1]])right();}
if(part=="front")front();
if(part=="left")left();
if(part=="right")right();
if(part=="assembly"){color("white")front();color("ivory"){mounted_left();mounted_right();}}
if(part=="new_collisions")intersection(){front();union(){mounted_left();mounted_right();}}
if(part=="old_collisions")intersection(){frame();union(){mounted_left();mounted_right();}}
