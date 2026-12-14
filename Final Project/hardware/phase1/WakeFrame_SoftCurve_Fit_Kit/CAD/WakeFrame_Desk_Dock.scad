// Walkman-inspired desk carrier. One base per verified Pi; lid common.
part="base_4_5"; $fn=48;
L=176; W=88;
module rr(x,y,r=7){
 hull()for(i=[-1,1],j=[-1,1])translate([i*(x/2-r),j*(y/2-r)])circle(r=r);
}
module slab(x,y,h,r=7){linear_extrude(h)rr(x,y,r);}
module flat_slot(x,y,l,w,h=8){
 translate([x,y,-.1])hull()for(k=[-1,1])translate([k*(l-w)/2,0,0])cylinder(d=w,h=h);
}
module base(zero){
 // PCB x/y origin of first hole follows the official drawing, centered in the 4/5 bay.
 dx=58;dy=zero?23:49; xx=zero?-66:-62;
 difference(){
  union(){
   slab(L,W,3);
   // Short corner stops and strap slots retain the speaker without guessing its exact model.
   for(s=[-1,1])translate([46,s*31,2.9])slab(68,3.6,5,1.6);
   for(y=[-36,36])for(x=[-81,81])
    translate([x,y,2.9])cylinder(d=8,h=6);
   for(i=[0,1],j=[0,1])translate([xx+i*dx,(j-.5)*dy,2.98]){
    cylinder(d=6.3,h=6.02);
    // Two locating pins, diagonally opposite; other two positions use M2.5 nylon hardware.
    if(i==j)translate([0,0,5.97])cylinder(d1=2.38,d2=1.9,h=2.0);
   }
  }
  for(i=[0,1],j=[0,1])if(i!=j)
    translate([xx+i*dx,(j-.5)*dy,-.1])cylinder(d=2.85,h=10);
  // Ribs stay under the board; open underside windows help cooling and tool access.
  for(x=[-68,-52,-36,-20,-4]) flat_slot(x,0,9,3.3);
  // Pair of 13 mm strap slots (one short strap across the speaker).
  for(x=[28,57],y=[-26,26])flat_slot(x,y,14,3.2);
  // Lid retention strap passes beneath bridge-like cutouts at the ends.
  for(x=[-80,80])flat_slot(x,0,9,3.4);
 }
}
module hood(){
 // Printed as shown: finished outer roof faces down, four legs point up.
 difference(){
  union(){
   slab(L,W,2.6);
   // Legs land on the base bosses. The sides remain open for plugs/air.
   for(x=[-81,81],y=[-36,36])
    translate([x,y,2.5])cylinder(d=8,h=30.5);
   // Raised retro border on the inner face provides rigidity.
   difference(){
    translate([0,0,2.5])slab(L,W,3.4);
    translate([0,0,2.5])slab(L-5,W-5,4,5);
   }
  }
  // Angled-looking grille of rounded slots over the speaker side; leave label panel clear.
  for(i=[-5:5])flat_slot(46,i*5,40,2.5);
  for(i=[-3:3])flat_slot(-48,i*7,40,2.8);
  // Recessed lettering on the exterior, mirrored from the print orientation.
  translate([-45,-30,-.1])linear_extrude(.7)
   mirror([1,0,0])text("WAKEFRAME",size=7,halign="center",valign="center");
 }
}
if(part=="base_zero")base(true);
if(part=="base_4_5")base(false);
if(part=="hood")hood();
