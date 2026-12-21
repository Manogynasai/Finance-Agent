# avatars.py
# Simple cartoon profile pictures, drawn as SVG (no image files needed).

GIRL = """<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'>
<circle cx='50' cy='50' r='50' fill='#ffd6e7'/>
<path d='M18 62 Q14 22 50 18 Q86 22 82 62 L82 88 L68 88 L66 50 L34 50 L32 88 L18 88 Z' fill='#5b3a8c'/>
<ellipse cx='50' cy='54' rx='22' ry='24' fill='#ffe3cf'/>
<path d='M28 48 Q34 26 50 28 Q66 26 72 48 Q60 36 50 40 Q40 34 28 48 Z' fill='#5b3a8c'/>
<ellipse cx='41' cy='56' rx='5' ry='7' fill='#2b1d3a'/><ellipse cx='59' cy='56' rx='5' ry='7' fill='#2b1d3a'/>
<circle cx='43' cy='53' r='2' fill='#fff'/><circle cx='61' cy='53' r='2' fill='#fff'/>
<ellipse cx='35' cy='65' rx='4' ry='2.5' fill='#ff9db8'/><ellipse cx='65' cy='65' rx='4' ry='2.5' fill='#ff9db8'/>
<path d='M45 68 Q50 72 55 68' stroke='#c0506e' stroke-width='2' fill='none' stroke-linecap='round'/>
<circle cx='70' cy='30' r='5' fill='#ff6fa0'/>
</svg>"""

BOY = """<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'>
<circle cx='50' cy='50' r='50' fill='#cfe8ff'/>
<path d='M24 96 Q50 76 76 96 Z' fill='#2f6fb0'/>
<ellipse cx='50' cy='54' rx='22' ry='24' fill='#ffe3cf'/>
<path d='M26 50 L30 26 L38 34 L44 20 L52 32 L60 20 L64 34 L72 26 L74 50 Q66 38 50 40 Q34 38 26 50 Z' fill='#2b2b3a'/>
<ellipse cx='41' cy='56' rx='4.5' ry='6' fill='#1d2533'/><ellipse cx='59' cy='56' rx='4.5' ry='6' fill='#1d2533'/>
<circle cx='42.5' cy='53.5' r='1.8' fill='#fff'/><circle cx='60.5' cy='53.5' r='1.8' fill='#fff'/>
<path d='M44 68 Q50 73 56 68' stroke='#a0523d' stroke-width='2' fill='none' stroke-linecap='round'/>
</svg>"""

DEFAULT = """<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'>
<circle cx='50' cy='50' r='50' fill='#e3e6ea'/>
<circle cx='50' cy='40' r='17' fill='#9aa3ad'/>
<path d='M20 88 Q50 56 80 88 Z' fill='#9aa3ad'/>
</svg>"""

ROBOT = """<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'>
<line x1='35' y1='22' x2='30' y2='8' stroke='#555' stroke-width='3'/><circle cx='30' cy='8' r='5' fill='#ff6f59'/>
<line x1='65' y1='22' x2='70' y2='8' stroke='#555' stroke-width='3'/><circle cx='70' cy='8' r='5' fill='#ff6f59'/>
<rect x='15' y='22' width='70' height='60' rx='16' fill='#4c8bf5'/>
<rect x='25' y='34' width='50' height='30' rx='10' fill='#eaf2ff'/>
<circle cx='40' cy='49' r='5' fill='#1d2533'/><circle cx='60' cy='49' r='5' fill='#1d2533'/>
<path d='M42 72 Q50 77 58 72' stroke='#eaf2ff' stroke-width='3' fill='none' stroke-linecap='round'/>
</svg>"""


def for_gender(gender):
    return {"Female": GIRL, "Male": BOY}.get(gender, DEFAULT)
