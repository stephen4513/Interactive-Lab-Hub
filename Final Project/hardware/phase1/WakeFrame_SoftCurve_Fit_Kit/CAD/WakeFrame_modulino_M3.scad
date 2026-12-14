// mm. v03 front interface retained. Bench fit prototype, not validated for wear.
use <v03_reference.scad>
use <WakeFrame_festive.scad>
part="right"; $fn=56;
centers=[43,97];
thick=4.6; standoff=1.8;
nut_AF=5.75; nut_recess=2.55;
module plate(){
 union(){
  linear_extrude(2.4) union(){rr(110,26,4);ear(4);}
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
  for(y=[-8,8])slot(70,y);
 }
}
module board_mock(c){
 difference(){
 translate([c-20.5,-25.36/2,thick+standoff])cube([41,25.36,1.6]);
 for(dx=[-16,16],y=[-8,8])
  translate([c+dx,y,thick+standoff-.1])cylinder(d=3.2,h=2);
 }
}
module right_on_frame(){
 multmatrix([[0,0,1,71.5],[0,1,0,12],[1,0,0,4.2],[0,0,0,1]])right();
}
if(part=="right")right();
if(part=="boards_overlap")intersection(){right();union(){for(c=centers)translate([0,0,.02])board_mock(c);}}
if(part=="joint_overlap")intersection(){frame();union(){right_on_frame();mnt(true);}}
if(part=="preview"){
 color("steelblue")right();color("royalblue")for(c=centers)board_mock(c);
}
