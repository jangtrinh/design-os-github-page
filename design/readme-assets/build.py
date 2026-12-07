"""Re-render DESIGN:OS README cover, flow and social cards in Be Vietnam Pro.

Maker-box tool only. Not run by CI. Needs numpy, Pillow, Google Chrome,
and the mark WebP from the hub-mark asset set at
/workspace/design/hub-mark-2026-11-16/assets/logos.

Usage: python3 build.py spec/<repo>.json <outdir>
"""
import subprocess, pathlib, json, sys, shutil
import numpy as np
from PIL import Image
G = pathlib.Path(__file__).parent / 'work'
LOGOS = pathlib.Path('/workspace/design/hub-mark-2026-11-16/assets/logos')
T = {
 # Dark cards use raised zinc #18181b (not surface) so they separate from the
 # #09090b canvas, plus a #27272a hairline. Dim text on the raised card stays above 4.5:1.
 'dark':  dict(bg='#09090b', fg='#fafafa', mut='#a1a1aa', dim='#8a8a93', card='#18181b', line='#27272a', soc='#e4e4e7'),
 'light': dict(bg='#f4f4f5', fg='#09090b', mut='#3f3f46', dim='#52525b', card='#e4e4e7', line='#d4d4d8', soc='#27272a'),
}
BASE = """<!doctype html><meta charset=utf-8><style>
*{box-sizing:border-box;margin:0;padding:0}
html,body{background:transparent}
body{width:%(w)dpx;height:%(h)dpx;overflow:hidden;position:relative;font-family:'Be Vietnam Pro',sans-serif;color:%(fg)s;-webkit-font-smoothing:antialiased}
.h{font-weight:800;letter-spacing:-0.04em;line-height:1.04}
.eb{font-size:20px;letter-spacing:.02em;color:%(mut)s;font-weight:400}
.eb b{font-weight:600;color:%(fg)s}
.nw{white-space:nowrap}
</style><div style="position:absolute;inset:0;background:%(bg)s;border-radius:%(rad)dpx"></div>"""

def eb(brand, rest):
    return f"<b>{brand}</b>" + (f" &middot; {rest}" if rest else "")

def cover(R, t, w=1600, h=720, social=False):
    c = T[t]; s = BASE % dict(w=w, h=h, rad=0 if social else 20, **c)
    # Cover: 80 px on every edge. Social: 64 px (5% of 1280) on every edge.
    pad = 64 if social else 80
    sub_col = c['soc'] if social else c['mut']
    sub_size = 24
    s += f"""<div style="position:absolute;inset:0;padding:{pad}px">
<div class=eb>{eb(*R['cover_eb'])}</div>
<div class=h style="font-size:{62 if social else 72}px;margin-top:{24 if social else 30}px">{R['headline']}</div>
<div style="font-size:{sub_size}px;line-height:1.5;color:{sub_col};margin-top:{26 if social else 28}px;max-width:{640 if social else 740}px">{R['sub']}</div>
<div style="position:absolute;left:{pad}px;bottom:{pad}px;font-size:20px;font-weight:600;color:{c['fg']}">FREE</div>"""
    if social:
        box = f"position:absolute;right:{pad}px;top:{pad}px;bottom:{pad}px;width:280px;display:flex;flex-direction:column;align-items:center;justify-content:center"
    else:
        # 400x520 card, 80 px from the right, 100 px from top and bottom (720-520-80-80=40 extra, split).
        box = f"position:absolute;right:{pad}px;top:100px;width:400px;height:520px;background:{c['card']};border:1px solid {c['line']};border-radius:24px;display:flex;flex-direction:column;align-items:center;justify-content:center"
    s += f'<div style="{box}">'
    if R.get('mark'):
        ms = 210 if social else 256
        s += f'<img src="{R["mark"]}" style="width:{ms}px;height:{ms}px">'
        s += f'<div class=h style="font-size:{30 if social else 28}px;margin-top:{36 if social else 30}px;letter-spacing:-0.02em">DESIGN:OS</div>'
    else:
        s += f'<div class=h style="font-size:30px;letter-spacing:-0.03em">{R["card_title"]}</div>'
    s += f'<div style="font-size:20px;color:{c["fg"] if social else c["dim"]};margin-top:{14 if social else 10}px">{R["card_sub"]}</div></div></div>'
    return s

def arrow(col):
    return f'<div style="width:56px;flex:0 0 56px;display:flex;justify-content:center"><svg width="28" height="24" viewBox="0 0 24 20" fill="none" stroke="{col}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M2 10h19M13 3l8 7-8 7"/></svg></div>'

def flow(R, t, w=1600, h=1000):
    c = T[t]; s = BASE % dict(w=w, h=h, rad=20, **c)
    s += f"""<div style="position:absolute;inset:0;padding:80px;display:flex;flex-direction:column">
<div class=eb>{eb(*R['flow_eb'])}</div>
<div class=h style="font-size:58px;margin-top:20px">{R['flow_title']}</div>
<div style="display:flex;align-items:stretch;margin-top:44px;flex:1">"""
    for i, (e, title, items, foot) in enumerate(R['cards']):
        if i:
            s += arrow(R.get('accent', '#fca849'))
        s += f"""<div style="flex:1;background:{c['card']};border:1px solid {c['line']};border-radius:20px;padding:40px 36px 36px;display:flex;flex-direction:column">
<div style="font-size:20px;letter-spacing:.09em;color:{c['mut']}">{e}</div>
<div class=h style="font-size:36px;margin-top:16px;letter-spacing:-0.035em">{title}</div>"""
        for j, (k, v) in enumerate(items):
            s += f'<div style="margin-top:{40 if j == 0 else 36}px"><div style="font-size:22px;font-weight:600;color:{c["fg"]}">{k}</div><div style="font-size:20px;line-height:1.5;color:{c["mut"]};margin-top:8px">{v}</div></div>'
        s += f'<div style="margin-top:auto;padding-top:20px;border-top:1px solid {c["line"]};font-size:20px;line-height:1.45;color:{c["mut"]}">{foot}</div></div>'
    s += "</div></div>"
    return s

def save_indexed(im, out):
    a = np.array(im); alpha = a[..., 3]; opaque = alpha == 255
    q = Image.fromarray(a[..., :3].copy()).quantize(246, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    if opaque.all():
        q.save(out, optimize=True); return
    idx = np.array(q).astype(np.uint8); pal = q.getpalette()[:246*3]
    pal += [0, 0, 0] * (246 - len(pal)//3)
    bgc = tuple(int(v) for v in np.median(a[opaque][:, :3][:2000], axis=0))
    trns = [255]*246; levels = [0, 32, 64, 96, 128, 160, 192, 224]
    for lv in levels:
        pal += list(bgc); trns.append(lv)
    for k, lv in enumerate(levels):
        lo = lv - 16 if k else 0; hi = lv + 16 if k < len(levels)-1 else 255
        idx[(~opaque) & (alpha >= max(lo, 0)) & (alpha < hi)] = 246 + k
    pal += [0, 0, 0] * (256 - len(pal)//3)
    o = Image.fromarray(idx, 'P'); o.putpalette(pal)
    o.save(out, optimize=True, transparency=bytes(trns))

def render(name, html, w, h, out):
    G.mkdir(exist_ok=True)
    p = G / f'{name}.html'; p.write_text(html)
    raw = G / f'{name}.raw.png'
    if raw.exists(): raw.unlink()
    for _ in range(3):
        try:
            subprocess.run(['/usr/bin/google-chrome', '--no-sandbox', '--headless=new', '--disable-gpu', '--hide-scrollbars',
                '--default-background-color=00000000', '--force-device-scale-factor=1', f'--window-size={w},{h}',
                f'--screenshot={raw}', p.as_uri()], capture_output=True, timeout=45)
        except subprocess.TimeoutExpired:
            subprocess.run(['pkill', '-f', f'screenshot={raw}'])
        if raw.exists(): break
    assert raw.exists(), name
    out.parent.mkdir(parents=True, exist_ok=True)
    save_indexed(Image.open(raw).convert('RGBA'), out)
    print('ok', out, out.stat().st_size, flush=True)

if __name__ == '__main__':
    R = json.loads(pathlib.Path(sys.argv[1]).read_text()); outdir = pathlib.Path(sys.argv[2])
    n = R['slug']; G.mkdir(exist_ok=True)
    if R.get('mark'):
        shutil.copy(LOGOS / R['mark'], G / R['mark'])
    for t in T:
        render(f'{n}-cover-{t}', cover(R, t), 1600, 720, outdir / f'cover-{t}.png')
        render(f'{n}-flow-{t}', flow(R, t), 1600, 1000, outdir / f'flow-{t}.png')
    render(f'{n}-social-preview', cover(R, 'dark', 1280, 640, social=True), 1280, 640, outdir / 'social-preview.png')
