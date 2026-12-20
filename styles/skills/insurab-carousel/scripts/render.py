#!/usr/bin/env python3
"""Insurab carousel renderer. Usage: python3 render.py content.json outdir
Fixed brand template: do NOT change CSS, fonts, colours or layout."""
import base64, json, sys, os
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
icon=base64.b64encode(open(os.path.join(HERE,'..','assets','icon.png'),'rb').read()).decode()
import colorsys, io
from PIL import Image
ORIG=dict(navy='#0a2a5e',blue='#0d5bb5',logo='#0d4a9e',hl='#b9d8f8',bg='#f5f9ff',grid='#dfe9f7',t2='#dcebff',sub='#1d3f73',mid='#33507d',dash='#b7c6dc')
def _hex(h,s_,l):
    r,g,b=colorsys.hls_to_rgb(h,l,s_); return '#%02x%02x%02x'%(round(r*255),round(g*255),round(b*255))
def make_theme(accent):
    r,g,b=[int(accent[i:i+2],16)/255 for i in (1,3,5)]
    h,l,sat=colorsys.rgb_to_hls(r,g,b)
    sat=max(sat,.45)
    return dict(navy=_hex(h,min(sat,.8),.20),blue=accent.lower(),logo=_hex(h,min(sat,.85),max(l-.08,.25)),
      hl=_hex(h,min(sat,.8),.86),bg=_hex(h,1,.975),grid=_hex(h,.55,.925),t2=_hex(h,.9,.93),
      sub=_hex(h,.5,.28),mid=_hex(h,.4,.38),dash=_hex(h,.3,.78)), h
def recolor_icon(raw,hue):
    im=Image.open(io.BytesIO(raw)).convert('RGBA'); px=im.load()
    for y in range(im.height):
        for x in range(im.width):
            r,g,b,a=px[x,y]
            hh,ss,vv=colorsys.rgb_to_hsv(r/255,g/255,b/255)
            if ss>.15:
                r2,g2,b2=colorsys.hsv_to_rgb(hue,ss,vv); px[x,y]=(round(r2*255),round(g2*255),round(b2*255),a)
    out=io.BytesIO(); im.save(out,'PNG'); return base64.b64encode(out.getvalue()).decode()
CSS = """
*{margin:0;box-sizing:border-box}
body{width:1080px;height:1350px;position:relative;overflow:hidden;font-family:'Inter',sans-serif;color:#0a2a5e;
background-color:#f5f9ff;
background-image:linear-gradient(#dfe9f7 1px,transparent 1px),linear-gradient(90deg,#dfe9f7 1px,transparent 1px);background-size:60px 60px}
.mono{font-family:'DejaVu Sans Mono',monospace;letter-spacing:3px;text-transform:uppercase;font-weight:700}
.top{position:absolute;top:80px;left:90px;right:90px;display:flex;justify-content:space-between;align-items:center}
.logo{display:flex;align-items:center;gap:18px;font-weight:800;font-size:44px;letter-spacing:-1px;color:#0d4a9e}
.logo img{width:78px;height:78px;object-fit:contain}
.pgpill{border:3px solid #0a2a5e;border-radius:50px;padding:12px 30px;font-size:24px}
.main{position:absolute;top:240px;left:90px;right:90px;bottom:200px;display:flex;flex-direction:column;justify-content:center}
.pill{display:inline-block;align-self:flex-start;background:#0a2a5e;color:#fff;border-radius:50px;padding:18px 34px;font-size:26px;margin-bottom:44px}
h1{font-weight:800;font-size:112px;line-height:1.0;letter-spacing:-5px}
h2{font-weight:800;font-size:92px;line-height:1.02;letter-spacing:-4px;margin-bottom:46px}
.hl{background:#b9d8f8;padding:0 16px;display:inline-block;margin:6px 0}
.blue{color:#0d5bb5}
.sub{font-size:44px;font-weight:500;line-height:1.35;margin-top:40px;color:#1d3f73}
.row{display:flex;align-items:center;gap:34px;padding:34px 0;border-bottom:3px dashed #b7c6dc}
.row:first-of-type{border-top:4px solid #0a2a5e}
.num{font-weight:800;font-size:96px;letter-spacing:-5px;color:#0d5bb5;min-width:150px;line-height:1}
.rt{flex:1}.rt b{display:block;font-size:46px;font-weight:800;letter-spacing:-1.5px;line-height:1.1}
.rt span{display:block;margin-top:10px;font-size:25px;color:#33507d}
.tag{border-radius:50px;padding:16px 28px;font-size:23px;white-space:nowrap}
.t1{background:#0d5bb5;color:#fff}.t2{background:#dcebff;color:#0d5bb5;border:3px solid #0d5bb5}.t3{background:#fff;border:3px solid #0a2a5e;color:#0a2a5e}.t4{background:#0a2a5e;color:#fff}
.stat{display:flex;align-items:center;gap:26px;margin-top:50px}
.statbox{background:#0d5bb5;color:#fff;border-radius:22px;padding:18px 34px;font-weight:800;font-size:70px;letter-spacing:-2px;border:3px solid #0a2a5e}
.foot{position:absolute;left:90px;right:90px;bottom:70px;border-top:4px solid #0a2a5e;padding-top:30px;display:flex;justify-content:space-between;font-size:27px}
"""
CAP='<svg width="{s}" height="{s}" viewBox="0 0 100 100"><polygon points="50,18 96,38 50,58 4,38" fill="#0d5bb5"/><path d="M24 50 v22 c0 8 52 8 52 0 v-22 l-26 12z" fill="#0a2a5e"/><line x1="90" y1="42" x2="90" y2="72" stroke="#0d5bb5" stroke-width="4"/><circle cx="90" cy="76" r="5" fill="#ffd21f"/></svg>'
def qatar_flag(w=132):
    z=[]
    for i in range(9,0,-1):
        z.append((36,66*i/9)); z.append((58,66*(i-0.5)/9))
    z.append((36,0))
    zig=" ".join(f"{x:.1f},{y:.1f}" for x,y in [(36,0),(132,0),(132,66),(36,66)]+z)
    return f'<svg width="{w}" height="{w/2}" viewBox="0 0 132 66" style="border:3px solid #0a2a5e;border-radius:6px;background:#fff"><polygon points="{zig}" fill="#8a1538"/></svg>'
def tag(t): return f'<div class="tag mono {t[0]}">{t[1]}</div>' if t else ''
def row(r): return f'<div class="row"><div class="num">{r["n"]}</div><div class="rt"><b>{r["b"]}</b><span class="mono" style="letter-spacing:2px;font-weight:600">{r.get("s","")}</span></div>{tag(r.get("tag"))}</div>'
def heading(s):
    a=s.get("accent_style","hl")
    tail=(" "+s["tail"]) if s.get("tail") else ""
    return f'<h2>{s["plain"]} <span class="{a}">{s["accent"]}</span>{tail}</h2>'
def build(s,i):
    t=s["type"]
    if t=="hook":
        fl=qatar_flag() if s.get("flag")=="qatar" else (s.get("flag_html") or "")
        return ('<div style="position:absolute;right:0;top:-110px;opacity:.9">'+CAP.format(s=170)+'</div>'
          f'<div style="display:flex;align-items:center;gap:24px;margin-bottom:44px">{fl}<div class="pill mono" style="margin:0">{s["pill"]}</div></div>'
          f'<h1>{s["line1"]}<br><span class="hl">{s["line2"]}</span></h1>'
          f'<div class="stat"><div class="statbox">{s["date"]}</div><div class="mono" style="font-size:30px;line-height:1.5">{s.get("date_label","Apply by")}</div></div>'
          f'<div class="sub">{s["sub"]}<br><b>{s.get("sub_cta","Read why &rarr;")}</b></div>')
    if t=="rows":
        pill=f'<div class="pill mono">{s["pill"]}</div>' if s.get("pill") else ''
        return pill+heading(s)+"".join(row(r) for r in s["rows"])
    if t=="dates":  # rows + save line
        fl=qatar_flag(110) if s.get("flag")=="qatar" else (s.get("flag_html") or "")
        return heading(s)+"".join(row(r) for r in s["rows"])+f'<div style="display:flex;align-items:center;gap:26px;margin-top:40px">{fl}{CAP.format(s=80)}<div class="mono" style="font-size:26px">Save this post</div></div>'
    if t=="cta":
        return ('<div style="text-align:center"><div class="mono" style="font-size:28px;margin-bottom:30px;color:#33507d">Want the link?</div><h1 style="font-size:130px;letter-spacing:-6px">Comment</h1>'
          f'<div class="hl" style="margin:14px 0;padding:10px 30px;"><h1 class="blue" style="font-size:{min(190,int(950/max(len(s.get("keyword","LINK")),1)))}px;letter-spacing:-8px">&ldquo;{s.get("keyword","LINK")}&rdquo;</h1></div>'
          f'<div style="margin:60px 20px 0;border:4px solid #0a2a5e;border-radius:80px;background:#fff;box-shadow:10px 10px 0 #0a2a5e;display:flex;align-items:center;justify-content:space-between;padding:22px 26px"><div style="display:flex;align-items:center;gap:26px"><img src="data:image/png;base64,{icon}" style="width:84px;height:84px;object-fit:contain"><span style="font-weight:800;font-size:60px;letter-spacing:-2px">{s.get("keyword","LINK")}<span style="border-left:6px solid #0a2a5e;margin-left:6px"></span></span></div><div style="width:84px;height:84px;border-radius:50%;background:#0d5bb5;color:#fff;font-size:54px;font-weight:800;display:flex;align-items:center;justify-content:center">&uarr;</div></div>'
          '<div class="mono" style="font-size:27px;margin-top:50px;line-height:1.7">I&rsquo;ll DM you<br>the link</div></div>')
    raise SystemExit("unknown slide type "+t)
data=json.load(open(sys.argv[1])); out=sys.argv[2]; os.makedirs(out,exist_ok=True)
THEME=None
if data.get("theme"):
    THEME,_h=make_theme(data["theme"])
    icon=recolor_icon(open(os.path.join(HERE,'..','assets','icon.png'),'rb').read(),_h)
def themed(html):
    if not THEME: return html
    for k,v in ORIG.items(): html=html.replace(v,THEME[k])
    return html
slides=data["slides"]; n=len(slides); name=data.get("name","Opportunity")
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1080,"height":1350})
    for i,s in enumerate(slides,1):
        ft="SAVE &middot; SHARE &middot; FOLLOW" if s["type"]=="cta" else "SWIPE &rarr;"
        html=f'<style>{CSS}</style><body><div class="top"><div class="logo"><img src="data:image/png;base64,{icon}">INSURAB</div><div class="pgpill mono">{i:02d} / {n:02d}</div></div><div class="main">{build(s,i)}</div><div class="foot mono"><span>insurab.com</span><span>{ft}</span></div></body>'
        pg.set_content(themed(html)); pg.wait_for_timeout(300)
        pg.screenshot(path=os.path.join(out,f"{name}-{i}.png"))
    b.close()
print("ok",n)
