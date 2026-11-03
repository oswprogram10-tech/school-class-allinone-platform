"""Original EduWorld transport: eight families, three structural variants each.

Run: python work/build_vehicles.py
Independent static GLBs, opaque palette windows, same-mesh PNGs and catalog.
"""
from __future__ import annotations
import csv
import hashlib
import json
import math
import struct
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from build_educational_expansion import (Model, MATERIALS, render, export_glb,
    validate_glb, font, WHITE, PAPER, NAVY, STEEL, RUBBER, WOOD, RED, BLUE,
    CYAN, YELLOW, GREEN, PURPLE, ORANGE, PALE, TAU)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs' / 'vehicles'
WINDOW = 'C5E4EA'
TRIM = '66879B'


def side_prism(m, yz, width, color, mat=0):
    """Extrude a convex YZ profile across X, with outward faces."""
    c = (0, float(np.mean([p[0] for p in yz])), float(np.mean([p[1] for p in yz])))
    for x in (-width / 2, width / 2):
        m.face([(x, y, z) for y, z in yz], color, mat, c)
    for i, (y, z) in enumerate(yz):
        yy, zz = yz[(i + 1) % len(yz)]
        m.face([(-width/2,y,z),(width/2,y,z),(width/2,yy,zz),(-width/2,yy,zz)], color, mat, c)


def disc_x(m, x, y, z, r, depth, color=RUBBER, sides=16, mat=0):
    m.cyl((x-depth/2,y,z),(x+depth/2,y,z),r,color,mat,sides)


def wheels(m, width, axles, radius=.25):
    for z in axles:
        m.cyl((-width*.55,radius,z),(width*.55,radius,z),.032,STEEL,1,8)
        for s in (-1,1):
            x=s*width*.5
            disc_x(m,x,radius,z,radius,.14)
            disc_x(m,x+s*.075,radius,z,radius*.59,.017,STEEL,12,1)
            disc_x(m,x+s*.086,radius,z,radius*.22,.02,WHITE,10,2)
            for a in (0,math.pi/2,math.pi,math.pi*1.5):
                yy,zz=radius+radius*.39*math.sin(a),z+radius*.39*math.cos(a)
                disc_x(m,x+s*.087,yy,zz,.016,.008,NAVY,7,2)


def cycle_wheel(m, z, radius=.25, x=0, width=.075):
    # Radius is measured at the tire outer surface; the tube remains above Y=0.
    pts=[(x,radius+(radius-.024)*math.cos(a),z+(radius-.024)*math.sin(a)) for a in np.linspace(0,TAU,25)]
    m.line(pts,.024,RUBBER,0,7)
    disc_x(m,x,radius,z,.045,width+.025,STEEL,12,1)
    for a in np.linspace(0,TAU,10,endpoint=False):
        m.beam((x,radius,z),(x,radius+(radius-.026)*math.cos(a),z+(radius-.026)*math.sin(a)),.008,color=STEEL)


def bicycle(m,v):
    rear=-.59 if v!=1 else -.78
    front=.59
    r=.235 if v==2 else .265
    cycle_wheel(m,rear,r)
    cycle_wheel(m,front,r)
    bottom=(0,r+.01,-.12)
    seat=(0,.81,-.30)
    head=(0,.80,.39)
    for a,b in [(bottom,seat),(seat,(0,r,rear)),(bottom,(0,r,rear)),(seat,head),(bottom,head)]:
        m.cyl(a,b,.025,m.p['body'],0,8)
    for x in (-.045,.045):
        m.cyl((x,.82,.39),(x,r,front),.018,STEEL,1,8)
    m.cyl((0,.77,.40),(0,1.02,.42),.023,STEEL,1)
    m.beam((-.22,1.02,.42),(.22,1.02,.42),.025,color=NAVY)
    for s in (-1,1):
        m.beam((s*.16,1.02,.42),(s*.24,1.02,.42),.043,color=RUBBER,mat=0)
    m.cyl((0,.75,-.30),(0,.91,-.30),.022,STEEL,1)
    m.box((0,.92,-.30),(.23,.055,.26),NAVY)
    disc_x(m,0,r+.01,-.12,.075,.065,STEEL,12,1)
    m.beam((-.11,r+.01,-.12),(.11,r+.01,-.12),.02,color=STEEL)
    for s in (-1,1):
        m.box((s*.12,r+.01,-.12),(.08,.025,.11),RUBBER)
    # Parked kickstand contacts the ground and is attached to the crank frame.
    m.beam((0,r+.02,-.15),(-.18,.025,-.30),.018,color=STEEL)
    m.box((-.18,.01,-.30),(.06,.02,.07),RUBBER)
    m.line([(.047,r+.06,-.12),(.047,r+.035,rear),(.047,r-.035,rear),(.047,r-.06,-.12),(.047,r+.06,-.12)],.008,NAVY,1,6)
    if v==0:
        # City bike: open-topped basket, mudguards and compact rear rack.
        m.box((0,.76,.64),(.32,.055,.27),WOOD)
        for x in (-.15,.15):
            m.box((x,.86,.64),(.025,.18,.27),WOOD)
        for z in (.515,.765):
            m.box((0,.86,z),(.32,.18,.025),WOOD)
        m.beam((0,.75,.64),(0,.80,.39),.025,color=STEEL)
        m.box((0,.60,rear),(.23,.035,.36),STEEL,1)
        m.beam((0,.59,rear),(0,r,rear),.018,color=STEEL)
    elif v==1:
        # Longtail cargo bike: elongated rear triangle and sturdy lidded cargo bin.
        m.box((0,.67,-.72),(.40,.055,.48),WOOD)
        m.box((0,.84,-.74),(.40,.29,.43),ORANGE)
        m.box((0,1.0,-.74),(.42,.035,.45),PAPER)
        for x in (-.14,.14):
            m.beam((x,.65,-.82),(x,r,rear),.02,color=STEEL)
    else:
        # Child bike: down-sloping frame, small wheels, twin stabilizers.
        for x in (-.22,.22):
            m.beam((0,r,rear),(x,.105,rear-.02),.022,color=STEEL)
            disc_x(m,x,.10,rear-.02,.10,.055,RUBBER,12)
        m.box((0,.84,.48),(.16,.11,.045),YELLOW)
    m.features=[['diamond frame','slatted front basket','rear luggage rack'],
                ['longtail frame','rear cargo box','load-support struts'],
                ['compact child frame','small wheels','two stabilizer wheels']][v]


def scooter(m,v):
    r=.15 if v==0 else .21
    rear,front=-.50,.51
    for z in (rear,front):
        disc_x(m,0,r,z,r,.11)
        for x in (-.061,.061): disc_x(m,x,r,z,r*.55,.01,STEEL,12,1)
    m.box((0,.24 if v==0 else .35,0),(.29 if v==0 else .42,.10,.91),m.p['body'])
    for x in (-.045,.045):
        m.beam((x,.47,.40),(x,r,front),.025,color=STEEL)
    m.beam((0,.30,.4),(0,.94,.37),.055,color=m.p['body'],mat=0)
    m.beam((-.23,.97,.37),(.23,.97,.37),.035,color=STEEL)
    for x in (-.20,.20): m.box((x,.97,.37),(.11,.045,.06),RUBBER)
    m.beam((0,.25,-.15),(-.18,.026,-.26),.022,color=STEEL)
    m.box((-.18,.01,-.26),(.055,.02,.06),RUBBER)
    if v==0:
        m.box((0,.303,-.07),(.23,.015,.66),NAVY,2)
        m.box((0,.32,-.49),(.14,.035,.23),WHITE)
        m.box((0,.79,.399),(.08,.12,.025),PAPER,2)
    else:
        side_prism(m,[(.31,-.60),(.65,-.52),(.70,-.18),(.38,.10)],.43,m.p['body'])
        m.box((0,.72,-.28),(.43,.065,.49),NAVY)
        m.box((0,.64,.32),(.37,.32,.12),m.p['body'])
        m.box((0,.71,.389),(.19,.12,.03),PAPER,2)
        if v==2:
            m.box((0,.78,-.62),(.47,.34,.43),ORANGE)
            m.box((0,.965,-.62),(.49,.03,.45),PAPER)
            m.box((0,.69,-.61),(.50,.045,.48),STEEL,1)
            m.beam((0,.67,-.59),(0,.39,-.51),.045,color=STEEL)
    m.features=[['standing deck','straight steering stem','rear fender'],
                ['step-through motor body','padded saddle','front apron'],
                ['motor body','reinforced luggage rack','lidded delivery box']][v]


def fittings(m,w,l,body_y=.55,rear_lights=True):
    m.box((0,.36,l/2+.018),(w*.88,.09,.08),STEEL,1)
    m.box((0,.36,-l/2-.018),(w*.88,.09,.08),STEEL,1)
    for x in (-w*.32,w*.32):
        m.box((x,body_y,l/2+.025),(w*.19,.12,.035),PAPER,2)
        if rear_lights: m.box((x,body_y,-l/2-.025),(w*.13,.12,.035),RED,2)
    m.box((0,body_y-.04,l/2+.047),(w*.29,.10,.016),NAVY,2)
    m.box((0,.41,-l/2-.067),(w*.23,.06,.015),PAPER,2)


def sloped_cabin(m,w,z0,z1,y0,y1,color,split=1,rear_slope=.20,front_slope=.28):
    """Trapezoid cabin with offset opaque glazing on all four sides."""
    top0,top1=z0+rear_slope,z1-front_slope
    side_prism(m,[(y0,z0),(y1,top0),(y1,top1),(y0,z1)],w,color)
    for s in (-1,1):
        x=s*(w/2+.006)
        # Each window occupies the slope, inset from all frame edges.
        for i in range(split):
            a=top0+(top1-top0)*i/split+.025
            b=top0+(top1-top0)*(i+1)/split-.025
            bot_a=z0+.055 if i==0 else a
            bot_b=z1-.055 if i==split-1 else b
            m.face([(x,y0+.07,bot_a),(x,y1-.06,a),(x,y1-.06,b),(x,y0+.07,bot_b)],WINDOW,2,(0,(y0+y1)/2,(z0+z1)/2))
        for i in range(split):
            z=z0+(z1-z0)*(i+.42)/split
            m.box((s*(w/2+.012),y0-.09,z),(.022,.025,.13),WHITE,2)
    # Sloping front/rear panes are offset along their outward face normals.
    for back in (False,True):
        za,zb=(z0,top0) if back else (z1,top1)
        k=-1 if back else 1
        ya,yb=y0+.07,y1-.06
        z_a=za+(zb-za)*.07/(y1-y0)+k*.008
        z_b=za+(zb-za)*(yb-y0)/(y1-y0)+k*.008
        m.face([(-w*.43,ya,z_a),(w*.43,ya,z_a),(w*.43,yb,z_b),(-w*.43,yb,z_b)],WINDOW,2,(0,(y0+y1)/2,(z0+z1)/2))
    # Joined mirrors on body-supported stems.
    for s in (-1,1):
        m.beam((s*w/2,y0+.08,z1-.17),(s*(w/2+.11),y0+.08,z1-.17),.024,color=NAVY)
        m.box((s*(w/2+.12),y0+.10,z1-.17),(.11,.08,.10),color)


def car(m,v):
    l=[2.05,2.30,2.38][v]; w=.91
    wheels(m,w,[-l*.31,l*.31],.235)
    side_prism(m,[(.36,-l/2),(.62,-l/2),(.72,-l/2+.18),(.72,l/2-.22),(.59,l/2),(.36,l/2)],w,m.p['body'])
    m.box((0,.33,0),(.69,.11,l*.82),NAVY)
    if v==0:
        sloped_cabin(m,.80,-.73,.58,.69,1.12,m.p['body'],2,.17,.22)
    elif v==1:
        sloped_cabin(m,.80,-.65,.61,.69,1.12,m.p['body'],2,.27,.30)
    else:
        sloped_cabin(m,.80,-.98,.60,.69,1.18,m.p['body'],3,.10,.26)
        for x in (-.28,.28): m.beam((x,1.21,-.70),(x,1.21,.19),.035,color=STEEL)
    fittings(m,w,l,.57)
    m.features=[['compact hatchback','short rear overhang','two side panes'],
                ['three-box sedan','separate boot and hood','sloped cabin'],
                ['long estate roof','three side panes','roof rails']][v]


def panel_windows(m,w,zs,y=.99,height=.37,width=.35):
    for s in (-1,1):
        for z in zs:
            m.box((s*(w/2+.007),y,z),(.018,height,width),WINDOW,2)


def bus(m,v):
    l=[3.10,3.45,3.35][v];w=1.05
    color=YELLOW if v==0 else CYAN if v==1 else GREEN
    wheels(m,w,[-l*.31,l*.31],.29)
    m.box((0,.40,0),(.84,.17,l*.86),NAVY)
    if v==0:
        bodyfront=l/2-.44
        m.box((0,.97,(-l/2+bodyfront)/2),(w,1.02,l-.44),color)
        side_prism(m,[(.48,bodyfront),(.87,bodyfront),(.80,l/2),(.48,l/2)],w*.87,color)
        zs=np.linspace(-l/2+.30,bodyfront-.24,5)
        panel_windows(m,w,zs,1.13,.38,.32)
        m.box((0,1.20,bodyfront+.009),(.88,.37,.018),WINDOW,2)
        m.box((0,1.43,bodyfront+.021),(.58,.085,.025),NAVY,2)
        for x in (-.37,.37): m.box((x,1.44,bodyfront+.042),(.10,.055,.028),ORANGE,2)
    else:
        m.box((0,.99,0),(w,1.1,l),color)
        panel_windows(m,w,np.linspace(-l/2+.29,l/2-.31,7 if v==1 else 6),1.17,.43,.31 if v==1 else .36)
        m.box((0,1.18,l/2+.011),(.89,.43,.025),WINDOW,2)
        # Passenger door is deliberately readable as two separated panes.
        for z in (.87,1.10):
            m.box((-w/2-.022,.86,z),(.025,.76,.20),NAVY,2)
            m.box((-w/2-.038,1.0,z),(.013,.39,.14),WINDOW,2)
        if v==2:
            # Excursion bus: rooftop aircon + luggage compartments.
            m.box((0,1.59,-.28),(.69,.16,1.12),PAPER)
            for z in (-.84,-.20,.44):
                for s in (-1,1):
                    m.box((s*(w/2+.012),.60,z),(.02,.22,.51),WHITE,2)
                    m.box((s*(w/2+.027),.67,z),(.016,.022,.10),NAVY,2)
    m.box((0,1.52 if v==0 else 1.57,0),(w+.04,.08,l-.45 if v==0 else l+.03),PAPER)
    for s in (-1,1): m.box((s*(w/2+.012),.77,0),(.018,.06,l*.85),WHITE,2)
    fittings(m,w,l,.61)
    m.features=[['school bus bonnet','five window bays','warning-light fascia'],
                ['flat-front city body','twin passenger doors','seven window bays'],
                ['excursion coach','rooftop air conditioning','side luggage lockers']][v]


def van(m,v):
    l=[2.38,2.52,2.62][v];w=.98
    wheels(m,w,[-l*.31,l*.31],.25)
    m.box((0,.40,0),(.78,.15,l*.89),NAVY)
    color=[CYAN,GREEN,BLUE][v]
    # Single integrated van shell; front cab shares bottom line with cargo body.
    side_prism(m,[(.44,-l/2),(1.37 if v==1 else 1.20,-l/2),(1.37 if v==1 else 1.20,.59),(.76,l/2),(.44,l/2)],w,color)
    ytop=1.37 if v==1 else 1.20
    for s in (-1,1):
        m.face([(s*(w/2+.007),.77,.52),(s*(w/2+.007),ytop-.08,.54),(s*(w/2+.007),.80,l/2-.06)],WINDOW,2,(0,.8,0))
        m.box((s*(w/2+.015),.65,.52),(.025,.025,.14),WHITE,2)
        m.box((s*(w/2+.014),.88,-.25),(.025,.43,.61),PAPER,2)
        # Parcel pictogram sticks out from the pale side panel.
        m.box((s*(w/2+.033),.88,-.25),(.015,.19,.22),ORANGE,2)
        m.box((s*(w/2+.043),.88,-.25),(.01,.19,.025),WHITE,2)
    zlow=l/2+( .59-l/2)*(.80-.76)/(ytop-.76)
    m.face([(-.41,.81,zlow+.009),(.41,.81,zlow+.009),(.41,ytop-.07,.59+(l/2-.59)*.07/(ytop-.76)+.009),(-.41,ytop-.07,.59+(l/2-.59)*.07/(ytop-.76)+.009)],WINDOW,2,(0,.8,0))
    # Rear split cargo doors with surface-offset handles.
    for x in (-.24,.24):
        m.box((x,.84,-l/2-.012),(.44,.68,.02),WHITE,2)
        m.box((x*.2,.82,-l/2-.03),(.025,.12,.022),NAVY,2)
    if v==1:
        m.box((0,ytop+.09,-.42),(.67,.18,.55),WHITE)
        m.box((0,ytop+.09,-.705),(.48,.09,.018),STEEL,2)
    if v==2:
        # Trades van: roof rack with two ladders and exterior tool lockers.
        for z in (-.78,.20):
            m.box((0,ytop+.065,z),(1.04,.06,.07),STEEL,1)
        for x in (-.25,.25):
            m.beam((x,ytop+.13,-.93),(x,ytop+.13,.45),.035,color=WOOD,mat=0)
        for z in np.linspace(-.85,.37,8): m.beam((-.25,ytop+.13,z),(.25,ytop+.13,z),.025,color=WOOD,mat=0)
    fittings(m,w,l,.62)
    m.features=[['compact parcel van','integrated low cargo roof','parcel side panels'],
                ['tall refrigerated van','rooftop refrigeration unit','high rear doors'],
                ['tradesperson van','roof ladder rack','parcel/tool side lockers']][v]


def truck_cab(m,w,l,color,cab_len=.94):
    cabfront=l/2;cabback=cabfront-cab_len
    m.box((0,.43,0),(.77,.17,l*.88),NAVY)
    m.box((0,.78,(cabfront+cabback)/2),(w,.68,cab_len),color)
    sloped_cabin(m,w-.05,cabback+.01,cabfront-.02,.90,1.39,color,1,.02,.14)
    fittings(m,w,l,.70)
    return cabback


def truck(m,v):
    l=[2.85,3.04,3.10][v];w=1.02
    color=[GREEN,BLUE,ORANGE][v]
    wheels(m,w,[-l*.32,l*.31],.27)
    back=truck_cab(m,w,l,color)
    cargo_mid=(-l/2+back-.05)/2;cargo_len=back-.05+l/2
    m.box((0,.58,cargo_mid),(w+.03,.12,cargo_len),WOOD)
    if v==0:
        for s in (-1,1):
            m.box((s*w/2,.82,cargo_mid),(.065,.39,cargo_len),color)
        m.box((0,.82,-l/2+.01),(w,.39,.06),color)
        for z in (-.75,-.22):
            for x in (-.23,.23):
                m.box((x,.91,z),(.42,.50,.42),WOOD)
                m.box((x,.91,z+.217),(.028,.45,.018),PAPER,2)
    elif v==1:
        m.box((0,1.12,cargo_mid),(w+0.02,1.04,cargo_len),WHITE)
        for s in (-1,1):
            m.box((s*(w/2+.021),1.10,cargo_mid),(.02,.12,cargo_len*.75),color,2)
        for x in (-.25,.25):
            m.box((x,1.1,-l/2-.014),(.47,.90,.02),STEEL,1)
            m.box((x*.3,1.08,-l/2-.035),(.025,.35,.02),NAVY,2)
    else:
        # Small tipper body is level/parked, hydraulic strut visibly attaches.
        for s in (-1,1): m.box((s*w/2,.88,cargo_mid),(.08,.50,cargo_len),color)
        for z in (-l/2+.03,back-.05): m.box((0,.88,z),(w,.50,.06),color)
        for z in np.linspace(-l/2+.15,back-.15,4):
            for s in (-1,1): m.box((s*(w/2+.046),.88,z),(.025,.44,.06),PAPER,2)
        m.cyl((0,.44,-.58),(0,.63,-.15),.06,STEEL,1)
    m.features=[['short flatbed','drop-side rails','strapped wooden crates'],
                ['tall enclosed box body','rear split doors','cab-over proportions'],
                ['ribbed tipper bed','raised sidewalls','attached hydraulic ram']][v]


def medical_cross(m,x,y,z,size=.24,axis='x',color=RED):
    if axis=='x':
        m.box((x,y,z),(.024,size*.33,size),color,2)
        m.box((x,y,z),(.027,size,size*.33),color,2)
    else:
        m.box((x,y,z),(size*.33,size,.024),color,2)
        m.box((x,y,z),(size,size*.33,.027),color,2)


def beacons(m,y,z,width=.75):
    m.box((0,y,z),(width,.055,.16),NAVY)
    for x,col in [(-width*.27,RED),(width*.27,BLUE)]:
        m.box((x,y+.065,z),(width*.32,.09,.14),col,2)
    m.box((0,y+.049,z),(width*.16,.06,.13),PAPER,2)


def ambulance(m,v):
    l=[2.62,2.89,2.69][v];w=1.03
    wheels(m,w,[-l*.31,l*.31],.27)
    if v==0:
        m.box((0,.43,0),(.80,.16,l*.88),NAVY)
        side_prism(m,[(.47,-l/2),(1.46,-l/2),(1.46,.61),(.85,l/2),(.47,l/2)],w,WHITE)
        # Slightly sloped cab glazing, above uninterrupted medical stripe.
        for s in (-1,1):
            m.face([(s*(w/2+.008),.91,.62),(s*(w/2+.008),1.38,.62),(s*(w/2+.008),.91,l/2-.06)],WINDOW,2,(0,1,0))
        m.face([(-.44,.93,l/2-.075),(.44,.93,l/2-.075),(.44,1.38,.71),(-.44,1.38,.71)],WINDOW,2,(0,1,0))
        roof_y=1.49
    else:
        back=truck_cab(m,w,l,WHITE)
        if v==1:
            m.box((0,1.03,(-l/2+back-.035)/2),(w+.12,1.15,back-.035+l/2),WHITE)
            roof_y=1.63
        else:
            m.box((0,.97,(-l/2+back-.035)/2),(w,1.02,back-.035+l/2),WHITE)
            # Mountain response variant: equipment lockers and roof rescue basket.
            for x in (-.24,.24): m.beam((x,1.54,-1.0),(x,1.54,-.20),.045,color=ORANGE,mat=0)
            for z in np.linspace(-.97,-.22,6): m.beam((-.24,1.54,z),(.24,1.54,z),.025,color=ORANGE,mat=0)
            roof_y=1.52
    for s in (-1,1):
        xx=s*(w/2+(.072 if v==1 else .017))
        m.box((xx,.77,-.25),(.022,.15,l*.56),RED if v!=2 else ORANGE,2)
        medical_cross(m,xx+s*.016,1.12,-.43,.28)
        if v==2:
            m.box((xx,1.13,-.94),(.022,.34,.28),STEEL,1)
    for x in (-.25,.25):
        m.box((x,.98,-l/2-.014),(.47,.89,.02),PAPER,2)
        m.box((x,1.16,-l/2-.029),(.32,.26,.015),WINDOW,2)
    medical_cross(m,0,.83,-l/2-.045,.25,'z')
    beacons(m,roof_y,.50)
    fittings(m,w,l,.65)
    m.features=[['integrated ambulance van','tall medical cabin','rear observation windows'],
                ['separate box ambulance','wide medical module','cab-mounted beacons'],
                ['compact rescue truck','roof rescue stretcher','side equipment locker']][v]


def fire_engine(m,v):
    l=[3.10,3.45,3.12][v];w=1.10
    wheels(m,w,[-l*.33,l*.31] if v!=1 else [-l*.34,-l*.12,l*.32],.29)
    back=truck_cab(m,w,l,RED,1.09)
    mid=(-l/2+back-.04)/2;length=back-.04+l/2
    m.box((0,.89,mid),(w,.78,length),RED)
    for s in (-1,1):
        for z in np.linspace(-l/2+.31,back-.28,3):
            m.box((s*(w/2+.01),.94,z),(.022,.50,.45),STEEL,1)
            for yy in (.79,.88,.97,1.06): m.box((s*(w/2+.025),yy,z),(.01,.012,.41),WHITE,2)
        m.box((s*(w/2+.012),.64,mid),(.02,.075,length),PAPER,2)
    beacons(m,1.44,l/2-.55,.85)
    if v==0:
        # Twin roof hose reels + ladder; reel axles tie directly into roof brackets.
        for z in (-1.07,-.58):
            disc_x(m,0,1.42,z,.18,.40,YELLOW,16)
            for x in (-.23,.23):
                disc_x(m,x,1.42,z,.20,.045,STEEL,16,1)
                m.box((x,1.31,z),(.06,.16,.10),NAVY)
        for x in (-.35,.35): m.beam((x,1.34,-1.40),(x,1.34,-.05),.035,color=WHITE,mat=0)
        for z in np.linspace(-1.35,-.10,8): m.beam((-.35,1.34,z),(.35,1.34,z),.025,color=WHITE,mat=0)
    elif v==1:
        # Stowed telescoping ladder above an actual turntable, not floating.
        m.cyl((0,1.28,-.30),(0,1.40,-.30),.29,NAVY,1,16)
        for x in (-.24,.24):
            m.beam((x,1.45,-1.50),(x,1.45,.70),.045,color=STEEL)
            m.beam((x*.70,1.53,-1.36),(x*.70,1.53,.84),.034,color=WHITE,mat=0)
        for z in np.linspace(-1.42,.65,13): m.beam((-.24,1.45,z),(.24,1.45,z),.026,color=WHITE,mat=0)
        m.box((0,1.49,-1.49),(.62,.25,.30),ORANGE)
        for s in (-1,1): m.box((s*.57,.46,-.42),(.10,.14,.44),NAVY)
    else:
        # Tank tender: horizontal faceted water tank and hose outlet.
        m.cyl((0,.99,-l/2+.10),(0,.99,back-.12),.44,WHITE,0,12)
        for z in (-1.10,-.50):
            for x in (-.43,.43): m.box((x,1.01,z),(.035,.77,.055),RED)
        m.cyl((0,1.39,-.67),(0,1.49,-.67),.13,STEEL,1,12)
        m.cyl((0,.72,-l/2-.03),(0,.72,-l/2-.12),.09,YELLOW,1,12)
        m.box((0,.90,-l/2-.07),(.60,.28,.06),NAVY)
    m.features=[['pumper equipment bays','paired roof hose reels','stowed side-frame ladder'],
                ['three axles','turntable-supported telescoping ladder','stowed stabilizers'],
                ['faceted water tank','retaining straps','rear hose outlet']][v]


CATALOG=[
 ('bicycle','자전거','Bicycle',(0.65,1.85,1.25),bicycle,['바구니 시티 자전거','롱테일 화물 자전거','보조바퀴 어린이 자전거']),
 ('scooter','스쿠터','Scooter',(0.65,1.65,1.2),scooter,['스탠딩 킥스쿠터','좌석형 전동 스쿠터','배달 박스 스쿠터']),
 ('car','승용차','Passenger car',(1.25,2.60,1.4),car,['컴팩트 해치백','3박스 세단','루프랙 왜건']),
 ('bus','버스','Bus',(1.4,3.8,1.9),bus,['보닛형 스쿨버스','플랫프런트 시내버스','수하물함 관광버스']),
 ('delivery-van','배송 밴','Delivery van',(1.3,2.9,1.75),van,['소형 택배 밴','하이루프 냉장 밴','사다리랙 작업 밴']),
 ('truck','소형 화물차','Small truck',(1.4,3.4,1.9),truck,['적재함 상자 화물차','밀폐 박스 화물차','보강 리브 덤프트럭']),
 ('ambulance','구급차','Ambulance',(1.45,3.2,2.0),ambulance,['통합형 구급 밴','박스형 구급차','산악 구조 트럭']),
 ('fire-engine','소방차','Fire engine',(1.5,3.8,2.0),fire_engine,['호스릴 펌프차','3축 사다리차','물탱크 소방차']),
]


def metadata_patch(path,additions):
    data=path.read_bytes();length=struct.unpack_from('<I',data,12)[0]
    doc=json.loads(data[20:20+length])
    doc['asset']['generator']='EduWorld original vehicles / 8 families x 3 variants'
    for target in (doc['asset']['extras'],doc['meshes'][0]['extras']):
        target.update(additions)
        target['source']='original procedural vehicle geometry; work/build_vehicles.py; no third-party mesh or texture'
        target['lod']='single static low-poly mesh'
    payload=json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode('utf-8')
    payload+=b' '*(-len(payload)%4);tail=data[20+length:]
    path.write_bytes(struct.pack('<4sII',b'glTF',2,20+len(payload)+len(tail))+struct.pack('<I4s',len(payload),b'JSON')+payload+tail)
    return doc['asset']['extras']


def sheet(rows):
    cw,ch,header=380,360,80
    img=Image.new('RGB',(cw*3,ch*8+header),'#f2efe7');d=ImageDraw.Draw(img)
    d.text((20,20),'EduWorld 이동 수단 · 8종 × 3 = 24 GLB',font=font(27),fill='#344b63')
    for i,r in enumerate(rows):
        x=(i%3)*cw;y=header+(i//3)*ch
        thumb=Image.open(OUT/r['preview']).resize((320,320),Image.Resampling.LANCZOS)
        img.paste(thumb,(x+30,y))
        d.text((x+12,y+312),r['variationName'],font=font(17),fill='#344b63')
        dims=r['dimensionsGameUnits']
        d.text((x+12,y+337),f"{dims['width']:.2f} × {dims['depth']:.2f} × {dims['height']:.2f} 게임 단위",font=font(14),fill='#657983')
    img.save(OUT/'vehicles-overview-all.jpg',quality=93)


def catalog(rows):
    manifest={'collection':'EduWorld Vehicles 8 x 3','newPropCount':24,'variantsPerFamily':3,
              'units':'EduWorld game units','metersPerGameUnit':None,
              'axes':{'up':'+Y','front':'+Z','origin':'bottom center'},
              'static':True,'source':'work/build_vehicles.py','assets':rows,
              'overview':'vehicles-overview-all.jpg'}
    (OUT/'vehicles-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    with (OUT/'vehicles-catalog.csv').open('w',encoding='utf-8-sig',newline='') as f:
        fields=['family','variant','koreanName','variationName','glb','preview','width','depth','height','triangles','bytes']
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in rows:w.writerow({**{k:r[k] for k in fields if k in r},**r['dimensionsGameUnits']})
    lines=['# EduWorld 이동 수단 24종','',
      '8종을 각각 구조가 다른 3변형으로 제작했습니다. 기존 건물 중심 크기 5.2 × 4.8 × 5.84 게임 단위와 비례를 맞췄습니다.','',
      '- 단위: 게임 수치 그대로 저장. metersPerGameUnit: null. 미터 환산을 적용하지 않습니다.',
      '- 좌표: +Y 위, +Z 차량 앞, 바닥 중앙 피벗. 타이어 최저점 Y=0.',
      '- 스타일: 밝은 파스텔 도장, 아이보리와 금속 강조, 큰 단색 창문과 분리된 램프.',
      '- 외부 텍스처 없는 불투명 PBR + 선형 정점 색상. 창문은 게임 거리에서 읽히는 불투명 청록 유리 표현입니다.',
      '- 차량은 정적 메시이며 바퀴 회전, 도어 개폐, 조향, 라이트 애니메이션, 물리·충돌체를 포함하지 않습니다.',
      '- 개별 PNG는 동일 메시의 깊이 버퍼 렌더입니다. 게임 조명에서는 느낌이 달라질 수 있습니다.','',
      '| 종류 | 001 | 002 | 003 |','|---|---|---|---|']
    for slug,ko,en,dims,fn,labels in CATALOG:lines.append(f'| {ko} | {labels[0]} | {labels[1]} | {labels[2]} |')
    lines+=['','## 실제 파일과 치수','','치수는 가로 × 깊이 × 높이입니다. 구와 타이어가 찌그러지지 않게 균일 배율을 적용했습니다.','',
            '| 파일 | 변형 | 크기 | 삼각형 |','|---|---|---|---:|']
    for r in rows:
        ds=r['dimensionsGameUnits'];lines.append(f"| [{r['glb']}]({r['glb']}) | {r['variationName']} | {ds['width']:.3f} × {ds['depth']:.3f} × {ds['height']:.3f} | {r['triangles']:,} |")
    lines+=['','## 검사','',
      '24개 GLB의 독립 파일 구조, 정점·색·노멀 유한성, 인덱스 범위, 삼각형 면적과 winding, 바닥 접지와 중심 정렬, 게임 단위 및 범위 메타데이터를 바이너리에서 다시 읽어 확인했습니다.',
      '세 변형의 메시 해시가 모두 다릅니다. 차체·적재함·좌석·사다리 구조가 달라 색상만 바꾼 변형이 아닙니다.','',
      '![24개 전체 비교](vehicles-overview-all.jpg)']
    (OUT/'vehicles-spec-v1.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')


def main():
    OUT.mkdir(exist_ok=True)
    rows=[]
    for slug,ko,en,envelope,fn,labels in CATALOG:
        hashes=[]
        for v in range(3):
            envelope = (.56,1.40,.97) if slug=='bicycle' and v==2 else envelope
            m=Model(v);fn(m,v);m.fit(envelope)
            aid=f'ew3d-vehicle-{slug}-{v+1:03d}'
            glb=f'{aid}-v1.glb';png=f'{aid}-v1-preview.png'
            config={'assetId':aid,'koreanName':labels[v],'englishName':f'{en} variant {v+1}',
                    'category':f'vehicle.{slug}','colorTreatment':'bright pastel enamel; linear vertex colors; opaque pale windows and offset trim'}
            export_glb(m,str(OUT/glb),config,MATERIALS[:3])
            meta=metadata_patch(OUT/glb,{'variant':v+1,'variantName':labels[v],
                  'requestedEnvelopeGameUnitsXYZ':[envelope[0],envelope[2],envelope[1]],
                  'structuralFeatures':m.features,'animation':'none; static vehicle mesh',
                  'scaleMethod':'uniform fit preserving circular wheels',
                  'windowTreatment':'opaque pale glazing; inset panes offset from body surfaces',
                  'previewRenderer':'depth-buffer triangle rasterizer using identical mesh'})
            val=validate_glb(OUT/glb)
            render(m,OUT/png,width=768,yaw=-42,pitch=23)
            digest=hashlib.sha256(b''.join(np.array([p for t in m.tris[k] for p in t[:3]],dtype='<f4').tobytes() for k in sorted(m.tris))).hexdigest()
            hashes.append(digest)
            r={'family':slug,'variant':v+1,'koreanName':ko,'variationName':labels[v],
               'glb':glb,'preview':png,'dimensionsGameUnits':meta['nominalDimensionsGameUnits'],
               'triangles':meta['triangleCount'],'bytes':(OUT/glb).stat().st_size,
               'meshSHA256':digest,'features':m.features,'validation':val}
            rows.append(r);print(f'{slug} {v+1}: {meta["triangleCount"]} tris validated + PNG',flush=True)
        assert len(set(hashes))==3
    assert len(rows)==24
    sheet(rows);catalog(rows)
    print(f'COMPLETE {len(rows)} GLB + PNG; {sum(r["triangles"] for r in rows)} triangles',flush=True)


if __name__=='__main__':main()
