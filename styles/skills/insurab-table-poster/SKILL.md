---
name: "insurab-table-poster"
description: "Make Rashid's Insurab blue-frame table poster (logos, red tag line, big title, 5-7 row table, deadline row) plus caption from an insurab.com article link."
---

# Insurab table poster

Rashid's white-background Instagram post with a framed table (WHO Internship, King Abdulaziz University, Elements of AI). He sends an insurab.com article link, and optionally the organisation logo. Output: one 1080x1350 JPG + caption. Never publish or schedule without his approval.

## Steps
1. Fetch the insurab.com article, then the official page. Report one line: `Status: Open / Closing soon / Closed`. If Closed, do not build; offer the next edition. Only use facts confirmed on the official page; never invent deadlines, funding or eligibility. Never call it fully funded or a scholarship unless it is.
2. Logos: the Insurab logo comes from the site media library: https://insurab.com/wp-content/uploads/2026/12/insurab-logo-square-800.png , crop (145,138,656,662), top right, about 150 px, rounded corners. Never use the old "Fully Funded Opportunities" badge. Organisation logo: use the file he sends. If it is low-resolution, tell him, and either put it in a white rounded card or ask for a bigger file. Never invent an organisation logo. If you redraw a simple wordmark to keep it sharp, say so plainly.
3. Colour: theme to the organisation (blue is the default, like WHO/UN; green for Saudi; etc.). Never purple or pastel. Keep the Insurab logo as it is.
4. Build with the script below (Pillow, Poppins). Rows: 5 to 7. Last row is always Deadline with a peach background (use "No deadline, open all year" or "Rolling" when true). Row text must be short and never wrap.
5. Look at the image before sending: no overlaps, nothing cut off, footer inside the frame, logos sharp. Send with SendUserFile, then the caption.

## Layout (1080x1350, copy these proportions)
- Frame: 10 px border at inset 40, background (243,245,251).
- Top row, centre y 210: left tag (white 70 px icon tile + two lines, Poppins Bold 27, e.g. "Free Online / Course", "Intern in / Geneva", "Study in / Saudi Arabia"); centre organisation logo (card 294x214 at x 393-687, y 102-316); right Insurab logo.
- Red tag line (176,24,32), Poppins Bold 32, y 358, e.g. "Free Certificate • Online" or "UN Agency Internship • Switzerland".
- Title: Poppins Bold 66, theme colour, two lines centred (y 430 and 497).
- Table x 100-980, y 562, row height 78 for 7 rows (use about 94 for 6 rows and 112 for 5 rows so the table still ends near y 1108). Label column 252 wide, light theme tint, bold 28 in the theme colour. Value column white, Poppins Medium 28, dark (26,26,46). Rounded 22, border 4 in theme colour. Deadline row: label (253,224,196) with brown (138,59,15) text, value (254,243,232) with bold text.
- Footer: "APPLY NOW & <ACTION>!" Poppins Bold 36 in theme colour at y 1198 (e.g. GET CERTIFIED, STUDY IN SAUDI ARABIA). Then "https://insurab.com" Poppins Bold 48, (60,30,30), y 1252. Never print official application links on the image.
- Plain and simple beats "professional" decoration. No extra effects.

## Script template
```python
from PIL import Image, ImageDraw, ImageFont
W,H=1080,1350
F='/usr/share/fonts/truetype/google-fonts/Poppins-%s.ttf'   # Bold, Medium
f=lambda w,s: ImageFont.truetype(F%w,s)
TH=(36,64,154); LAB=(229,237,251); RED=(176,24,32); DARK=(26,26,46); BG=(243,245,251)  # change TH/LAB per organisation
TAG=("Free Online","Course"); REDLINE="Free Certificate • Online"
TITLE=("Elements of AI","Free Course 2026"); FOOT="APPLY NOW & GET CERTIFIED!"
ROWS=[("Organization","..."),("Level","..."),("Mode","..."),("Open To","..."),("Funding","..."),("Certificate","..."),("Deadline","...")]
ORG_LOGO='org_logo.png'   # file he sent, or None
im=Image.new('RGB',(W,H),BG); d=ImageDraw.Draw(im)
d.rectangle((40,40,W-40,H-40),outline=TH,width=10)
c=lambda t,font,y,fill: d.text((W/2,y),t,font=font,fill=fill,anchor='mm')
cy=210
d.rounded_rectangle((92,cy-35,162,cy+35),14,fill='white')
# draw a small icon in the tile (e.g. grad cap, flag) here
d.text((178,cy-17),TAG[0],font=f('Bold',27),fill=TH,anchor='lm'); d.text((178,cy+15),TAG[1],font=f('Bold',27),fill=TH,anchor='lm')
bx0,by0,bx1,by1=393,102,687,316
d.rounded_rectangle((bx0,by0,bx1,by1),34,fill='white',outline=(200,212,238),width=3)
if ORG_LOGO:
    lg=Image.open(ORG_LOGO).convert('RGBA'); s=min(250/lg.width,170/lg.height); lg=lg.resize((int(lg.width*s),int(lg.height*s)),Image.LANCZOS)
    im.paste(lg,((bx0+bx1)//2-lg.width//2,(by0+by1)//2-lg.height//2),lg)
s=Image.open('insurab-logo-square-800.png').convert('RGB').crop((145,138,656,662)); s=s.resize((150,int(s.height*150/s.width)),Image.LANCZOS)
m=Image.new('L',s.size,0); ImageDraw.Draw(m).rounded_rectangle((0,0,s.width-1,s.height-1),30,fill=255); im.paste(s,(842,cy-s.height//2),m)
c(REDLINE,f('Bold',32),358,RED); c(TITLE[0],f('Bold',66),430,TH); c(TITLE[1],f('Bold',66),497,TH)
n=len(ROWS); x0,x1,y0=100,980,562; rh=546//n; lw=252
tl=Image.new('RGB',(W,H),'white'); td=ImageDraw.Draw(tl)
for i,(k,v) in enumerate(ROWS):
    y=y0+i*rh; last=i==n-1
    td.rectangle((x0,y,x0+lw,y+rh),fill=(253,224,196) if last else LAB)
    if last: td.rectangle((x0+lw,y,x1,y+rh),fill=(254,243,232))
    if i: td.line((x0,y,x1,y),fill=(209,220,240),width=2)
    td.text((x0+26,y+rh/2),k,font=f('Bold',28),fill=(138,59,15) if last else TH,anchor='lm')
    td.text((x0+lw+26,y+rh/2),v,font=f('Bold' if last else 'Medium',28),fill=DARK,anchor='lm')
mk=Image.new('L',(W,H),0); ImageDraw.Draw(mk).rounded_rectangle((x0,y0,x1,y0+rh*n),22,fill=255)
im.paste(tl,(0,0),mk); d=ImageDraw.Draw(im)
d.rounded_rectangle((x0,y0,x1,y0+rh*n),22,outline=TH,width=4)
c(FOOT,f('Bold',36),1198+(0 if n==7 else 0),TH); c('https://insurab.com',f('Bold',48),1252,(60,30,30))
im.save('post.jpg',quality=95)
```

## Caption (always give it, in a code block, VERY short)
Goal: people must go to insurab.com for the details. The caption is a teaser only. Never list benefits, eligibility, funding or requirements in it; the poster and the article already have them.
- Line 1: flag emoji + programme name and year (add the deadline only if it creates urgency).
- Line 2: ONE short sentence on what it is (organisation + opportunity). No lists, no detail lines, no extra emojis.
- CTA exactly: `🔗 Details & Application: Link in Story & Bio or visit:` then the exact insurab.com article URL.
- Then `Comment [KEYWORD] to get the link` (a keyword specific to the post, e.g. AI, QATAR).
- One short line: `Insurab is not affiliated with [org]. Details are subject to official terms.`
- 5 lowercase hashtags.
- Total about 6 short lines. Do not add a Credit line.

## Rules
- Very simple English, few words per row. His audience is 30,000+ followers: it must look clean and professional, with no blur, no wrapping and no clutter.
- He picks the opportunity; do not choose it for him. Do not publish, schedule or post anywhere until he says so.