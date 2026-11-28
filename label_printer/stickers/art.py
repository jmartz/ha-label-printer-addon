"""Toddler sticker artwork: original black-and-white line drawings.

Each entry is (caption, svg_body). Bodies are drawn in a 600x480 viewBox with
thick strokes so they survive a 300 dpi thermal printer. This file is only used
at build time (render.py turns it into PNGs in ./png); the add-on loads the
PNGs, so nothing here needs a browser at runtime.

All drawings are generic and original: no brands, logos or known characters.
"""

S = 'stroke="#000" stroke-width="10" stroke-linejoin="round" stroke-linecap="round"'
W = f'fill="#fff" {S}'          # white shape, black outline
B = f'fill="#000" {S}'          # solid black shape
N = f'fill="none" {S}'          # outline only


def wheel(cx, cy, r=46):
    return (f'<circle cx="{cx}" cy="{cy}" r="{r}" {B}/>'
            f'<circle cx="{cx}" cy="{cy}" r="{r*0.45:.0f}" fill="#fff"/>'
            f'<circle cx="{cx}" cy="{cy}" r="{r*0.15:.0f}" fill="#000"/>')


def ground(y=392):
    return f'<line x1="20" y1="{y}" x2="580" y2="{y}" {S}/>'


def eye(cx, cy, r=14):
    return (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#000"/>'
            f'<circle cx="{cx + r*0.35:.0f}" cy="{cy - r*0.35:.0f}" r="{r*0.33:.0f}" fill="#fff"/>')


def window(x, y, w, h, r=10):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" {W}/>'


def cab(x, y=170, w=150, h=180):
    """Truck cab facing right, window at top right."""
    return (f'<path d="M{x},{y+h} V{y+20} Q{x},{y} {x+20},{y} H{x+w-50} '
            f'L{x+w},{y+70} V{y+h} Z" {W}/>'
            f'<path d="M{x+20},{y+18} H{x+w-58} L{x+w-18},{y+70} H{x+20} Z" {W}/>'
            f'<line x1="{x+w-18}" y1="{y+h-40}" x2="{x+w}" y2="{y+h-40}" {S}/>'
            f'<rect x="{x+w-8}" y="{y+90}" width="16" height="22" rx="4" {B}/>')


ART = {}

# ---------------------------------------------------------------- vehicles
ART["garbage_truck"] = ("GARBAGE TRUCK!", f"""
{ground()}
<rect x="40" y="110" width="330" height="236" rx="22" {W}/>
<line x1="110" y1="130" x2="110" y2="326" {S}/>
<line x1="180" y1="130" x2="180" y2="326" {S}/>
<line x1="250" y1="130" x2="250" y2="326" {S}/>
<line x1="320" y1="130" x2="320" y2="326" {S}/>
<rect x="40" y="96" width="330" height="30" rx="12" {B}/>
{cab(370)}
<rect x="530" y="300" width="54" height="84" rx="8" {W}/>
<rect x="524" y="286" width="66" height="18" rx="6" {B}/>
<line x1="548" y1="318" x2="548" y2="368" {S}/><line x1="566" y1="318" x2="566" y2="368" {S}/>
{wheel(115, 350)}{wheel(275, 350)}{wheel(445, 350)}
""")

ART["dump_truck"] = ("DUMP TRUCK!", f"""
{ground()}
<path d="M120,200 Q160,130 210,170 Q250,110 300,160 Q340,120 360,190 Z" {B}/>
<path d="M40,170 L380,200 L370,330 L70,330 Z" {W}/>
<line x1="90" y1="210" x2="100" y2="320" {S}/><line x1="170" y1="215" x2="175" y2="322" {S}/>
<line x1="250" y1="222" x2="252" y2="324" {S}/><line x1="325" y1="228" x2="324" y2="326" {S}/>
<rect x="60" y="326" width="330" height="22" rx="8" {B}/>
{cab(390)}
{wheel(130, 350)}{wheel(250, 350)}{wheel(470, 350)}
""")

ART["fire_truck"] = ("FIRE TRUCK!", f"""
{ground()}
<rect x="30" y="170" width="400" height="176" rx="16" {W}/>
<line x1="30" y1="230" x2="430" y2="230" {S}/>
<rect x="60" y="92" width="340" height="44" rx="10" {N}/>
<line x1="110" y1="92" x2="110" y2="136" {S}/><line x1="160" y1="92" x2="160" y2="136" {S}/>
<line x1="210" y1="92" x2="210" y2="136" {S}/><line x1="260" y1="92" x2="260" y2="136" {S}/>
<line x1="310" y1="92" x2="310" y2="136" {S}/><line x1="360" y1="92" x2="360" y2="136" {S}/>
<line x1="120" y1="136" x2="120" y2="170" {S}/><line x1="340" y1="136" x2="340" y2="170" {S}/>
<circle cx="250" cy="288" r="36" {W}/><circle cx="250" cy="288" r="14" {B}/>
<rect x="60" y="254" width="120" height="66" rx="8" {W}/>
<line x1="80" y1="270" x2="160" y2="270" {S}/><line x1="80" y1="290" x2="160" y2="290" {S}/>
{cab(430, 160, 140, 186)}
<path d="M470,160 V138 H520 V160" {B}/>
<path d="M455,120 l-14,-18 M495,108 v-22 M535,120 l14,-18" {S}/>
{wheel(110, 350)}{wheel(330, 350)}{wheel(490, 350)}
""")

ART["excavator"] = ("DIGGER!", f"""
{ground(396)}
<rect x="70" y="312" width="340" height="80" rx="40" {B}/>
<circle cx="112" cy="352" r="22" fill="#fff"/><circle cx="188" cy="352" r="16" fill="#fff"/>
<circle cx="264" cy="352" r="16" fill="#fff"/><circle cx="368" cy="352" r="22" fill="#fff"/>
<rect x="100" y="250" width="300" height="56" rx="10" {W}/>
<path d="M140,250 V140 Q140,120 160,120 H260 L300,170 V250 Z" {W}/>
<path d="M160,140 H250 L282,180 V230 H160 Z" {W}/>
<rect x="60" y="200" width="60" height="50" rx="8" {B}/>
<path d="M300,200 L420,70 L470,80 L350,230 Z" {W}/>
<path d="M420,70 L540,180" stroke="#000" stroke-width="36" stroke-linecap="round" fill="none"/>
<path d="M420,70 L540,180" stroke="#fff" stroke-width="16" stroke-linecap="round" fill="none"/>
<path d="M515,170 Q585,175 575,250 L560,262 L548,250 L536,262 L524,250 L512,262 Q490,215 515,170 Z" {W}/>
<circle cx="420" cy="74" r="10" {B}/>
""")

ART["tractor"] = ("TRACTOR!", f"""
{ground(398)}
<rect x="240" y="216" width="270" height="92" rx="14" {W}/>
<line x1="300" y1="230" x2="300" y2="296" {S}/><line x1="340" y1="230" x2="340" y2="296" {S}/>
<line x1="380" y1="230" x2="380" y2="296" {S}/>
<rect x="440" y="150" width="18" height="70" rx="6" {B}/>
<circle cx="470" cy="112" r="20" {N}/><circle cx="505" cy="86" r="14" {N}/>
<path d="M110,300 V100 H270 V300" {N}/>
<path d="M90,96 H290" stroke="#000" stroke-width="22" stroke-linecap="round"/>
<rect x="132" y="120" width="116" height="90" rx="10" {W}/>
<circle cx="170" cy="300" r="98" {B}/><circle cx="170" cy="300" r="50" fill="#fff"/>
<circle cx="170" cy="300" r="18" fill="#000"/>
<circle cx="470" cy="340" r="56" {B}/><circle cx="470" cy="340" r="26" fill="#fff"/>
<circle cx="470" cy="340" r="9" fill="#000"/>
""")

ART["school_bus"] = ("BUS!", f"""
{ground()}
<path d="M30,330 V140 Q30,110 60,110 H510 Q560,110 568,170 L575,330 Z" {W}/>
{window(60, 140, 72, 70)}{window(150, 140, 72, 70)}{window(240, 140, 72, 70)}{window(330, 140, 72, 70)}
<path d="M430,140 H500 Q540,140 548,200 V210 H430 Z" {W}/>
<rect x="420" y="232" width="56" height="98" rx="6" {W}/><line x1="448" y1="232" x2="448" y2="330" {S}/>
<line x1="30" y1="250" x2="420" y2="250" {S}/><line x1="476" y1="250" x2="572" y2="250" {S}/>
<rect x="548" y="268" width="28" height="20" rx="5" {B}/>
<rect x="20" y="318" width="565" height="24" rx="10" {B}/>
{wheel(130, 350)}{wheel(470, 350)}
""")

ART["cement_mixer"] = ("CEMENT MIXER!", f"""
{ground()}
<rect x="40" y="300" width="350" height="34" rx="10" {B}/>
<g transform="rotate(-14 210 210)">
<ellipse cx="210" cy="210" rx="170" ry="92" {W}/>
<path d="M110,135 Q160,210 110,285" {N}/><path d="M180,120 Q230,210 180,300" {N}/>
<path d="M250,120 Q300,210 250,300" {N}/><path d="M320,135 Q365,210 320,285" {N}/>
</g>
<line x1="110" y1="300" x2="130" y2="270" {S}/><line x1="320" y1="300" x2="300" y2="258" {S}/>
{cab(390)}
{wheel(120, 350)}{wheel(260, 350)}{wheel(470, 350)}
""")

ART["rocket"] = ("ROCKET!", f"""
<path d="M300,20 Q380,90 380,230 V330 H220 V230 Q220,90 300,20 Z" {W}/>
<path d="M300,20 Q340,55 358,100 H242 Q260,55 300,20 Z" {B}/>
<circle cx="300" cy="180" r="42" {W}/><circle cx="300" cy="180" r="22" {N}/>
<path d="M220,250 L150,340 V370 L220,330 Z" {B}/>
<path d="M380,250 L450,340 V370 L380,330 Z" {B}/>
<rect x="270" y="330" width="60" height="24" {B}/>
<path d="M260,358 Q270,410 300,460 Q330,410 340,358 Z" {W}/>
<path d="M282,360 Q290,395 300,420 Q310,395 318,360 Z" {B}/>
<path d="M120,90 l14,0 M127,83 l0,14 M480,170 l14,0 M487,163 l0,14 M100,260 l14,0 M107,253 l0,14 M500,60 l14,0 M507,53 l0,14" {S}/>
""")

ART["airplane"] = ("AIRPLANE!", f"""
<path d="M60,260 Q60,210 120,206 H470 Q560,210 570,250 Q560,292 470,296 H120 Q60,292 60,260 Z" {W}/>
<path d="M90,208 L60,110 H110 L170,208 Z" {W}/>
<path d="M250,280 L180,410 H240 L360,280 Z" {B}/>
<path d="M260,222 L210,140 H250 L330,222 Z" {W}/>
<path d="M500,226 Q545,232 556,250 H510 Z" {B}/>
<circle cx="200" cy="248" r="13" {B}/><circle cx="250" cy="248" r="13" {B}/>
<circle cx="300" cy="248" r="13" {B}/><circle cx="350" cy="248" r="13" {B}/>
<circle cx="400" cy="248" r="13" {B}/><circle cx="450" cy="248" r="13" {B}/>
<path d="M30,80 Q55,55 85,75 Q110,50 140,78 Q170,80 160,100 H35 Q15,95 30,80 Z" {N}/>
<path d="M440,70 Q460,50 485,66 Q505,46 530,68 Q555,70 548,88 H446 Q428,84 440,70 Z" {N}/>
""")

ART["train"] = ("CHOO CHOO!", f"""
<line x1="20" y1="396" x2="580" y2="396" {S}/>
<path d="M40,404 v-8 M100,404 v-8 M160,404 v-8 M220,404 v-8 M280,404 v-8 M340,404 v-8 M400,404 v-8 M460,404 v-8 M520,404 v-8" stroke="#000" stroke-width="10"/>
<rect x="60" y="150" width="170" height="190" rx="12" {W}/>
{window(85, 175, 120, 75)}
<rect x="44" y="130" width="202" height="28" rx="10" {B}/>
<rect x="230" y="210" width="270" height="130" rx="40" {W}/>
<rect x="290" y="130" width="50" height="80" {W}/><path d="M276,120 H354 L344,140 H286 Z" {B}/>
<circle cx="440" cy="210" r="22" {B}/>
<path d="M500,300 L560,346 H500 Z" {W}/>
<circle cx="300" cy="80" r="26" {N}/><circle cx="350" cy="48" r="20" {N}/><circle cx="398" cy="28" r="14" {N}/>
{wheel(130, 348, 44)}{wheel(290, 348, 44)}{wheel(420, 348, 44)}
<line x1="130" y1="348" x2="420" y2="348" stroke="#000" stroke-width="12" stroke-linecap="round"/>
""")

ART["helicopter"] = ("HELICOPTER!", f"""
<line x1="120" y1="80" x2="480" y2="80" stroke="#000" stroke-width="16" stroke-linecap="round"/>
<rect x="290" y="80" width="20" height="50" {B}/>
<path d="M200,250 Q200,130 320,130 Q440,130 450,250 Q440,320 330,320 H250 Q200,320 200,250 Z" {W}/>
<path d="M330,150 Q420,152 428,240 H330 Z" {W}/>
<path d="M200,230 H60 L40,180 H80 L95,210 H200" {W}/>
<circle cx="52" cy="190" r="26" {N}/>
<line x1="250" y1="320" x2="235" y2="370" {S}/><line x1="400" y1="320" x2="415" y2="370" {S}/>
<path d="M180,370 H470 Q490,370 500,356" {N}/>
""")

# ----------------------------------------------------------------- animals
ART["puppy"] = ("PUPPY!", f"""
<path d="M180,110 Q110,100 90,180 Q80,270 140,280 Q170,230 185,170 Z" {B}/>
<path d="M420,110 Q490,100 510,180 Q520,270 460,280 Q430,230 415,170 Z" {B}/>
<ellipse cx="300" cy="230" rx="140" ry="150" {W}/>
<path d="M330,130 Q380,120 390,170 Q370,200 340,190 Q320,160 330,130 Z" {B}/>
{eye(250, 210, 16)}{eye(355, 210, 16)}
<ellipse cx="300" cy="272" rx="32" ry="22" {B}/>
<path d="M300,294 V318 M300,318 Q270,345 245,320 M300,318 Q330,345 355,320" {N}/>
<path d="M285,334 Q300,385 318,334" {W}/>
""")

ART["kitty"] = ("KITTY!", f"""
<path d="M170,190 L160,60 L260,130 Z" {W}/><path d="M430,190 L440,60 L340,130 Z" {W}/>
<path d="M185,150 L182,100 L222,128 Z" {B}/><path d="M415,150 L418,100 L378,128 Z" {B}/>
<ellipse cx="300" cy="250" rx="160" ry="140" {W}/>
<ellipse cx="240" cy="230" rx="22" ry="30" {B}/><ellipse cx="360" cy="230" rx="22" ry="30" {B}/>
<circle cx="248" cy="218" r="8" fill="#fff"/><circle cx="368" cy="218" r="8" fill="#fff"/>
<path d="M285,285 H315 L300,302 Z" {B}/>
<path d="M300,302 Q280,330 260,315 M300,302 Q320,330 340,315" {N}/>
<path d="M230,290 L120,272 M230,305 L118,312 M370,290 L480,272 M370,305 L482,312" {S}/>
""")

ART["elephant"] = ("ELEPHANT!", f"""
{ground(410)}
<ellipse cx="270" cy="250" rx="190" ry="120" {W}/>
<rect x="110" y="300" width="60" height="105" rx="20" {W}/><rect x="200" y="310" width="60" height="95" rx="20" {W}/>
<rect x="310" y="310" width="60" height="95" rx="20" {W}/>
<path d="M90,230 Q50,240 60,290" {N}/>
<circle cx="430" cy="190" r="95" {W}/>
<path d="M500,230 Q560,270 540,350 Q535,385 505,380 Q520,330 470,280" {W}/>
<path d="M410,120 Q320,110 330,200 Q335,280 410,260 Q440,190 410,120 Z" {W}/>
{eye(462, 175, 13)}
<path d="M455,240 Q470,262 490,255" {N}/>
""")

ART["lion"] = ("LION!", f"""
<g>
""" + "".join(
    f'<circle cx="{300 + 175 * __import__("math").cos(a * 0.3927):.0f}" '
    f'cy="{240 + 165 * __import__("math").sin(a * 0.3927):.0f}" r="52" {B}/>'
    for a in range(16)) + f"""
</g>
<circle cx="300" cy="240" r="170" {B}/>
<circle cx="300" cy="240" r="130" {W}/>
<circle cx="200" cy="140" r="30" {W}/><circle cx="400" cy="140" r="30" {W}/>
{eye(250, 215, 15)}{eye(350, 215, 15)}
<path d="M275,262 H325 L300,290 Z" {B}/>
<path d="M300,290 V305 Q275,335 250,310 M300,305 Q325,335 350,310" {N}/>
<circle cx="245" cy="285" r="5" fill="#000"/><circle cx="230" cy="300" r="5" fill="#000"/>
<circle cx="355" cy="285" r="5" fill="#000"/><circle cx="370" cy="300" r="5" fill="#000"/>
""")

ART["fish"] = ("FISHY!", f"""
<path d="M100,240 L20,160 L40,240 L20,320 Z" {W}/>
<path d="M100,240 Q200,90 380,110 Q540,140 560,240 Q540,340 380,370 Q200,390 100,240 Z" {W}/>
<path d="M260,120 Q300,40 380,80 L360,112" {W}/>
<path d="M260,360 Q300,420 360,400 L350,368" {W}/>
<path d="M420,130 Q380,240 420,350" {N}/>
{eye(470, 210, 20)}
<path d="M520,270 Q540,285 556,275" {N}/>
<path d="M200,200 q20,-20 40,0 M200,260 q20,-20 40,0 M300,230 q20,-20 40,0 M300,290 q20,-20 40,0 M300,170 q20,-20 40,0" {N}/>
<circle cx="540" cy="110" r="16" {N}/><circle cx="570" cy="60" r="11" {N}/><circle cx="545" cy="25" r="7" {N}/>
""")

ART["owl"] = ("OWL!", f"""
<path d="M160,100 L180,40 L230,90 M440,100 L420,40 L370,90" {W}/>
<path d="M300,60 Q470,60 470,260 Q470,430 300,430 Q130,430 130,260 Q130,60 300,60 Z" {W}/>
<circle cx="230" cy="190" r="66" {W}/><circle cx="370" cy="190" r="66" {W}/>
<circle cx="230" cy="190" r="34" fill="#000"/><circle cx="370" cy="190" r="34" fill="#000"/>
<circle cx="242" cy="178" r="11" fill="#fff"/><circle cx="382" cy="178" r="11" fill="#fff"/>
<path d="M280,250 L320,250 L300,295 Z" {B}/>
<path d="M130,260 Q100,330 170,380 Q180,320 140,300" {B}/>
<path d="M470,260 Q500,330 430,380 Q420,320 460,300" {B}/>
<path d="M240,320 q20,15 40,0 M320,320 q20,15 40,0 M280,355 q20,15 40,0" {N}/>
<path d="M250,430 v24 M270,430 v24 M330,430 v24 M350,430 v24" {S}/>
""")

ART["duck"] = ("DUCKY!", f"""
<path d="M20,380 Q60,360 100,380 T180,380 T260,380 T340,380 T420,380 T500,380 T580,380" {N}/>
<path d="M90,280 Q80,380 260,385 Q420,390 450,300 Q470,240 400,240 H230 Q170,230 140,250 Q110,220 90,280 Z" {W}/>
<path d="M230,280 Q300,250 370,290 Q300,340 230,280 Z" {W}/>
<circle cx="400" cy="170" r="88" {W}/>
<path d="M475,170 Q560,160 570,190 Q560,220 470,210 Z" {B}/>
{eye(420, 145, 15)}
""")

ART["turtle"] = ("TURTLE!", f"""
{ground(400)}
<rect x="105" y="300" width="64" height="96" rx="26" {W}/><rect x="370" y="300" width="64" height="96" rx="26" {W}/>
<path d="M85,320 L40,345 L95,345" {W}/>
<path d="M430,300 Q450,250 500,240" stroke="#000" stroke-width="70" stroke-linecap="round" fill="none"/>
<path d="M430,300 Q450,250 500,240" stroke="#fff" stroke-width="50" stroke-linecap="round" fill="none"/>
<circle cx="500" cy="290" r="60" {W}/>
{eye(515, 275, 13)}
<path d="M505,315 Q525,330 545,315" {N}/>
<path d="M80,330 Q80,150 270,150 Q460,150 460,330 Z" {W}/>
<path d="M60,330 H480" stroke="#000" stroke-width="24" stroke-linecap="round"/>
<path d="M230,200 L310,200 L340,250 L310,300 L230,300 L200,250 Z" {B}/>
<path d="M200,250 H110 M340,250 H435 M230,200 L190,165 M310,200 L350,165 M230,300 L210,330 M310,300 L330,330" {S}/>
""")

ART["dino"] = ("DINO!", f"""
{ground(410)}
<path d="M120,300 Q60,300 20,250 Q100,280 140,260" {W}/>
<ellipse cx="250" cy="290" rx="150" ry="90" {W}/>
<path d="M330,230 Q380,180 380,90 Q380,40 430,40 Q490,40 490,80 Q490,110 440,115 Q420,190 390,270" {W}/>
{eye(445, 72, 11)}
<path d="M455,96 Q470,102 482,94" {N}/>
<rect x="150" y="340" width="56" height="66" rx="18" {W}/><rect x="290" y="340" width="56" height="66" rx="18" {W}/>
<circle cx="200" cy="260" r="20" {B}/><circle cx="270" cy="240" r="15" {B}/><circle cx="300" cy="300" r="18" {B}/>
<circle cx="220" cy="320" r="12" {B}/><circle cx="160" cy="300" r="11" {B}/>
""")

ART["penguin"] = ("PENGUIN!", f"""
{ground(430)}
<path d="M300,40 Q440,40 450,220 Q460,400 300,410 Q140,400 150,220 Q160,40 300,40 Z" {B}/>
<path d="M300,120 Q400,120 400,260 Q400,390 300,392 Q200,390 200,260 Q200,120 300,120 Z" fill="#fff" stroke="#fff" stroke-width="4"/>
<circle cx="258" cy="150" r="30" fill="#fff"/><circle cx="342" cy="150" r="30" fill="#fff"/>
{eye(262, 154, 14)}{eye(338, 154, 14)}
<path d="M275,185 H325 L300,215 Z" {W}/>
<path d="M150,200 Q90,280 130,330 Q150,260 170,230" {B}/>
<path d="M450,200 Q510,280 470,330 Q450,260 430,230" {B}/>
<path d="M230,405 Q210,430 250,430 H280 Q270,410 260,405 Z M370,405 Q390,430 350,430 H320 Q330,410 340,405 Z" {W}/>
""")

ART["bunny"] = ("BUNNY!", f"""
<path d="M230,200 Q170,10 220,10 Q270,10 270,190" {W}/><path d="M370,200 Q430,10 380,10 Q330,10 330,190" {W}/>
<path d="M232,170 Q205,60 222,46 Q245,60 250,170" {B}/><path d="M368,170 Q395,60 378,46 Q355,60 350,170" {B}/>
<ellipse cx="300" cy="300" rx="150" ry="135" {W}/>
{eye(245, 280, 16)}{eye(355, 280, 16)}
<path d="M285,320 H315 L300,336 Z" {B}/>
<path d="M300,336 Q285,360 265,348 M300,336 Q315,360 335,348" {N}/>
<rect x="286" y="350" width="28" height="26" rx="4" {W}/><line x1="300" y1="350" x2="300" y2="376" {S}/>
<path d="M240,330 L150,318 M240,345 L152,356 M360,330 L450,318 M360,345 L448,356" {S}/>
""")
