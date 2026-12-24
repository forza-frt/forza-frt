#!/usr/bin/env python3
"""Generates every ONE BLOCK sprite: SVG sources -> assets_src/*.svg -> assets/**/*.png (rsvg-convert).
One light model for everything: light from above, 4u thick lower lip, soft contact shadow."""
import os, subprocess, math, random
from concurrent.futures import ThreadPoolExecutor
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INK="#29272B"; jobs=[]
PAL=dict(blue="#6AADE0",green="#93C987",yellow="#F4C75D",red="#E88787",purple="#AA94D6",stone="#B9B4B0")
def mix(a,b,t):
    a=[int(a[i:i+2],16) for i in(1,3,5)];b=[int(b[i:i+2],16) for i in(1,3,5)]
    return "#%02X%02X%02X"%tuple(round(x+(y-x)*t) for x,y in zip(a,b))
dark=lambda c,t=.22:mix(c,"#3A2C50",t)
light=lambda c,t=.35:mix(c,"#FFFFFF",t)
DEFS='<defs><filter id="s" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="3"/></filter><filter id="s1" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="1.2"/></filter></defs>'
def out(path,body,w=100,h=100,px=192,defs=""):
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {w} {h}" width="{w}" height="{h}">{DEFS}{defs}{body}</svg>'
    src=os.path.join(R,"assets_src",path+".svg");dst=os.path.join(R,"assets",path+".png")
    os.makedirs(os.path.dirname(src),exist_ok=True);os.makedirs(os.path.dirname(dst),exist_ok=True)
    open(src,"w").write(svg);jobs.append((src,dst,px))
def rr(x,y,w,h,r,f,extra=""): return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{f}" {extra}/>'
def shadow(x=10,y=20,w=80,h=76,r=22,o=.2): return rr(x,y,w,h,r,"#5B4A3E",f'opacity="{o}" filter="url(#s)"')
def cushion(c,x=8,y=6,w=84,h=84,r=22,lip=9):
    """soft cube: lip, face with vertical gradient, top rim light"""
    g=f'g{c[1:]}'
    return (f'<defs><linearGradient id="{g}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{light(c,.22)}"/><stop offset="1" stop-color="{c}"/></linearGradient></defs>'
      +rr(x,y+4,w,h,r,dark(c))+rr(x,y,w,h-lip+4,r,f"url(#{g})")
      +f'<path d="M{x+r*.75} {y+5} H{x+w-r*.75}" stroke="#fff" stroke-width="4" stroke-linecap="round" opacity=".5"/>')
def star(cx,cy,r,k=.5,n=5,rot=-90):
    p=[]
    for i in range(n*2):
        a=math.radians(rot+i*180/n);q=r if i%2==0 else r*k;p.append(f"{cx+q*math.cos(a):.2f},{cy+q*math.sin(a):.2f}")
    return " ".join(p)
def emblem(name,f,cx=50,cy=47,s=1.0,stroke="none",sw=0):
    a=f'fill="{f}" stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round"'
    b={"blue":f'<circle cx="0" cy="0" r="15" {a}/>',
       "green":f'<path d="M0 -15 L15 12 H-15 Z" {a} />',
       "yellow":f'<polygon points="{star(0,1,18,.52)}" {a}/>',
       "red":f'<path d="M0 15 C-26 -3 -13 -20 0 -8 C13 -20 26 -3 0 15 Z" {a}/>',
       "purple":f'<path d="M0 -18 L15 0 L0 18 L-15 0 Z" {a}/>',
       "stone":f'<circle cx="-9" cy="-4" r="8" {a}/><circle cx="11" cy="9" r="6" {a}/><circle cx="10" cy="-11" r="4" {a}/>'}[name]
    return f'<g transform="translate({cx} {cy}) scale({s})">{b}</g>'
# ---------------------------------------------------------------- blocks + targets
for n,c in PAL.items():
    face=light(c,.62) if n!="stone" else dark(c,.12)
    out(f"blocks/block_{n}",shadow()+cushion(c)+emblem(n,face,stroke=face,sw=4 if n!="stone" else 0))
    if n=="stone":continue
    out(f"tiles/target_{n}",rr(9,9,82,82,22,light(c,.55))+rr(9,9,82,82,22,"none",f'stroke="{c}" stroke-width="5" stroke-dasharray="15 9.4" stroke-linecap="round"')
        +emblem(n,"#FFFFFF",cy=50,s=.95,stroke=c,sw=4))
    out(f"tiles/target_{n}_done",rr(5,5,90,90,24,light(c,.35))+rr(5,5,90,90,24,"none",f'stroke="#fff" stroke-width="5"'))
out("blocks/glow",'<defs><radialGradient id="r"><stop offset=".3" stop-color="#fff" stop-opacity=".9"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient></defs><circle cx="50" cy="50" r="50" fill="url(#r)"/>')
# ---------------------------------------------------------------- floors, walls
FL=dict(garden=("#EAF1DA","#E0EACC"),ice=("#F3F8FC","#E8F1F8"),space=("#E9E4F6","#DFD8F0"))
for w,(a,b) in FL.items():
    for k,c in(("a",a),("b",b)): out(f"tiles/{w}_floor_{k}",rr(1.5,1.5,97,97,16,c)+rr(1.5,1.5,97,97,16,"none",f'stroke="#fff" stroke-width="2" opacity=".55"'))
def hedge(v):
    c="#86AE8E";random.seed(v);b=shadow(o=.16)+cushion(c,5,3,90,90,28,10)
    for x,y,r in((26,28,13),(52,22,15),(76,30,12),(24,54,13),(52,50,17),(77,55,13),(38,70,11),(64,70,11)):
        b+=f'<circle cx="{x}" cy="{y}" r="{r}" fill="{light(c,.16)}" opacity=".75"/><path d="M{x-r*.55} {y-r*.35} A{r*.65} {r*.65} 0 0 1 {x+r*.45} {y-r*.45}" stroke="{light(c,.5)}" stroke-width="3" fill="none" stroke-linecap="round" opacity=".8"/>'
    if v:
        for x,y,pc in((32,40,"#FFFFFF"),(68,58,"#F7C9CF"))[:v]:
            for i in range(5):b+=f'<circle cx="{x+6.2*math.cos(i*1.2566-1.57):.1f}" cy="{y+6.2*math.sin(i*1.2566-1.57):.1f}" r="4.6" fill="{pc}"/>'
            b+=f'<circle cx="{x}" cy="{y}" r="3.8" fill="#F4C75D"/>'
    return b
def snow(v):
    c="#A9C3DC";b=shadow(o=.16)+cushion(c,5,3,90,90,20,10)
    b+='<path d="M5 24 Q5 3 26 3 H74 Q95 3 95 24 V34 Q88 46 80 36 Q72 30 66 42 Q58 54 49 40 Q42 32 33 38 Q24 46 18 38 Q10 34 5 40 Z" fill="#FFFFFF"/><path d="M5 40 Q10 34 18 38 Q24 46 33 38 Q42 32 49 40 Q58 54 66 42 Q72 30 80 36 Q88 46 95 34" fill="none" stroke="#DCE9F4" stroke-width="3"/>'
    if v:b+='<path d="M26 58 L36 70 M70 56 L62 68" stroke="#fff" stroke-width="4" stroke-linecap="round" opacity=".6"/>'
    if v>1:b+=f'<g stroke="#8FB0CF" stroke-width="3" stroke-linecap="round">'+"".join(f'<path d="M50 67 L{50+9*math.cos(i*1.047):.1f} {67+9*math.sin(i*1.047):.1f}"/>' for i in range(6))+'</g>'
    return b
def rock(v):
    c="#7B74A6";b=shadow(o=.2)+cushion(c,5,3,90,90,22,10)
    cr=[((32,34,10),(66,56,13),(64,26,5),(30,66,6)),((60,34,12),(30,60,9),(28,28,5),(70,68,5)),((50,46,16),(24,24,4),(78,70,5),(76,24,4))][v]
    for x,y,r in cr:b+=f'<circle cx="{x}" cy="{y}" r="{r}" fill="{dark(c,.28)}"/><path d="M{x-r*.8} {y+r*.55} A{r} {r} 0 0 0 {x+r*.8} {y+r*.55}" stroke="{light(c,.35)}" stroke-width="2.5" fill="none" stroke-linecap="round"/>'
    if v==2:b+=f'<polygon points="{star(50,46,9,.5)}" fill="#F4D98A"/>'
    return b
for i in range(3):
    out(f"tiles/garden_wall_{i}",hedge(i));out(f"tiles/ice_wall_{i}",snow(i));out(f"tiles/space_wall_{i}",rock(i))
out("tiles/ice",'<defs><linearGradient id="i" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#D3ECFB"/><stop offset="1" stop-color="#AFD8F3"/></linearGradient></defs>'
  +rr(1.5,1.5,97,97,16,"url(#i)")+rr(1.5,1.5,97,97,16,"none",'stroke="#fff" stroke-width="3" opacity=".8"')
  +'<g stroke="#fff" stroke-linecap="round" fill="none"><path d="M22 44 L44 22" stroke-width="7" opacity=".85"/><path d="M34 52 L54 32" stroke-width="4" opacity=".6"/><path d="M58 80 L80 58" stroke-width="6" opacity=".7"/></g>')
# ---------------------------------------------------------------- portals, switches, doors
for i,(c,d) in enumerate((("#56C2C6","#2E8C98"),("#EF9CC4","#C2608F"))):
    b=rr(4,4,92,92,30,light(c,.6))+f'<circle cx="50" cy="50" r="39" fill="{c}"/><circle cx="50" cy="50" r="39" fill="none" stroke="#fff" stroke-width="5"/><circle cx="50" cy="50" r="29" fill="{d}"/>'
    mark=f'<circle cx="50" cy="50" r="7" fill="#fff"/>' if i==0 else f'<rect x="43.5" y="43.5" width="13" height="13" rx="3" fill="#fff" transform="rotate(45 50 50)"/>'
    out(f"tiles/portal_{i}",b+mark)
    out(f"tiles/portal_swirl_{i}","".join(f'<path d="M50 24 A26 26 0 0 1 74 42" stroke="#fff" stroke-width="5" fill="none" stroke-linecap="round" opacity=".75" transform="rotate({a} 50 50)"/>' for a in(0,120,240)))
GR=["#F0A36B","#7E8BD8","#4FB3A5","#D98BC6"]
for g,c in enumerate(GR):
    latch=g>=2
    for on in(0,1):
        base=rr(8,8,84,84,24 if not latch else 42,light(c,.62) if not on else light(c,.35))+rr(8,8,84,84,24 if not latch else 42,"none",f'stroke="{c}" stroke-width="4"')
        y=0 if on else -5
        shape=(lambda x,yy,f:rr(24+x,24+yy,52,52,15,f)) if not latch else (lambda x,yy,f:f'<circle cx="{50+x}" cy="{50+yy}" r="26" fill="{f}"/>')
        b=base+shape(0,5,dark(c,.3))+shape(0,y+(3 if on else 0),light(c,.25) if on else c)
        b+=(f'<path d="M39 {51+y+3 if on else 50+y} l8 8 l14 -15" stroke="#fff" stroke-width="6" fill="none" stroke-linecap="round" stroke-linejoin="round"/>' if on
            else (f'<path d="M50 36 V54 M41 47 L50 56 L59 47" stroke="#fff" stroke-width="6" fill="none" stroke-linecap="round" stroke-linejoin="round" transform="translate(0 -1)"/>'))
        out(f"tiles/switch_{g}_{'on' if on else 'off'}",b)
    out(f"tiles/door_{g}_frame",rr(2,2,96,96,18,light(c,.68))+rr(4.5,4.5,91,91,17,"none",f'stroke="{c}" stroke-width="5" stroke-dasharray="1 11" stroke-linecap="round"'))
    half=lambda x,m:rr(x,10,42,84,12,dark(c,.28))+rr(x,5,42,82,12,c)+rr(x+7,14,28,26,8,light(c,.3))+rr(x+7,50,28,26,8,light(c,.3))+(f'<circle cx="{m}" cy="45" r="4.5" fill="#fff"/>')
    out(f"tiles/door_{g}_left",half(7,43));out(f"tiles/door_{g}_right",half(51,57))
# ---------------------------------------------------------------- character "Pim" (canvas 100x140, cube in the lower 100)
SK=dict(midnight="#5A5270",snow="#F6F1EA",coral="#F08F6E",mint="#7CCDB4",sky="#7CB7EA",sunny="#F3C052",lilac="#B59AE0",cocoa="#9A7462")
def T(b,y=40):return f'<g transform="translate(0 {y})">{b}</g>'
for n,c in SK.items():
    cheek="#F2A0A6" if n not in("coral",) else "#F9C1AE"
    b=shadow(12,24,76,72,24,.24)+rr(22,84,20,11,5.5,dark(c,.42))+rr(58,84,20,11,5.5,dark(c,.42))+cushion(c,9,8,82,80,26,8)
    b+=f'<ellipse cx="23" cy="60" rx="7" ry="4.6" fill="{cheek}" opacity=".85"/><ellipse cx="77" cy="60" rx="7" ry="4.6" fill="{cheek}" opacity=".85"/>'
    out(f"characters/body_{n}",T(b),100,140,192)
eye=lambda x:f'<ellipse cx="{x}" cy="46" rx="11" ry="13" fill="#fff"/><ellipse cx="{x}" cy="47.5" rx="7.4" ry="9.4" fill="{INK}"/><circle cx="{x+2.6}" cy="43.4" r="3" fill="#fff"/>'
out("characters/eyes_open",T(eye(35)+eye(65)),100,140,192)
out("characters/eyes_blink",T('<g stroke="#fff" stroke-width="5" stroke-linecap="round" fill="none"><path d="M26 48 H44"/><path d="M56 48 H74"/></g>'),100,140,192)
out("characters/eyes_happy",T('<g stroke="#fff" stroke-width="5.5" stroke-linecap="round" fill="none"><path d="M26 50 Q35 36 44 50"/><path d="M56 50 Q65 36 74 50"/></g>'),100,140,192)
out("characters/mouth_smile",T('<path d="M45 60 Q50 66 55 60" stroke="#fff" stroke-width="3.6" stroke-linecap="round" fill="none"/>'),100,140,192)
out("characters/mouth_open",T('<path d="M43 58 H57 Q57 69 50 69 Q43 69 43 58 Z" fill="#fff"/>'),100,140,192)
AC=dict(
 sprout='<path d="M50 48 Q49 36 50 28" stroke="#6E9E5C" stroke-width="4.5" fill="none" stroke-linecap="round"/><path d="M50 30 Q34 32 30 16 Q47 14 50 30Z" fill="#93C987"/><path d="M50 30 Q64 30 70 12 Q52 12 50 30Z" fill="#A9D79D"/>',
 beanie='<circle cx="50" cy="16" r="8.5" fill="#fff"/><path d="M18 54 Q18 20 50 20 Q82 20 82 54 Z" fill="#E88787"/><path d="M37 23 Q33 38 34 50 M63 23 Q67 38 66 50 M50 20 V50" stroke="#D66F74" stroke-width="3" fill="none"/>'+rr(13,47,74,14,7,"#fff")+rr(13,56,74,5,2.5,"#E9E2DA"),
 bow='<g transform="translate(70 46) rotate(14)"><path d="M0 0 Q-24 -18 -24 0 Q-24 18 0 0Z" fill="#EF9CC4"/><path d="M0 0 Q24 -18 24 0 Q24 18 0 0Z" fill="#EF9CC4"/><path d="M-6 0 L-17 -4 M6 0 L17 -4" stroke="#D77BA9" stroke-width="2.5" stroke-linecap="round"/><circle r="6.5" fill="#D77BA9"/></g>',
 crown='<path d="M26 50 L22 22 L38 34 L50 14 L62 34 L78 22 L74 50 Z" fill="#F4C75D" stroke="#F4C75D" stroke-width="5" stroke-linejoin="round"/><path d="M26 50 H74" stroke="#D9A53C" stroke-width="7" stroke-linecap="round"/><circle cx="50" cy="36" r="4.5" fill="#E88787"/><circle cx="35" cy="42" r="3" fill="#fff"/><circle cx="65" cy="42" r="3" fill="#fff"/>',
 headphones=f'<path d="M11 84 V76 Q11 40 50 40 Q89 40 89 76 V84" stroke="#6AADE0" stroke-width="7" fill="none"/>'+rr(3,72,15,30,7.5,"#4F8FC0")+rr(82,72,15,30,7.5,"#4F8FC0"),
 antenna='<path d="M50 48 V24" stroke="#8B86A8" stroke-width="4.5" stroke-linecap="round"/><circle cx="50" cy="18" r="9" fill="#56C2C6"/><circle cx="47" cy="15" r="3" fill="#fff" opacity=".9"/><ellipse cx="50" cy="49" rx="11" ry="4.5" fill="#8B86A8"/>',
 party='<path d="M30 52 L52 8 L72 52 Z" fill="#AA94D6" stroke="#AA94D6" stroke-width="4" stroke-linejoin="round"/><path d="M41 32 L62 30 M36 44 L68 42" stroke="#F4C75D" stroke-width="4.5" stroke-linecap="round"/><circle cx="52" cy="9" r="7" fill="#fff"/><path d="M30 53 Q51 60 72 53" stroke="#fff" stroke-width="5" stroke-linecap="round" fill="none"/>')
for n,b in AC.items(): out(f"characters/acc_{n}",b,100,140,192)
# ---------------------------------------------------------------- effects
for n,c in PAL.items(): out(f"ui/confetti_{n}",rr(20,30,60,40,14,c),px=32)
out("ui/hint_arrow",f'<circle cx="50" cy="53" r="30" fill="#3A2C50" opacity=".22" filter="url(#s)"/><circle cx="50" cy="50" r="30" fill="#fff"/><circle cx="50" cy="50" r="24" fill="#F08F6E"/><path d="M39 54 L50 42 L61 54" stroke="#fff" stroke-width="8" fill="none" stroke-linecap="round" stroke-linejoin="round"/>')
out("ui/puff",'<circle cx="50" cy="50" r="44" fill="#fff"/>',px=48)
out("ui/star_full",f'<g transform="translate(0 4)"><polygon points="{star(50,54,40,.56)}" fill="#D79F34" stroke="#D79F34" stroke-width="12" stroke-linejoin="round"/></g><polygon points="{star(50,50,40,.56)}" fill="#F4C75D" stroke="#F4C75D" stroke-width="12" stroke-linejoin="round"/><path d="M34 40 Q42 36 45 27" stroke="#fff" stroke-width="5" stroke-linecap="round" fill="none" opacity=".75"/>')
out("ui/star_empty",f'<polygon points="{star(50,51,40,.56)}" fill="#E7DCCB" stroke="#E7DCCB" stroke-width="12" stroke-linejoin="round"/>')
# ---------------------------------------------------------------- icons: white, tinted by the UI
def icon(n,b,fill=False): out(f"ui/icon_{n}",f'<g fill="none" stroke="#fff" stroke-width="10" stroke-linecap="round" stroke-linejoin="round">{b}</g>',px=96)
F='fill="#fff"'; N='fill="#fff" stroke="none"'
icon("undo",'<path d="M34 20 L16 38 L34 56"/><path d="M18 38 H60 Q84 38 84 60 Q84 80 60 80 H40"/>')
icon("restart",'<path d="M79 36 A33 33 0 1 0 83 55"/><path d="M82 14 V37 H59"/>')
icon("hint",f'<path d="M36 68 Q36 60 29 52 A27 27 0 1 1 71 52 Q64 60 64 68 Z"/><path d="M39 85 H61"/>')
icon("pause",'<path d="M34 22 V78 M66 22 V78" stroke-width="16"/>')
icon("play",f'<path d="M34 22 L78 50 L34 78 Z" {F}/>')
icon("home",'<path d="M14 50 L50 18 L86 50"/><path d="M25 45 V82 H75 V45"/>')
icon("back",'<path d="M60 20 L30 50 L60 80"/>');icon("next",'<path d="M40 20 L70 50 L40 80"/>')
icon("close",'<path d="M25 25 L75 75 M75 25 L25 75"/>');icon("check",'<path d="M18 54 L40 76 L82 28" stroke-width="13"/>')
icon("lock",f'<path d="M32 46 V34 Q32 16 50 16 Q68 16 68 34 V46"/><rect x="22" y="46" width="56" height="38" rx="8" {F}/>')
icon("share",'<path d="M50 60 V14 M31 32 L50 13 L69 32"/><path d="M28 48 H20 V86 H80 V48 H72"/>')
icon("settings","".join(f'<rect x="42" y="6" width="16" height="20" rx="5" {N} transform="rotate({a} 50 50)"/>' for a in range(0,360,45))+'<circle cx="50" cy="50" r="25" stroke-width="15"/>')
icon("sound",f'<path d="M14 40 H28 L48 22 V78 L28 60 H14 Z" {F}/><path d="M64 36 Q74 50 64 64 M76 24 Q94 50 76 76"/>')
icon("music",f'<path d="M38 74 V24 L80 16 V66"/><circle cx="27" cy="74" r="11" {F} stroke-width="4"/><circle cx="69" cy="66" r="11" {F} stroke-width="4"/>')
icon("haptics",'<rect x="32" y="14" width="36" height="72" rx="8"/><path d="M14 36 V64 M86 36 V64"/>')
icon("dpad",'<path d="M36 14 H64 V36 H86 V64 H64 V86 H36 V64 H14 V36 H36 Z"/>')
icon("calendar",f'<rect x="14" y="22" width="72" height="64" rx="12"/><path d="M14 42 H86 M34 12 V28 M66 12 V28"/><circle cx="50" cy="63" r="8" {N}/>')
icon("stats",'<path d="M22 82 V54 M50 82 V20 M78 82 V38" stroke-width="16"/>')
icon("hanger",'<path d="M41 28 Q41 16 51 16 Q61 16 60 27 Q59 34 50 38 L14 68 Q10 80 22 80 H78 Q90 80 86 68 L50 38"/>')
icon("flame",f'<path d="M50 10 Q80 38 76 62 Q72 88 50 88 Q28 88 24 62 Q23 48 34 38 Q38 50 46 48 Q40 28 50 10 Z" {F} stroke-width="4"/>')
icon("restore",'<path d="M50 14 V60 M31 43 L50 62 L69 43 M20 84 H80"/>')
icon("noads",'<circle cx="50" cy="50" r="36"/><path d="M25 25 L75 75"/>')
icon("moves",'<path d="M50 12 V88 M12 50 H88 M38 24 L50 12 L62 24 M38 76 L50 88 L62 76 M24 38 L12 50 L24 62 M76 38 L88 50 L76 62" stroke-width="8"/>')
# ---------------------------------------------------------------- backgrounds 720x1480 (cover)
W,H=720,1480
def bg(n,top,bot,b): out(f"backgrounds/{n}",f'<defs><linearGradient id="b" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{top}"/><stop offset="1" stop-color="{bot}"/></linearGradient></defs><rect width="{W}" height="{H}" fill="url(#b)"/>'+b,W,H,W)
cloud=lambda x,y,s,o=.8,c="#fff":f'<g transform="translate({x} {y}) scale({s})" fill="{c}" opacity="{o}"><rect x="-70" y="-18" width="140" height="40" rx="20"/><circle cx="-24" cy="-20" r="30"/><circle cx="22" cy="-26" r="38"/></g>'
tree=lambda x,y,s,c:f'<g transform="translate({x} {y}) scale({s})"><rect x="-6" y="-20" width="12" height="40" rx="6" fill="#C9AE8C"/><rect x="-34" y="-92" width="68" height="84" rx="30" fill="{c}"/><rect x="-22" y="-80" width="20" height="8" rx="4" fill="#fff" opacity=".35"/></g>'
hills=lambda c1,c2,c3:f'<path d="M0 1220 Q160 1120 360 1200 T720 1170 V1480 H0Z" fill="{c1}"/><path d="M0 1300 Q200 1220 400 1290 T720 1260 V1480 H0Z" fill="{c2}"/><path d="M0 1390 Q240 1320 460 1380 T720 1360 V1480 H0Z" fill="{c3}"/>'
bg("garden","#FBF4E6","#F3EFD8",cloud(130,190,.9)+cloud(600,320,1.1,.7)+cloud(330,90,.6,.6)+hills("#E1EBCB","#D3E3BC","#C6DAAF")+tree(90,1225,.9,"#B4D3A3")+tree(640,1200,1.1,"#BFD9AC")+tree(560,1290,.8,"#A9CC9A")
   +"".join(f'<circle cx="{x}" cy="{y}" r="6" fill="{c}"/>' for x,y,c in((60,1400,"#F7C9CF"),(180,1370,"#fff"),(300,1420,"#F4DC98"),(430,1440,"#fff"),(560,1400,"#F7C9CF"),(680,1430,"#F4DC98"))))
mt=lambda x,y,s,c:f'<g transform="translate({x} {y}) scale({s})"><path d="M-150 0 L-16 -200 Q0 -222 16 -200 L150 0Z" fill="{c}"/><path d="M-58 -138 L-16 -200 Q0 -222 16 -200 L58 -138 Q40 -118 24 -138 Q6 -116 -12 -136 Q-34 -116 -58 -138Z" fill="#fff"/></g>'
random.seed(4)
bg("ice","#F7F3EC","#DDECF6",cloud(560,170,1,.9)+cloud(140,300,.8,.7)+mt(170,1270,1.2,"#D3E4F1")+mt(560,1280,1.5,"#C9DDED")+hills("#E6F1F8","#EFF6FB","#FAFDFF")+"".join(f'<circle cx="{random.randint(10,710)}" cy="{random.randint(20,1200)}" r="{random.choice((3,4,6))}" fill="#fff" opacity=".9"/>' for _ in range(46)))
random.seed(9)
bg("space","#E6DEF3","#CFC4E8","".join(f'<circle cx="{random.randint(10,710)}" cy="{random.randint(20,1300)}" r="{random.choice((2,3,4))}" fill="#fff" opacity=".85"/>' for _ in range(60))
   +"".join(f'<polygon points="{star(x,y,r,.42,4)}" fill="#fff"/>' for x,y,r in((110,150,13),(620,420,11),(80,900,10),(660,980,13)))
   +'<circle cx="600" cy="190" r="62" fill="#F3CFA6"/><path d="M548 158 Q600 176 652 154 M540 200 Q600 220 660 198" stroke="#E9BB88" stroke-width="10" fill="none" stroke-linecap="round"/><ellipse cx="600" cy="192" rx="104" ry="20" fill="none" stroke="#fff" stroke-width="9" opacity=".75" transform="rotate(-14 600 190)"/>'
   +'<circle cx="96" cy="420" r="30" fill="#B9DCE3"/><circle cx="86" cy="412" r="7" fill="#A2CBD4"/>'
   +'<path d="M0 1290 Q360 1160 720 1290 V1480 H0Z" fill="#BDB0DE"/><path d="M0 1370 Q360 1260 720 1370 V1480 H0Z" fill="#AC9DD2"/><circle cx="180" cy="1350" r="22" fill="#A08FC9"/><circle cx="520" cy="1330" r="30" fill="#A08FC9"/><circle cx="380" cy="1420" r="18" fill="#9B8AC5"/>')
bg("menu","#FBF5EA","#F5E9D4",'<g opacity=".55">'+cloud(120,230,1,.9)+cloud(610,150,.8,.9)+'</g>'
   +"".join(f'<rect x="{x}" y="{y}" width="{s}" height="{s}" rx="{s*.26}" fill="{c}" opacity=".28" transform="rotate({a} {x+s/2} {y+s/2})"/>' for x,y,s,c,a in((40,420,60,"#6AADE0",-12),(620,520,74,"#E88787",14),(590,890,52,"#F4C75D",-10),(50,820,80,"#93C987",10),(330,60,44,"#AA94D6",18)))
   +hills("#F1DFC2","#EBD5B3","#E4CBA5"))
# ---------------------------------------------------------------- brand
def pim(x,y,s,acc="sprout",mouth=True):
    c=SK["midnight"]
    return f'<g transform="translate({x} {y}) scale({s})">'+T(shadow(12,24,76,72,24,.24)+rr(22,84,20,11,5.5,dark(c,.42))+rr(58,84,20,11,5.5,dark(c,.42))+cushion(c,9,8,82,80,26,8)+'<ellipse cx="23" cy="60" rx="7" ry="4.6" fill="#F2A0A6" opacity=".85"/><ellipse cx="77" cy="60" rx="7" ry="4.6" fill="#F2A0A6" opacity=".85"/>'+eye(35)+eye(65)+'<path d="M45 60 Q50 66 55 60" stroke="#fff" stroke-width="3.6" stroke-linecap="round" fill="none"/>')+(AC[acc] if acc else "")+'</g>'
def block(n,x,y,s):
    c=PAL[n];f=light(c,.62);return f'<g transform="translate({x} {y}) scale({s})">'+shadow()+cushion(c)+emblem(n,f,stroke=f,sw=4)+'</g>'
txt=lambda t,x,y,s,f=INK,a="start",sp=0:f'<text x="{x}" y="{y}" font-family="Fredoka" font-weight="700" font-size="{s}" fill="{f}" text-anchor="{a}" letter-spacing="{sp}">{t}</text>'
out("ui/logo",txt("ONE",330,135,160,a="middle",sp=6)+txt("BL",52,335,170,sp=6)+pim(252,143,1.44)+txt("CK",404,335,170,sp=6),660,365,990)
art=pim(66,92,2.55)+block("yellow",296,190,2.35)
sky='<defs><linearGradient id="k" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#BFE3F7"/><stop offset="1" stop-color="#8CC6EC"/></linearGradient></defs><rect width="512" height="512" fill="url(#k)"/>'
ground='<path d="M0 420 H512 V512 H0Z" fill="#B7DBA4"/><path d="M0 420 H512" stroke="#CBE8BC" stroke-width="14"/>'
one=lambda s,x,y:pim(x,y,s)
out("icons/icon",sky+cloud(110,110,.8,.75)+cloud(420,90,.6,.7)+ground+one(3.7,71,-42),512,512,1024)
out("icons/icon_foreground",one(2.35,98.5,40),432,432,432)
out("icons/icon_background",'<defs><linearGradient id="k" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#BFE3F7"/><stop offset="1" stop-color="#8CC6EC"/></linearGradient></defs><rect width="432" height="432" fill="url(#k)"/><path d="M0 330 H432 V432 H0Z" fill="#B7DBA4"/>',432,432,432)
out("icons/icon_monochrome",f'<defs><mask id="m"><rect width="432" height="432" fill="#fff"/><ellipse cx="180" cy="226" rx="22" ry="28" fill="#000"/><ellipse cx="252" cy="226" rx="22" ry="28" fill="#000"/></mask></defs><rect x="118" y="142" width="196" height="186" rx="58" fill="#fff" mask="url(#m)"/>',432,432,432)
out("icons/boot_splash",pim(150,90,3),600,600,600)
out("icons/feature_graphic",sky.replace('width="512" height="512"','width="1024" height="500"')+cloud(140,110,1)+cloud(880,90,.9)+'<path d="M0 410 H1024 V500 H0Z" fill="#B7DBA4"/>'+pim(560,122,2.4)+block("yellow",788,222,2.1)+txt("ONE BLOCK",60,235,104)+txt("MOVE. PUSH. SOLVE.",64,300,42,"#4F6E85"),1024,500,1024)
with ThreadPoolExecutor(4) as ex: r=list(ex.map(lambda j:subprocess.run(["rsvg-convert","-w",str(j[2]),"-o",j[1],j[0]],capture_output=True,text=True),jobs))
bad=[(j[0],x.stderr) for j,x in zip(jobs,r) if x.returncode];print(len(jobs),"sprites",bad)
