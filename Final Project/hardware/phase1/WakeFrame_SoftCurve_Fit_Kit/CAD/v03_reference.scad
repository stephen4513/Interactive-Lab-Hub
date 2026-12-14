// WakeFrame v03 modular lensless frame. MILLIMETRES. OFF-FACE BENCH PROTOTYPE.
// Photo inspires silhouette only. All face/ear dimensions are assumed.
// part="frame","arm","assembly","collision"; set=1..3; side="L"/"R".
part="frame"; set=1; side="R"; $fn=64;
base=2.4; wall=1.6; joint_gap=.3;
module rr(l,w,r=2){hull()for(x=[r,l-r],y=[-w/2+r,w/2-r])translate([x,y])circle(r=r);}
module ear(r){hull(){translate([103,0])circle(r=r);translate([120,-3])circle(r=r);}hull(){translate([120,-3])circle(r=r);translate([134,-10])circle(r=r);}hull(){translate([134,-10])circle(r=r);translate([151,-23])circle(r=r);}}
module flat(side){union(){rr(110,26,4);ear(4);if(set==3&&side=="R")translate([60-17,0])rr(34,34,3);}}
module rectPocket(cx,ix,iy,h){difference(){translate([cx-(ix+2*wall)/2,0,base-.01])linear_extrude(h+.01)rr(ix+2*wall,iy+2*wall);translate([cx-ix/2,0,base])linear_extrude(h+.1)rr(ix,iy,.4);}}
module circlePocket(cx,d,h){difference(){translate([cx,0,base-.01])cylinder(d=d+2*wall,h=h+.01);translate([cx,0,base])cylinder(d=d,h=h+.1);}}
module raw(side){difference(){union(){linear_extrude(base)flat(side);
translate([23,8,base-.01])linear_extrude(.61)if(side=="L")mirror([0,1,0])text(str("S",set,side),size=3);else text(str("S",set,side),size=3);
rectPocket(32,9.9,9.9,6); // Adafruit1612, nominal9.1x9.1x3.2
if(side=="R"){
circlePocket(92,13.5,10); // PS1240 max tolerance12.7diameter+0.4/side
if(set==2)circlePocket(60,10.8,4);
if(set==3)rectPocket(60,30.8,30.8,9);
}else rectPocket(60,26.2,18.6,6.2); // Adafruit4503,25.4x17.78x4.6
}
// Exact shared fixed joint: two M3 clearance bores at x6,16. NOT a hinge.
for(x=[6,16])translate([x,0,-.1])cylinder(d=3.4,h=3);
// Open wiring channel starts AFTER attachment region, preserving joint bearing.
translate([23,-1.5,1.4])cube([86,3,14]);
for(cx=[32,60,92])for(y=[-11.8,8.8])translate([cx-1.2,y,-.1])cube([2.4,3,3]);
translate([29,-2,-.1])cube([6,4,3]);
if(side=="R")translate([88,-3.5,-.1])cube([8,7,3]);
// IMU connector openings on BOTH lengthwise ends. Extra clearance, not retention.
if(side=="L")for(x=[44,72])translate([x,-4,base-.01])cube([4,8,8]);
if(set==3&&side=="R")for(x=[50,54,58,62,66])translate([x,-12,-.1])cube([2,24,3]);
translate([0,0,1.8])linear_extrude(1)ear(2.4);
}}
module arm(side){if(side=="L")mirror([0,1,0])raw(side);else raw(side);}
module eye_shape(outer=true){hull(){for(x=[-1,1])translate([x*(outer?24:21),outer?15:12])circle(r=outer?7:5);for(x=[-1,1])translate([x*(outer?20:18),outer?-15:-12])circle(r=outer?7:5);}}
module front_outline(){union(){for(x=[-35,35])translate([x,0])difference(){eye_shape();eye_shape(false);}translate([-11,12])rr(22,8,3);for(s=[-1,1])translate([s*69,12])square([10,16],center=true);
// Future camera-interface tabs; not a specific camera cradle.
for(s=[-1,1])translate([s*62,25])square([16,18],center=true);
}}
module frame(){difference(){union(){linear_extrude(4)front_outline();
// Rearward flanges.3.2mm thick,22mm rearward length,16mm height.
for(s=[-1,1])translate([s>0?68:-71.2,4,3.99])cube([3.2,16,22.01]);}
// Side-to-side bores share coordinates with every arm.
for(s=[-1,1],z=[10.2,20.2])translate([s*69.6,12,z])rotate([0,90,0])cylinder(d=3.4,h=6,center=true);
for(s=[-1,1],dx=[-4,4])translate([s*62+dx,25,-.1])cylinder(d=3.4,h=4.2);
}}
module mounted_arm(which){if(which=="R")multmatrix([[0,0,1,71.5],[0,1,0,12],[1,0,0,4.2],[0,0,0,1]])arm("R");else multmatrix([[0,0,-1,-71.5],[0,-1,0,12],[1,0,0,4.2],[0,0,0,1]])arm("L");}
