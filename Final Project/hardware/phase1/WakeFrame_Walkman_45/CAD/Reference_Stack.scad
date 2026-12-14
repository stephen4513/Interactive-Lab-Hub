// WakeFrame stacked Pi 5 + 84 x 43 x 32 mm USB speaker | mm
part="base"; $fn=56;
L=111;W=83;R=8;base_h=3;case_h=36;top_h=3.2;
posts=[[-47,-34],[-47,34],[47,-34],[47,34]];
pi_x=-28;pi_y=24.5;pi_h=8;
module rr2(x,y,r){hull()for(i=[-1,1],j=[-1,1])translate([i*(x/2-r),j*(y/2-r)])circle(r=r);}
module rr(x,y,h,r=2){linear_extrude(h)rr2(x,y,r);}
module slot(x,y,l,w,h,theta=0){translate([x,y,0])rotate([0,0,theta])hull()for(s=[-1,1])translate([s*(l-w)/2,0,0])cylinder(d=w,h=h);}
module base_case(){
 difference(){
 union(){
  rr(L,W,base_h,R);
  for(p=posts)translate([p[0],p[1],base_h-.02])cylinder(d=8.4,h=case_h-base_h+.02);
  // Narrow side guards; ports and active-cooler airflow remain open.
  for(s=[-1,1])for(x=[-36,36])translate([x,s*39,base_h-.02])rr(22,4,17,1.6);
  for(i=[0,1],j=[0,1])translate([pi_x+i*58,(j-.5)*49,base_h-.02]){
   cylinder(d=6.2,h=pi_h-base_h+.02);
   if(i==j)translate([0,0,pi_h-base_h-.01])cylinder(d1=2.38,d2=1.9,h=2);
  }
 }
 for(p=posts)translate([p[0],p[1],case_h-12])cylinder(d=2.7,h=13);
 for(i=[0,1],j=[0,1])if(i!=j)translate([pi_x+i*58,(j-.5)*49,-.1])cylinder(d=2.8,h=11);
 for(x=[-35,-22,-9,4,17,30])translate([0,0,-.1])slot(x,0,24,3.5,4,90);
 // Foot pad positions remain solid; ventilation holes never open under mounts.
 }
}
module top_shelf(tilt=0){
 difference(){
 union(){
   rr(L,W,top_h,R);
   // Sled: supports are placed beneath the flatter midsection of the capsule.
   for(x=[-27,27],y=[-12,12])translate([x,y,top_h-.02]){
    z=8+y*tan(tilt);
    hull(){
     rr(12,15,.6,2.4);
     translate([0,0,z])rotate([tilt,0,0])rr(12,15,.65,2.4);
    }
   }
   // Round low fences outside the loudspeaker body keep the unit centered.
   for(x=[-29,29],y=[-24.3,24.3])translate([x,y,top_h-.02])rr(12,3.8,11+(y>0?2:0)*sin(tilt),1.7);
   for(x=[-45.0,45.0],y=[-7,7])translate([x,y,top_h-.02])rr(3.6,8,9,1.6);
 }
 for(p=posts)translate([p[0],p[1],-.1])cylinder(d=3.35,h=5);
 // Rear under-body channel and low side strap slots.
 translate([17,10,-.1])rr(24,18,4.0,3);
 for(y=[-30,30])translate([0,0,-.1])slot(-10,y,14,3.4,4);
 for(x=[-39,-26,-13,0,13,26,39])translate([0,0,-.1])slot(x,35,7,2.1,4);
 for(x=[-25,-15,-5,5,15,25])translate([0,0,-.1])slot(x,-35,5.5,1.8,4);
 // Cassette-deck legend recessed into the exterior surface.
 translate([0,-29,top_h-.68])linear_extrude(.85)text("WAKEFRAME",size=5.2,halign="center",valign="center");
 }
}
module speaker_mock(tilt){
 // Worst-case top support plus .15 mm nominal relief for the collision check.
 translate([0,0,top_h+8.86])rotate([tilt,0,0])rr(84,43,32,20);
}
module pi_mock(){
 difference(){
  translate([11,0,pi_h+.02])rr(85,56,1.6,3);
  for(i=[0,1],j=[0,1])translate([pi_x+i*58,(j-.5)*49,pi_h-.2])cylinder(d=2.75,h=3);
 }
}
if(part=="base")base_case();
if(part=="flat")top_shelf();
if(part=="angle")top_shelf(10);
if(part=="pi_collision")intersection(){pi_mock();base_case();}
if(part=="case_collision")intersection(){base_case();translate([0,0,case_h+.02])top_shelf();}
if(part=="flat_collision")intersection(){top_shelf();speaker_mock(0);}
if(part=="angle_collision")intersection(){top_shelf(10);speaker_mock(10);}
if(part=="view_flat"){color("DimGray")base_case();translate([0,0,case_h]){color("Ivory")top_shelf();color("SlateGray")speaker_mock(0);}}
if(part=="view_angle"){color("DimGray")base_case();translate([0,0,case_h]){color("Ivory")top_shelf(10);color("SlateGray")speaker_mock(10);}}
