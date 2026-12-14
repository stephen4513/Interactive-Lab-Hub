use <Reference_Stack.scad>
part="base"; $fn=52;
case_h=36;deck_h=3.2;angle=45;caddy_z=25.8;
pcb_points=[[-47,-34],[-47,34],[47,-34],[47,34]];
boss=[[-28,-5],[28,-5]];
module seat(){translate([0,0,caddy_z])rotate([angle,0,0])children();}
module power_cut(){translate([-31.5,-43,5])cube([21,14,16]);}
module base45(){difference(){base_case();power_cut();}}
module wedge(){
 difference(){
  union(){
   rr(111,83,deck_h,8);
   for(x=[-28,28])hull(){
    translate([x,-7,deck_h-.02])rr(16,26,.5,3);
    seat()translate([x,-5,-1.9])rr(16,17,1.94,3);
   }
  }
  // Original four-corner mounting grid.
  for(p=pcb_points)translate([p[0],p[1],-.1])cylinder(d=3.35,h=6);
  // Rear feed-throughs are below and clear of the tilted cassette.
  for(x=[-13,16])translate([x,26,-.1])rr(x<0?16:25,x<0?7:13,4,2.6);
  for(x=[-33,-22,-11,0,11,22,33])translate([0,0,-.1])slot(x,-34,7,2.3,4);
  // M3 pilot holes normal to the inclined mounting plane.
  for(p=boss)seat()translate([p[0],p[1],-10])cylinder(d=2.7,h=10.4);
  translate([0,-27,deck_h-.6])linear_extrude(.8)text("WAKEFRAME",size=5.8,halign="center",valign="center");
 }
}
module caddy(){
 difference(){
  // Front grille stays open. Bowl back is flat for printing.
  rr(91.4,50.2,35,23.5);
  translate([0,0,3.6])rr(86.0,45.2,33,21.1);
  // Large rear window for molded cable and plug head.
  translate([0,2,-.1])rr(36,20,5,5);
  // Rear lower lip has a dedicated cable notch and a strap can run below the grille.
  translate([-13,18,-.1])cube([26,10,12]);
  // Screw heads recess below the speaker seat; check actual M3 head dimensions.
  for(p=boss){
   translate([p[0],p[1],-.1])cylinder(d=3.35,h=4.2);
   translate([p[0],p[1],1.55])cylinder(d=6.5,h=2.2);
  }
 }
}
module mock(){translate([0,0,3.62])rr(84,43,32,20.4);}
module cables(){
 // Conservative sample plug envelopes, model dimensions are stated in the README.
 translate([-28.9,-55,8.7])cube([16,27,12]); // USB-C power, center at x -20.9.
 for(y=[-17.55,-.2,17.75])translate([53.5,y-8,9])cube([21,16,17]); // USB/Ethernet side.
 for(x=[-13,16])translate([x,26,33])rr(x<0?12:18,x<0?5:9,9,2);
}
if(part=="base")base45();
if(part=="deck")wedge();
if(part=="caddy")caddy();
if(part=="speaker_check")intersection(){mock();caddy();}
if(part=="seat_check")intersection(){wedge();translate([0,0,.07])seat()caddy();}
if(part=="cable_check")intersection(){cables();union(){base45();translate([0,0,case_h])wedge();}}
if(part=="preview"){color("slategray")base45();translate([0,0,case_h]){color("BurlyWood")wedge();seat(){color("BurlyWood")caddy();color("DimGray")mock();}}}
