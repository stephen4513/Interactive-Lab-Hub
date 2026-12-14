// millimeters; retains v03 M3 hole coordinates and mounting planes.
use <v03_reference.scad>
use <WakeFrame_festive.scad>
part="front"; $fn=56;
floor=2.4; imu_cfg=[61,26.2,18.6,6.4,8];centers=[43,97];
thick=4.6;standoff=1.8;nut_AF=5.75;nut_recess=2.55;
function bez(a,b,c,d,t)=pow(1-t,3)*a+3*pow(1-t,2)*t*b+3*(1-t)*t*t*c+t*t*t*d;
module slim_outline(){
 rr(23,19,3);
 hull(){translate([17,0])circle(r=8.2);translate([40,0])circle(r=6.2);}
 hull(){translate([40,0])circle(r=6.2);translate([108,-.1])circle(r=5.05);}
}
module ear_node(t){
 x=bez(100,120,142,152,t); y=bez(0,0,-7,-23.5,t);
 w=5.15-2.25*t; z=1.22;
 translate([x,y,z])scale([w,w,1.57-.12*t])sphere(r=1,$fn=28);
}
module smooth_ear(){
 intersection(){
  union()for(i=[0:17])hull(){ear_node(i/18);ear_node((i+1)/18);}
  translate([87,-37,0])cube([75,50,9]);
 }
}
module bridge_node(t){
 x=bez(-10.8,-6,6,10.8,t); y=bez(17.9,23.4,23.4,17.9,t);
 translate([x,y,2.0])scale([2.3,2.45,2])sphere(1,$fn=38);
}
module smooth_bridge(){
 for(i=[0:17])hull(){bridge_node(i/18);bridge_node((i+1)/18);}
}
module outline2(){
 hull(){for(p=[[12.2,15.2],[59.3,15.2],[19.7,-14.1],[55.7,-14.1]])
 translate(p)circle(r=6.8);}
}
module band(delta){offset(delta=delta)outline2();}
module profile_at(z,delta){translate([0,0,z])linear_extrude(.012)band(delta);}
module outer_lens(){
 union(){
  hull(){profile_at(0,-.5);profile_at(.7,0);}
  translate([0,0,.69])linear_extrude(2.64)outline2();
  hull(){profile_at(3.3,0);profile_at(3.988,-.5);}
 }
}
module aperture(){
 union(){
  hull(){profile_at(-.05,-3.25);profile_at(.65,-3.80);}
  translate([0,0,.63])linear_extrude(2.76)band(-3.80);
  hull(){profile_at(3.35,-3.80);profile_at(4.05,-3.25);}
 }
}
module front(){
 difference(){
  union(){
   difference(){outer_lens();aperture();}
   mirror([1,0,0])difference(){outer_lens();aperture();}
   smooth_bridge();
   for(q=[-1,1]){
    translate([q*67,12,0])linear_extrude(4)hull()
      for(dx=[-3.5,3.5],dy=[-5.5,5.5])translate([dx,dy])circle(r=2.6);
    translate([q>0?68:-71.2,4,3.99])cube([3.2,16,22.01]);
   }
  }
  aperture();mirror([1,0,0])aperture();
  for(q=[-1,1],z=[10.2,20.2])translate([q*69.6,12,z])rotate([0,90,0])cylinder(d=3.4,h=6,center=true);
 }
}
module left_body() {
 difference() {
  union() {
    linear_extrude(floor) union(){slim_outline();translate([45,0])rr(33,25.8,3);}
    smooth_ear();
    bay(imu_cfg);
    // Tether anchor hole sits in the solid arm, beyond the fixed M3 joint.
   }
  for(x=[6,16])translate([x,0,-.2]) cylinder(d=3.4,h=3);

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
  smooth_ear();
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
