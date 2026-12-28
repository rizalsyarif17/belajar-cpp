"""ICORE motion-graphic explainer renderer (1080x1920, 30fps).
Usage: explainer.py script.json out_video.mp4 timeline_out.json [t0 t1]"""
import sys, json, math, random, subprocess, functools, time
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
sys.path.insert(0, __file__.rsplit('/', 1)[0])
import gfx
from gfx import (_safe_composite, W, H, ease_out_cubic, ease_in_cubic, ease_out_back, ease_in_out_cubic, ease_out_quint, clamp,
                 paste_scaled, font, shadowed_text, PURPLE)

FPS = 30
YELLOW = (253, 233, 24, 255)
UI = '/usr/share/fonts/opentype/inter/'
def ui(size, w='SemiBold'): return font(UI + f'Inter-{w}.otf', size)

script = json.load(open(sys.argv[1])); out = sys.argv[2]; tl_out = sys.argv[3]
T0 = float(sys.argv[4]) if len(sys.argv) > 4 else 0; T1 = float(sys.argv[5]) if len(sys.argv) > 5 else None

# ---------------- timeline ----------------
LEAD = {'hook': 0.15, 'cta': 1.5}     # cta starts with the ICORE card before the voice
PAD = 0.35
scenes, t = [], 0.0
for l in script:
    lead = LEAD.get(l['id'], 0.12)
    d = round((lead + l['dur'] + PAD) * FPS) / FPS
    scenes.append(dict(id=l['id'], t0=t, t1=t + d, vo=t + lead, words=l['words'], say=l['say'])); t += d
TOTAL = t
json.dump({'total': TOTAL, 'scenes': [{k: s[k] for k in ('id', 't0', 't1', 'vo')} for s in scenes]}, open(tl_out, 'w'), indent=1)
SC = {s['id']: s for s in scenes}

def wt(sid, sub, nth=0):
    """absolute time when the nth word containing `sub` starts in scene sid"""
    s = SC[sid]; k = 0
    for w in s['words']:
        if sub.lower() in w['w'].lower():
            if k == nth: return s['vo'] + w['s']
            k += 1
    return s['vo']

# ---------------- background ----------------
def make_bg():
    y = np.linspace(0, 1, H)[:, None]
    top, bot = np.array([10, 14, 32]), np.array([22, 18, 52])
    g = (top + (bot - top) * y)[:, None, :].repeat(W, 1).reshape(H, W, 3)
    im = Image.fromarray(g.astype(np.uint8)).convert('RGBA')
    glow = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(glow)
    d.ellipse((-300, 900, 700, 1900), fill=(110, 40, 200, 90)); d.ellipse((500, 300, 1400, 1200), fill=(30, 90, 200, 70))
    im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(160)))
    return im
BG = make_bg()
R = random.Random(9)
BOKEH = [dict(x=R.uniform(0, W), y=R.uniform(0, H), r=R.uniform(6, 26), a=R.uniform(40, 110), sp=R.uniform(6, 22),
              c=R.choice([(150, 110, 255), (90, 170, 255), (255, 220, 120)])) for _ in range(34)]
@functools.lru_cache(None)
def bokeh_sprite(r, c, a):
    s = int(r * 4); im = Image.new('RGBA', (s, s), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((s / 2 - r, s / 2 - r, s / 2 + r, s / 2 + r), fill=c + (int(a),))
    return im.filter(ImageFilter.GaussianBlur(r * 0.5))
def background(t):
    im = BG.copy()
    for b in BOKEH:
        y = (b['y'] - b['sp'] * t) % (H + 120) - 60
        sp = bokeh_sprite(int(b['r']), b['c'], int(b['a'] * (0.7 + 0.3 * math.sin(t * 1.3 + b['x']))) // 8 * 8)
        _safe_composite(im, sp, int(b['x'] - sp.width / 2), int(y - sp.height / 2))
    return im

# ---------------- phone ----------------
SW, SH, SR = 500, 1084, 70
PW, PH = SW + 56, SH + 56
def make_phone_body():
    im = Image.new('RGBA', (PW + 40, PH + 40), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    o = 20
    d.rounded_rectangle((o - 5, 150 + o, o + 2, 230 + o), 3, fill=(70, 74, 86, 255))       # action button
    d.rounded_rectangle((o - 5, 260 + o, o + 2, 360 + o), 3, fill=(70, 74, 86, 255))
    d.rounded_rectangle((o + PW - 2, 280 + o, o + PW + 5, 420 + o), 3, fill=(70, 74, 86, 255))
    d.rounded_rectangle((o, o, o + PW, o + PH), 96, fill=(46, 50, 62, 255))                 # frame
    d.rounded_rectangle((o + 4, o + 4, o + PW - 4, o + PH - 4), 92, fill=(14, 15, 20, 255))   # bezel
    rim = Image.new('RGBA', im.size, (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle((o + 1, o + 1, o + PW - 1, o + PH - 1), 95, outline=(150, 160, 190, 150), width=2)
    im.alpha_composite(rim)
    return im
BODY = make_phone_body()
MASK = Image.new('L', (SW, SH), 0); ImageDraw.Draw(MASK).rounded_rectangle((0, 0, SW - 1, SH - 1), SR, fill=255)
SHADOW = Image.new('RGBA', (PW + 200, PH + 200), (0, 0, 0, 0))
ImageDraw.Draw(SHADOW).rounded_rectangle((100, 130, 100 + PW, 130 + PH), 96, fill=(0, 0, 0, 150))
SHADOW = SHADOW.filter(ImageFilter.GaussianBlur(40))

def status_bar(d, light=True, time_txt='21:47'):
    c = (255, 255, 255, 255) if light else (0, 0, 0, 255)
    d.text((58, 34), time_txt, font=ui(26, 'SemiBold'), fill=c)
    d.rounded_rectangle((SW / 2 - 88, 22, SW / 2 + 88, 72), 26, fill=(0, 0, 0, 255))     # island
    for i in range(4): d.rectangle((370 + i * 9, 52 - i * 5, 376 + i * 9, 58), fill=c)
    d.rounded_rectangle((418, 38, 456, 58), 6, outline=c, width=2); d.rectangle((421, 41, 448, 55), fill=c)

def tap(canvas_draw_target, x, y, k):
    """tap ripple on a screen image; k: 0..1 progress of a 0.5s tap"""
    if not (0 <= k <= 1): return
    d = ImageDraw.Draw(canvas_draw_target)
    r = 18 + 50 * ease_out_cubic(k); a = int(200 * (1 - k))
    d.ellipse((x - r, y - r, x + r, y + r), outline=(255, 255, 255, a), width=5)
    if k < .5: d.ellipse((x - 22, y - 22, x + 22, y + 22), fill=(255, 255, 255, int(140 * (1 - 2 * k))))

def card(d, box, r=26, fill=(28, 28, 30, 255)): d.rounded_rectangle(box, r, fill=fill)
def toggle(d, x, y, on_k):
    """iOS-like switch, on_k in 0..1"""
    col = tuple(int(a + (b - a) * on_k) for a, b in zip((72, 72, 74), (48, 209, 88))) + (255,)
    d.rounded_rectangle((x, y, x + 78, y + 46), 23, fill=col)
    cx = x + 23 + 32 * on_k; d.ellipse((cx - 19, y + 4, cx + 19, y + 42), fill=(255, 255, 255, 255))

# --------------- screens (return RGBA SWxSH) ----------------
@functools.lru_cache(None)
def grad(c0, c1):
    y = np.linspace(0, 1, SH)[:, None, None]
    a = (np.array(c0) + (np.array(c1) - np.array(c0)) * y).repeat(SW, 1)
    return Image.fromarray(a.astype(np.uint8)).convert('RGBA')
def check(d, cx, cy, r, col, w=6):
    d.line((cx - r, cy, cx - r * .3, cy + r * .7, cx + r, cy - r * .6), fill=col, width=w, joint='curve')
def scr_lock(t, charging_k=0, flash=0, photo_k=0):
    im = grad((20, 24, 60), (60, 34, 130)).copy(); d = ImageDraw.Draw(im)
    status_bar(d)
    d.text((SW / 2, 150), 'Senin, 28 Desember', font=ui(26, 'Medium'), fill=(230, 230, 240, 230), anchor='mm')
    d.text((SW / 2, 250), '21:47', font=ui(150, 'Bold'), fill=(240, 240, 255, 255), anchor='mm')
    if charging_k > 0:
        k = ease_out_back(charging_k, 2)
        bw = int(300 * k);
        if bw > 20:
            d.rounded_rectangle((SW / 2 - bw / 2, 420, SW / 2 + bw / 2, 500), 40, fill=(30, 30, 34, 235))
            if k > .6:
                im.alpha_composite(emoji_img('⚡', 40), (int(SW / 2 - 112), 440))
                d.text((SW / 2 + 20, 460), 'Mengisi daya', font=ui(26, 'SemiBold'), fill=(255, 255, 255, 255), anchor='mm')
    d.rounded_rectangle((SW / 2 - 70, SH - 22, SW / 2 + 70, SH - 14), 4, fill=(255, 255, 255, 200))
    if photo_k > 0:
        k = ease_out_back(photo_k, 2); s = int(220 * k)
        if s > 10:
            ph = gfx.sticker_image('🥷', 'MUKA MALING').resize((s, int(s * 1.2)))
            im.alpha_composite(ph, (int(SW / 2 - ph.width / 2), 560))
    if flash > 0: im.alpha_composite(Image.new('RGBA', (SW, SH), (255, 255, 255, int(255 * flash))))
    return im

APPS = [(255, 149, 0), (52, 199, 89), (0, 122, 255), (255, 45, 85), (175, 82, 222), (90, 200, 250), (255, 204, 0), (88, 86, 214),
        (255, 59, 48), (48, 176, 199), (162, 132, 94), (142, 142, 147)]
def shortcut_icon(s):
    im = Image.new('RGBA', (s, s), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, s - 1, s - 1), int(s * .23), fill=(24, 24, 40, 255))
    for i, c in enumerate([(255, 70, 140), (80, 120, 255)]):
        o = s * (.2 + .14 * i)
        d.rounded_rectangle((s * .18 + i * s * .14, s * .18 + i * s * .14, s * .62 + i * s * .14, s * .62 + i * s * .14),
                            int(s * .12), fill=c + (235,))
    return im
def scr_home(t, hl_k=0, tap_k=-1):
    im = grad((40, 30, 90), (70, 30, 130)).copy(); d = ImageDraw.Draw(im)
    status_bar(d)
    s, gap = 92, 26; x0 = (SW - (4 * s + 3 * gap)) / 2
    for i in range(16):
        x = x0 + (i % 4) * (s + gap); y = 130 + (i // 4) * (s + 58)
        if i == 9:
            k = 1 + 0.18 * math.sin(clamp(hl_k) * math.pi) if hl_k > 0 else 1
            ic = shortcut_icon(s)
            if k != 1: ic = ic.resize((int(s * k), int(s * k)))
            im.alpha_composite(ic, (int(x + s / 2 - ic.width / 2), int(y + s / 2 - ic.height / 2)))
            d.text((x + s / 2, y + s + 18), 'Pintasan', font=ui(20, 'Medium'), fill=(255, 255, 255, 255), anchor='mm')
            if hl_k > 0:
                d.rounded_rectangle((x - 10, y - 10, x + s + 10, y + s + 36), 30, outline=(253, 233, 24, int(255 * min(1, hl_k * 3))), width=5)
            tap(im, x + s / 2, y + s / 2, tap_k)
        else:
            c = APPS[i % len(APPS)]
            d.rounded_rectangle((x, y, x + s, y + s), 22, fill=c + (255,))
            d.rounded_rectangle((x + 18, y + 26, x + s - 18, y + s - 26), 10, fill=(255, 255, 255, 70))
    d.rounded_rectangle((26, SH - 150, SW - 26, SH - 40), 40, fill=(255, 255, 255, 50))
    return im

def ios_header(d, title, back=None):
    status_bar(d)
    if back: d.text((30, 104), '‹ ' + back, font=ui(26, 'Medium'), fill=(10, 132, 255, 255))
    d.text((30, 140), title, font=ui(46, 'Bold'), fill=(255, 255, 255, 255))

def scr_automation(t, s):
    """auto scene: states driven by word timings"""
    im = Image.new('RGBA', (SW, SH), (0, 0, 0, 255)); d = ImageDraw.Draw(im)
    t_tab, t_new, t_chg, t_con = wt('auto', 'Otomatisasi'), wt('auto', 'baru'), wt('auto', 'Pengisi'), wt('auto', 'Tersambung')
    if t < t_new + 0.35:
        ios_header(d, 'Otomatisasi')
        d.text((SW / 2, 520), 'Belum ada otomatisasi', font=ui(28, 'SemiBold'), fill=(142, 142, 147, 255), anchor='mm')
        card(d, (110, 580, SW - 110, 650), 35, fill=(10, 132, 255, 255))
        d.text((SW / 2, 615), '+ Otomatisasi Baru', font=ui(26, 'SemiBold'), fill=(255, 255, 255, 255), anchor='mm')
        # tab bar
        d.rectangle((0, SH - 120, SW, SH), fill=(18, 18, 20, 255))
        for i, (lbl, on) in enumerate([('Pintasan', 0), ('Otomatisasi', 1), ('Galeri', 0)]):
            d.text((SW / 6 + i * SW / 3, SH - 70), lbl, font=ui(20, 'SemiBold'), fill=(10, 132, 255, 255) if on else (142, 142, 147, 255), anchor='mm')
        tap(im, SW / 2, SH - 70, (t - t_tab + .1) / .5)
        tap(im, SW / 2, 615, (t - t_new + .05) / .5)
    else:
        ios_header(d, 'Kapan', back='Otomatisasi')
        items = ['Waktu', 'Alarm', 'Email', 'Wi-Fi', 'Bluetooth', 'Mode Pesawat', 'Pengisi Daya', 'Baterai']
        sel = t > t_chg
        for i, it in enumerate(items):
            y = 230 + i * 84
            hl = sel and it == 'Pengisi Daya'
            card(d, (24, y, SW - 24, y + 72), 20, fill=(48, 44, 20, 255) if hl else (28, 28, 30, 255))
            d.text((50, y + 36), it, font=ui(27, 'SemiBold'),
                   fill=(253, 233, 24, 255) if hl else (255, 255, 255, 255), anchor='lm')
            if it == 'Pengisi Daya': tap(im, SW - 90, y + 36, (t - t_chg + .05) / .5)
        if t > t_chg + .4:
            k = ease_out_cubic((t - t_chg - .4) / .35)
            y0 = SH - int(330 * k)
            card(d, (0, y0, SW, SH + 30), 40, fill=(38, 38, 42, 255))
            d.text((SW / 2, y0 + 50), 'Pengisi Daya', font=ui(28, 'Bold'), fill=(255, 255, 255, 255), anchor='mm')
            for j, opt in enumerate(['Tersambung', 'Terputus']):
                yy = y0 + 110 + j * 80
                d.text((50, yy + 30), opt, font=ui(28, 'SemiBold'), fill=(255, 255, 255, 255), anchor='lm')
                if opt == 'Tersambung' and t > t_con:
                    check(d, SW - 60, yy + 30, 14, (10, 132, 255, 255))
                    tap(im, SW / 2, yy + 30, (t - t_con + .05) / .5)
    return im

def scr_silent(t):
    im = Image.new('RGBA', (SW, SH), (0, 0, 0, 255)); d = ImageDraw.Draw(im)
    ios_header(d, 'Otomatisasi', back='Kembali')
    t_run, t_off = wt('silent', 'Segera'), wt('silent', 'Dijalankan')
    card(d, (24, 230, SW - 24, 330), 22)
    d.text((50, 262), 'Saat iPhone tersambung', font=ui(24, 'SemiBold'), fill=(255, 255, 255, 255))
    d.text((50, 296), 'ke pengisi daya', font=ui(24, 'Medium'), fill=(142, 142, 147, 255))
    card(d, (24, 360, SW - 24, 620), 22)
    for j, opt in enumerate(['Jalankan Setelah Konfirmasi', 'Jalankan Segera']):
        y = 380 + j * 84; on = (j == 1) == (t > t_run)
        d.ellipse((46, y + 18, 80, y + 52), outline=(10, 132, 255, 255), width=3)
        if on: d.ellipse((54, y + 26, 72, y + 44), fill=(10, 132, 255, 255))
        d.text((100, y + 35), opt, font=ui(24, 'SemiBold'), fill=(255, 255, 255, 255), anchor='lm')
    tap(im, 63, 499, (t - t_run + .05) / .5)
    d.line((46, 548, SW - 46, 548), fill=(56, 56, 58, 255), width=2)
    d.text((50, 584), 'Beri Tahu Saat Dijalankan', font=ui(24, 'SemiBold'), fill=(255, 255, 255, 255), anchor='lm')
    k = 1 - ease_in_out_cubic((t - t_off) / .3)
    toggle(d, SW - 120, 561, k); tap(im, SW - 81, 584, (t - t_off + .05) / .5)
    return im

ACTIONS = [  # (scene, rows) rows: (icon, title, sub, toggle_label or None)
    ('s1', [('✈️', 'Atur Mode Pesawat', 'Mati', None), ('📶', 'Atur Data Seluler', 'Nyala', None)]),
    ('s2', [('📍', 'Dapatkan Lokasi Saat Ini', '', None)]),
    ('s3', [('📷', 'Ambil Foto', 'Kamera Depan', 'Tampilkan Pratinjau Kamera')]),
    ('s4', [('✉️', 'Kirim Email', 'ke: kamu@email.com · Foto + Lokasi', 'Tampilkan Lembar Tulis')]),
]
@functools.lru_cache(None)
def emoji_img(e, s):
    ef = ImageFont.truetype(gfx.EMOJI_FONT, 109)
    im = Image.new('RGBA', (140, 140), (0, 0, 0, 0)); ImageDraw.Draw(im).text((6, 6), e, font=ef, embedded_color=True)
    return im.crop(im.getbbox()).resize((s, s), Image.LANCZOS)
def scr_actions(t):
    im = Image.new('RGBA', (SW, SH), (0, 0, 0, 255)); d = ImageDraw.Draw(im)
    ios_header(d, 'Aksi', back='Otomatisasi')
    rows = []
    for sid, rr in ACTIONS:
        base = SC[sid]['vo'] + 0.9
        for j, r in enumerate(rr): rows.append((base + j * 0.9, sid, r))
    y = 230; shown = [(t0, sid, r) for t0, sid, r in rows if t >= t0 - 0.0]
    hts = [140 if r[3] else 104 for _, _, r in shown]
    scroll = max(0, sum(h + 16 for h in hts) - 780)
    y -= scroll
    for (t0, sid, r), h in zip(shown, hts):
        k = ease_out_back((t - t0) / .35, 1.8)
        x = int((1 - k) * 300) if k < 1 else 0
        a = min(1, (t - t0) / .15)
        lay = Image.new('RGBA', (SW, h + 4), (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
        new = t - t0 < 1.2
        card(ld, (24, 0, SW - 24, h), 22, fill=(36, 36, 44, 255) if new else (28, 28, 30, 255))
        if new: ld.rounded_rectangle((24, 0, SW - 24, h), 22, outline=(253, 233, 24, int(255 * (1 - (t - t0) / 1.2))), width=4)
        lay.alpha_composite(emoji_img(r[0], 44), (44, 22))
        ld.text((104, 26), r[1], font=ui(25, 'Bold'), fill=(255, 255, 255, 255))
        if r[2]: ld.text((104, 60), r[2], font=ui(20, 'Medium'), fill=(10, 132, 255, 255))
        if r[3]:
            ld.text((44, 114), r[3], font=ui(20, 'Medium'), fill=(200, 200, 205, 255), anchor='lm')
            toff = wt(sid, 'matikan') + .3
            toggle(ld, SW - 116, 92, 1 - ease_in_out_cubic((t - toff) / .3))
            tap(lay, SW - 77, 115, (t - toff + .05) / .5)
        if a < 1: lay.putalpha(lay.getchannel('A').point(lambda v: int(v * a)))
        im.alpha_composite(lay, (x, int(y))); y += h + 16
    return im

def scr_inbox(t):
    im = Image.new('RGBA', (SW, SH), (0, 0, 0, 255)); d = ImageDraw.Draw(im)
    ios_header(d, 'Kotak Masuk', back='Kotak Surat')
    t_in = wt('result', 'begitu') + .3
    old = [('Promo Toko', 'Diskon akhir tahun...'), ('Bank', 'Laporan bulanan Anda'), ('Teman', 'Besok jadi ketemu?')]
    k = ease_out_back((t - t_in) / .4, 1.6) if t > t_in else 0
    off = int(250 * ease_out_cubic(clamp((t - t_in) / .4)))
    for i, (a, b) in enumerate(old):
        y = 230 + off + i * 120
        d.text((50, y + 10), a, font=ui(25, 'Bold'), fill=(255, 255, 255, 255)); d.text((50, y + 48), b, font=ui(22, 'Medium'), fill=(142, 142, 147, 255))
        d.line((50, y + 100, SW - 30, y + 100), fill=(44, 44, 46, 255), width=2)
    if k > 0:
        lay = Image.new('RGBA', (SW, 240), (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
        card(ld, (16, 0, SW - 16, 232), 24, fill=(30, 40, 70, 255))
        ld.ellipse((34, 22, 50, 38), fill=(10, 132, 255, 255))
        ld.text((62, 16), 'iPhone Kamu', font=ui(25, 'Bold'), fill=(255, 255, 255, 255))
        ld.text((62, 50), 'Foto + Lokasi terlampir', font=ui(22, 'SemiBold'), fill=(253, 233, 24, 255))
        lay.alpha_composite(gfx.sticker_image('🥷', ' ').resize((110, 130)), (40, 92))
        mp = Image.new('RGBA', (250, 120), (40, 70, 60, 255)); md = ImageDraw.Draw(mp)
        for gx in range(0, 250, 30): md.line((gx, 0, gx - 40, 120), fill=(70, 110, 95, 255), width=3)
        for gy in range(0, 120, 30): md.line((0, gy, 250, gy + 10), fill=(70, 110, 95, 255), width=3)
        mp.alpha_composite(emoji_img('📍', 50), (100, 20))
        mm = Image.new('L', mp.size, 0); ImageDraw.Draw(mm).rounded_rectangle((0, 0, 249, 119), 18, fill=255)
        lay.paste(mp, (180, 96), mm)
        im.alpha_composite(lay.resize((int(SW * k), int(240 * k))) if k < .98 else lay, (int(SW / 2 - SW * min(k, 1) / 2), 220))
    return im

def scr_findmy(t):
    im = Image.new('RGBA', (SW, SH), (6, 22, 16, 255)); d = ImageDraw.Draw(im)
    status_bar(d)
    cx, cy = SW / 2, 440
    for i in range(4):
        r = ((t * 120 + i * 90) % 360)
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(48, 209, 88, int(200 * (1 - r / 360))), width=4)
    d.ellipse((cx - 50, cy - 50, cx + 50, cy + 50), fill=(48, 209, 88, 255))
    im.alpha_composite(emoji_img('📱', 56), (int(cx - 28), int(cy - 28)))
    card(d, (24, 760, SW - 24, 900), 24)
    d.text((50, 800), 'Lacak iPhone', font=ui(28, 'Bold'), fill=(255, 255, 255, 255))
    d.text((50, 842), 'Find My', font=ui(22, 'Medium'), fill=(142, 142, 147, 255))
    toggle(d, SW - 120, 805, ease_in_out_cubic((t - wt('findmy', 'wajib')) / .3))
    tap(im, SW - 81, 828, (t - wt('findmy', 'wajib') + .05) / .5)
    return im

# ---------------- composition per scene ----------------
def phone_layer(screen, t):
    lay = BODY.copy()
    lay.paste(screen, (20 + 28, 20 + 28), MASK)
    # glass sheen
    sh = Image.new('RGBA', lay.size, (0, 0, 0, 0)); ImageDraw.Draw(sh).polygon(
        [(lay.width * .55, 0), (lay.width, 0), (lay.width, lay.height * .25), (lay.width * .2, lay.height * .55)], fill=(255, 255, 255, 10))
    lay.alpha_composite(sh)
    return lay

PHONE_C = (W / 2, 1185)
PS = 1.12
def scene_screen(s, t):
    sid = s['id']
    if sid == 'hook':
        return scr_lock(t, charging_k=(t - wt('hook', 'dicas')) / .4 if t > wt('hook', 'dicas') else 0)
    if sid == 'payoff':
        tf = wt('payoff', 'memotret')
        fl = max(0, 1 - abs(t - tf - .1) / .18) if abs(t - tf - .1) < .18 else 0
        return scr_lock(t, charging_k=1, flash=fl, photo_k=(t - tf - .15) / .4 if t > tf + .15 else 0)
    if sid == 'app':
        tp = wt('app', 'Pintasan')
        return scr_home(t, hl_k=(t - tp + .2) / 1.0 if t > tp - .2 else 0, tap_k=(t - tp - .5) / .5)
    if sid == 'auto': return scr_automation(t, s)
    if sid == 'silent': return scr_silent(t)
    if sid in ('s1', 's2', 's3', 's4'): return scr_actions(t)
    if sid == 'result': return scr_inbox(t)
    if sid == 'warn': return scr_actions(t)
    if sid == 'findmy': return scr_findmy(t)
    return scr_lock(t, charging_k=1)

def phone_motion(s, t):
    """returns (dx, dy, scale, rot) camera-ish motion for the phone"""
    lt = t - s['t0']; d = s['t1'] - s['t0']
    if s['id'] == 'hook':
        k = ease_out_back(lt / .55, 1.4)
        return 0, (1 - k) * 1300, PS * (0.94 + 0.06 * k), -6 * (1 - k)
    sc = 1.0 + 0.035 * ease_in_out_cubic(lt / d)                          # slow push-in each scene
    punch = 0.05 * (1 - ease_out_cubic(lt / .3)) if lt < .3 else 0        # scene-change punch
    rot = 1.2 * math.sin(t * 0.8)
    if s['id'] == 'warn': return 0, 120 * ease_out_cubic(lt / .4), PS * 0.9, rot
    return 0, 0, PS * (sc - punch), rot

def draw_step_badge(canvas, n, title, lt):
    k = ease_out_back(lt / .4, 2.0)
    if k <= 0: return
    b = Image.new('RGBA', (900, 130), (0, 0, 0, 0)); d = ImageDraw.Draw(b)
    d.ellipse((10, 10, 120, 120), fill=YELLOW)
    d.text((65, 66), str(n), font=font(gfx.TITLE_FONT, 80), fill=(15, 15, 15, 255), anchor='mm')
    tw = shadowed_text(title, font(gfx.CAP_FONT, 50), stroke=0, shadow=(3, 4), shadow_alpha=150)
    b.alpha_composite(tw, (140, 65 - tw.height // 2))
    paste_scaled(canvas, b, W / 2 + (1 - min(k, 1)) * -300, 432, min(1.0, 0.6 + 0.4 * k), 0, min(1, lt / .15))

STEP_T = {'s1': (1, 'MODE PESAWAT & DATA'), 's2': (2, 'AMBIL LOKASI'), 's3': (3, 'FOTO KAMERA DEPAN'), 's4': (4, 'KIRIM KE EMAIL')}
STICKERS = [  # (scene, word, emoji, text, x, y, dur)
    ('hook', 'malingnya', '🥷', 'MALING!', 830, 760, 2.2),
    ('payoff', 'memotret', '📸', 'CEKREK!', 840, 700, 2.0),
    ('payoff', 'email', '📍', 'LOKASI\nTERKIRIM', 240, 820, 2.2),
    ('silent', 'nggak', '🤫', 'DIAM-DIAM', 830, 760, 2.0),
    ('result', 'langsung', '😎', 'KETAHUAN!', 840, 760, 2.4),
    ('findmy', 'wajib', '✅', 'WAJIB ON', 840, 760, 2.0),
]

def draw_warn(canvas, s, t):
    lt = t - s['t0']
    dim = Image.new('RGBA', (W, H), (5, 6, 15, int(150 * ease_out_cubic(lt / .3))))
    canvas.alpha_composite(dim)
    k = ease_out_back(lt / .4, 1.8)
    cd = Image.new('RGBA', (920, 760), (0, 0, 0, 0)); d = ImageDraw.Draw(cd)
    d.rounded_rectangle((0, 0, 919, 759), 48, fill=(255, 255, 255, 250))
    d.rounded_rectangle((0, 0, 919, 150), 48, fill=YELLOW); d.rectangle((0, 100, 919, 150), fill=YELLOW)
    cd.alpha_composite(emoji_img('⚠️', 90), (50, 30))
    d.text((170, 75), 'SYARATNYA', font=font(gfx.TITLE_FONT, 92), fill=(15, 15, 15, 255), anchor='lm')
    pts = [(wt('warn', 'harus'), 'HP sudah pernah dibuka\nsekali sejak dinyalakan'),
           (wt('warn', 'Jalankan'), 'Jalankan sekali dulu\nuntuk izin kamera & lokasi')]
    y = 200
    for tt, txt in pts:
        a = clamp((t - tt + .1) / .25)
        if a > 0:
            d.ellipse((60, y + 14, 120, y + 74), fill=PURPLE)
            check(d, 90, y + 44, 16, (255, 255, 255, int(255 * a)), 7)
            d.multiline_text((150, y), txt, font=ui(46, 'Bold'), fill=(20, 20, 30, int(255 * a)), spacing=10)
        y += 260
    paste_scaled(canvas, cd, W / 2, 1150, min(1, k), 0, min(1, lt / .2))

def draw_cta(canvas, s, t):
    lt = t - s['t0']
    if lt < 1.45:
        gfx.draw_title_card(canvas, lt, 1.45, 'ICORE', 'SERVIS'); return False
    canvas.alpha_composite(Image.new('RGBA', (W, H), (250, 250, 250, 255)))
    st = gfx._stripe_block()
    gfx._safe_composite(canvas, st, -100, 40); gfx._safe_composite(canvas, st, W - st.width + 100, H - st.height - 40)
    lt2 = lt - 1.45
    items = [(0.0, '💾', 'SIMPAN VIDEO INI'), (wt('cta', 'kirim') - s['t0'] - 1.45, '📤', 'KIRIM KE TEMAN\nPENGGUNA iPHONE'),
             (wt('cta', 'follow') - s['t0'] - 1.45, '➕', 'FOLLOW\nICORE SERVIS')]
    y = 640
    for t0, e, txt in items:
        k = ease_out_back((lt2 - t0) / .35, 2.2)
        if k > 0:
            row = Image.new('RGBA', (900, 230), (0, 0, 0, 0)); d = ImageDraw.Draw(row)
            row.alpha_composite(emoji_img(e, 120), (20, 50))
            ti = gfx._skew(shadowed_text(txt.split('\n')[0], font(gfx.TITLE_FONT, 92), fill=(15, 15, 15, 255), shadow_alpha=0, pad=6))
            row.alpha_composite(ti, (170, 40 if '\n' in txt else 60))
            if '\n' in txt:
                t2 = gfx._skew(shadowed_text(txt.split('\n')[1], font(gfx.TITLE_FONT, 72), fill=(121, 11, 193, 255), shadow_alpha=0, pad=6))
                row.alpha_composite(t2, (175, 140))
            paste_scaled(canvas, row, W / 2, y, min(1, k), 0, 1)
        y += 260
    return True

# captions: groups of <=3 words from the voice timings
CAPS = []
for s in scenes:
    ws = [dict(text=w['w'].strip('.,!?'), t0=s['vo'] + w['s'], t1=s['vo'] + w['e'], p=w['w'][-1] in '.,!?') for w in s['words']]
    cur = []
    for w in ws:
        cur.append(w)
        if len(cur) >= 3 or w['p'] or sum(len(x['text']) for x in cur) > 18:
            CAPS.append(cur); cur = []
    if cur: CAPS.append(cur)
CAPG = []
for i, g in enumerate(CAPS):
    t0 = g[0]['t0'] - .05; t1 = min(CAPS[i + 1][0]['t0'] - .05 if i + 1 < len(CAPS) else TOTAL, g[-1]['t1'] + .4)
    CAPG.append(dict(t0=t0, t1=t1, words=g))
gfx.CAP_SIZE = 50; gfx.CAP_Y = 290
gfx.caption_image.cache_clear()

def frame(t):
    s = next(x for x in scenes if x['t0'] <= t < x['t1']) if t < TOTAL else scenes[-1]
    canvas = background(t)
    sid = s['id']
    if sid == 'cta':
        if draw_cta(canvas, s, t):
            pass
        pb = False
    else:
        scr = scene_screen(s, t)
        ph = phone_layer(scr, t)
        dx, dy, sc, rot = phone_motion(s, t)
        paste_scaled(canvas, SHADOW, PHONE_C[0] + dx, PHONE_C[1] + dy + 40, sc, rot, 0.9)
        paste_scaled(canvas, ph, PHONE_C[0] + dx, PHONE_C[1] + dy, sc, rot, 1)
        # charger cable for lock-screen scenes
        if sid in ('hook', 'payoff'):
            tc = wt('hook', 'dicas')
            k = ease_out_cubic((t - tc + .5) / .5) if sid == 'hook' else 1
            if k > 0:
                cb = Image.new('RGBA', (60, 500), (0, 0, 0, 0)); cdd = ImageDraw.Draw(cb)
                cdd.rounded_rectangle((8, 0, 52, 90), 10, fill=(235, 235, 240, 255)); cdd.rectangle((24, -10, 36, 4), fill=(190, 190, 200, 255))
                cdd.rectangle((26, 90, 34, 500), fill=(235, 235, 240, 255))
                yb = PHONE_C[1] + dy + PH * sc / 2 + 6 + (1 - k) * 260
                paste_scaled(canvas, cb, PHONE_C[0], yb + 250, sc, 0, 1)
        if sid in STEP_T: draw_step_badge(canvas, *STEP_T[sid], t - s['vo'] + .1)
        if sid == 'warn': draw_warn(canvas, s, t)
        pb = True
    for (ssid, word, e, txt, x, y, d) in STICKERS:
        t0 = wt(ssid, word); d = min(d, SC[ssid]['t1'] - t0)
        if t0 <= t < t0 + d: gfx.draw_sticker(canvas, t - t0, d, e, txt, x, y)
    if sid != 'cta' or t - s['t0'] >= 1.45:
        for g in CAPG:
            if g['t0'] <= t < g['t1']:
                if sid == 'cta': break
                gfx.draw_caption(canvas, g, t); break
    # progress bar (retention)
    if not (sid == 'cta' and t - s['t0'] < 1.45):
        canvas.paste(YELLOW, (0, 0, int(W * min(1, (t + 1 / FPS) / TOTAL)), 16))
    return canvas.convert('RGB')

if __name__ == '__main__':
    t_end = min(T1 or TOTAL, TOTAL); n = int(round((t_end - T0) * FPS))
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                            '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', out], stdin=subprocess.PIPE)
    st = time.time()
    for i in range(n):
        enc.stdin.write(frame(T0 + i / FPS).tobytes())
        if i % 300 == 0: print(f'{i}/{n} {time.time() - st:.0f}s', flush=True)
    enc.stdin.close(); enc.wait(); print('done', TOTAL)
