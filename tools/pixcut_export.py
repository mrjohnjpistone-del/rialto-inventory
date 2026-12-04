"""PixCut S1 sticker export for the Rialto inventory (desktop).

Pulls items/places from the live inventory and writes print-ready 300-dpi images
for the Liene Photo PC program (Upload images -> place on the 4x7 sticker canvas -> Make it):

  <out>/singles/<CODE>.png    one sticker per file, transparent outside the rounded edge
  <out>/sheet-N.png           3.9 x 6.7 in sheets (1170 x 2010 px), stickers separated by gaps

Usage (Python 3.10+, Pillow, segno):
  python -X utf8 tools/pixcut_export.py --today                 # items added today
  python -X utf8 tools/pixcut_export.py --dept COST              # every COST item
  python -X utf8 tools/pixcut_export.py --codes COST-0001,COST-0002
  python -X utf8 tools/pixcut_export.py --locations              # all place stickers (large)
  python -X utf8 tools/pixcut_export.py --blank COST --count 20      # NEW blank stickers, rounded up to 24 (full sheets)
  python -X utf8 tools/pixcut_export.py --demo                  # sample stickers, no login needed
Options: --layout std|small|big   --out <folder>

Sign-in: the master admin code is read from env RIALTO_ADMIN_KEY or from
%USERPROFILE%\\.rialto_inventory.json {"admin_key": "..."} (never stored in the repo).
"""
import argparse, datetime, json, os, sys, urllib.request
from PIL import Image, ImageDraw, ImageFont
import segno

BASE = 'https://rialto-inventory.onrender.com'
DPI = 300
# Liene Photo only CUTS inside its dashed bleed line: 3.54 x 6.68 in on 4x7 sticker paper
# (measured on the canvas rulers, 2026-11-22). The sheet is 3.5 x 6.6 in; place it in Liene at
# W 3.5, H 6.6, X 0.02, Y 0.04 (inches, measured from the bleed line). Stickers are 0.2 in apart so
# Liene's 1.5 mm cut border around each one never touches its neighbour.
SHEET = (1050, 1980)
GAP, MARGIN = 60, 24          # px at 300 dpi: 0.2 in between stickers, 0.08 in at the edges
LAYOUTS = {
    'std':   dict(w=470, h=224, cols=2, rows=7),    # 1.57 x 0.75 in, 14 per sheet (Jay, 2026-12-04)
    'std12': dict(w=470, h=270, cols=2, rows=6),    # old 1.57 x 0.9 in, 12 per sheet
    'small': dict(w=294, h=294, cols=3, rows=5),    # 0.98 in square, 15 per sheet
    'big':   dict(w=1000, h=560, cols=1, rows=3),   # 3.33 x 1.87 in, places
}
LOC_DEPT = {'p': 'LOC', 'name': 'Location', 'room': '', 'color': '#111111'}
FONT = r'C:\Windows\Fonts\arialbd.ttf'
FONT_BLACK = r'C:\Windows\Fonts\ariblk.ttf'


def admin_key():
    k = os.environ.get('RIALTO_ADMIN_KEY')
    if k:
        return k
    p = os.path.join(os.path.expanduser('~'), '.rialto_inventory.json')
    try:
        return json.load(open(p, encoding='utf-8'))['admin_key']
    except Exception:
        sys.exit('No admin code. Set RIALTO_ADMIN_KEY or create ' + p)


def fetch_data():
    req = urllib.request.Request(BASE + '/api/login', data=json.dumps({'key': admin_key()}).encode(),
                                 headers={'Content-Type': 'application/json'}, method='POST')
    with urllib.request.urlopen(req, timeout=90) as r:
        cookie = r.headers.get('Set-Cookie').split(';')[0]
    req = urllib.request.Request(BASE + '/api/data', headers={'Cookie': cookie})
    with urllib.request.urlopen(req, timeout=90) as r:
        d = json.load(r)
    d['_cookie'] = cookie
    return d


def reserve(cookie, department, count):
    req = urllib.request.Request(BASE + '/api/reserve', data=json.dumps({'department': department, 'count': count}).encode(),
                                 headers={'Content-Type': 'application/json', 'x-rialto': '1', 'Cookie': cookie}, method='POST')
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)['codes']


def hex_rgb(h):
    h = h.lstrip('#'); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def ink(h):
    r, g, b = hex_rgb(h); return (17, 17, 17) if 0.299 * r + 0.587 * g + 0.114 * b > 160 else (255, 255, 255)


def font(size, black=False):
    try:
        return ImageFont.truetype(FONT_BLACK if black and os.path.exists(FONT_BLACK) else FONT, size)
    except OSError:
        return ImageFont.load_default()


def fit(draw, text, max_w, size, black=False):
    while size > 12:
        f = font(size, black)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 2
    return font(12, black)


def wrap(draw, text, f, max_w, max_lines):
    words, lines, cur = str(text).split(), [], ''
    for w in words:
        t = (cur + ' ' + w).strip()
        if draw.textlength(t, font=f) <= max_w:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
        if len(lines) == max_lines:
            break
    if len(lines) < max_lines and cur:
        lines.append(cur)
    if len(lines) == max_lines and ' '.join(lines) != ' '.join(words):
        l = lines[-1]
        while l and draw.textlength(l + '…', font=f) > max_w:
            l = l[:-1]
        lines[-1] = l + '…'
    return lines


def qr_url(code):
    return (BASE + ('/L/' if code.startswith('LOC-') else '/I/') + code).upper()


def sticker(code, dept, thing, layout, org=''):
    L = LAYOUTS[layout]; w, h = L['w'], L['h']; small = layout == 'small'; big = layout == 'big'
    compact = not small and not big and h < 250     # 14-per-sheet: 1-module quiet zone (sticker margin adds more), 1-line name
    qz = 1 if compact else 2
    img = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    mask = Image.new('L', (w, h), 0); ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=26, fill=255)
    body = Image.new('RGBA', (w, h), (255, 255, 255, 255)); d = ImageDraw.Draw(body)
    pad = 14; band = 54 if small else 96 if big else 62
    q = segno.make(qr_url(code), error='m', boost_error=False)
    n = q.symbol_size(border=qz)[0]
    avail = h - band - 70 if small else h - pad * 2
    cell = avail // n; qs = cell * n
    qx = (w - qs) // 2 if small else pad
    qy = band + 8 if small else (h - qs) // 2
    bx = 0 if small else qx + qs + 6
    col = hex_rgb(dept['color'])
    d.rectangle([bx, 0, w, band], fill=col)
    if dept['color'].lower() == '#ffffff':
        d.rectangle([bx, band - 4, w, band], fill=(17, 17, 17))
    bw = w - bx
    # Band: the department code, big. The organisation name gets its own line under the code.
    # Place stickers (bins, shelves, rooms): the band carries the place NAME ("BIN 4"); the LOC code is only small print.
    place = dept['p'] == 'LOC' and thing and thing.get('name')
    btxt = thing['name'].upper() if place else dept['p']
    f = fit(d, btxt, bw - 24 if place else bw * 0.8, int(band * 0.72), black=True)
    d.text((bx + 12, band / 2 + 2), btxt, font=f, fill=ink(dept['color']), anchor='lm')
    for r, row in enumerate(q.matrix_iter(scale=1, border=qz)):
        for c, dark in enumerate(row):
            if dark:
                d.rectangle([qx + c * cell, qy + r * cell, qx + (c + 1) * cell - 1, qy + (r + 1) * cell - 1], fill=(0, 0, 0))
    ORG = org.upper()
    if small:
        fc = fit(d, code, w - 24, 46)
        d.text((w / 2, h - 18), code, font=fc, fill=(17, 17, 17), anchor='ms')
        if ORG:
            d.text((w / 2, band + 4), ORG, font=fit(d, ORG, w - 30, 22, black=True), fill=(17, 17, 17), anchor='mt')
    elif place:
        tx = qx + qs + 16; tw = w - pad - tx
        ty = band + (64 if big else 36)
        if thing.get('area'):
            fa = font(46 if big else 26)
            for line in wrap(d, thing['area'], fa, tw, 2):
                d.text((tx, ty), line, font=fa, fill=(17, 17, 17), anchor='ls'); ty += 54 if big else 30
        if ORG:
            d.text((tx, ty), ORG, font=fit(d, ORG, tw, 40 if big else 24, black=True), fill=(17, 17, 17), anchor='ls')
        d.text((tx, h - (26 if big else 14)), code, font=fit(d, code, tw, 40 if big else 24), fill=(90, 90, 90), anchor='ls')
    else:
        tx = qx + qs + 16; tw = w - pad - tx
        fc = fit(d, code, tw, 96 if big else 58)
        ty = band + (92 if big else 54)
        d.text((tx, ty), code, font=fc, fill=(17, 17, 17), anchor='ls')
        if ORG:
            ty += 40 if big else 30
            d.text((tx, ty), ORG, font=fit(d, ORG, tw, 40 if big else 26, black=True), fill=(17, 17, 17), anchor='ls')
        if thing:
            fn = font(52 if big else 28)
            for line in wrap(d, thing.get('name', ''), fn, tw, 3 if big else 1 if compact else 2):
                ty += 62 if big else 33
                d.text((tx, ty), line, font=fn, fill=(17, 17, 17), anchor='ls')
            if dept['p'] != 'LOC' and thing.get('size'):
                ty += 33 if compact else 44
                d.text((tx, min(ty, h - 14)), 'Size ' + thing['size'], font=font(28 if compact else 34, black=True), fill=(17, 17, 17), anchor='ls')
        elif dept['p'] != 'LOC':
            d.text((tx, ty + 34), dept['name'], font=fit(d, dept['name'], tw, 24), fill=(85, 85, 85), anchor='ls')
    img.paste(body, (0, 0), mask)
    ImageDraw.Draw(img).rounded_rectangle([1, 1, w - 2, h - 2], radius=26, outline=(0, 0, 0, 46), width=2)
    return img


def sheets(imgs, layout):
    L = LAYOUTS[layout]; per = L['cols'] * L['rows']
    bw = L['cols'] * L['w'] + (L['cols'] - 1) * GAP; bh = L['rows'] * L['h'] + (L['rows'] - 1) * GAP
    x0 = (SHEET[0] - bw) // 2; y0 = (SHEET[1] - bh) // 2          # centred block, fixed 0.2 in gaps
    assert x0 >= MARGIN and y0 >= MARGIN, 'layout does not fit inside the cut area'
    out = []
    for s in range(0, len(imgs), per):
        sh = Image.new('RGBA', SHEET, (0, 0, 0, 0))
        for i, im in enumerate(imgs[s:s + per]):
            c, r = i % L['cols'], i // L['cols']
            sh.paste(im, (x0 + c * (L['w'] + GAP), y0 + r * (L['h'] + GAP)), im)
        out.append(sh)
    return out


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--codes'); g.add_argument('--dept'); g.add_argument('--today', action='store_true')
    g.add_argument('--locations', action='store_true'); g.add_argument('--demo', action='store_true')
    g.add_argument('--blank', metavar='DEPT', help='reserve and print NEW blank stickers for a department, e.g. COST')
    ap.add_argument('--count', type=int, default=12, help='with --blank: how many (rounded UP to full sheets)')
    ap.add_argument('--layout', choices=list(LAYOUTS), default=None)
    ap.add_argument('--out', default=None)
    ap.add_argument('--no-fill', action='store_true', help='allow a partial last sheet (normally filled with blanks)')
    ap.add_argument('--copies', type=int, default=None, help='stickers per code (place/bin stickers default to 2: lid + side)')
    a = ap.parse_args()

    if a.demo:
        D = {'settings': {'org': 'Bold Theatre', 'departments': [{'p': 'COST', 'name': 'Costumes', 'room': 'Costume shop', 'color': '#6b3fa0'},
                                          {'p': 'PROP', 'name': 'Props & set dressing', 'room': 'Prop room', 'color': '#f2c200'}]},
             'items': [{'code': 'COST-9001', 'name': 'DEMO USMC Alpha coat', 'size': '38S'},
                       {'code': 'COST-9002', 'name': 'DEMO USMC Alpha coat', 'size': '40R'},
                       {'code': 'PROP-9001', 'name': 'DEMO brass candlestick', 'size': ''}], 'locations': []}
        codes = [i['code'] for i in D['items']]
    else:
        D = fetch_data()
        items = D['items']
        if a.blank:
            dep = next((d for d in D['settings']['departments'] if d['p'] == a.blank.upper()), None)
            if not dep:
                sys.exit('No department with code ' + a.blank.upper())
            per = LAYOUTS[a.layout or 'std']['cols'] * LAYOUTS[a.layout or 'std']['rows']
            n = -(-max(1, a.count) // per) * per          # round UP to whole sheets
            codes = reserve(D['_cookie'], dep['name'], n)
            print('Reserved %d blank %s stickers (%s to %s)%s' % (n, dep['p'], codes[0], codes[-1], '' if n == a.count else ', rounded up from %d' % a.count))
        elif a.codes:
            codes = [c.strip().upper() for c in a.codes.split(',') if c.strip()]
        elif a.dept:
            codes = sorted(i['code'] for i in items if i['code'].startswith(a.dept.upper() + '-'))
        elif a.today:
            day = datetime.date.today().isoformat()
            codes = sorted(i['code'] for i in items if datetime.datetime.fromisoformat(i['created_at'].replace('Z', '+00:00')).astimezone().date().isoformat() == day)
        else:
            codes = sorted(l['code'] for l in D['locations'])
    if not codes:
        sys.exit('Nothing to print for that choice.')
    copies = a.copies or (2 if all(c.startswith('LOC-') for c in codes) else 1)
    codes = [c for c in codes for _ in range(copies)]
    depts = {d['p']: d for d in D['settings']['departments']}
    org = D['settings'].get('label_text') or D['settings'].get('org', '')
    by_code = {i['code']: i for i in D['items']}; locs = {l['code']: l for l in D.get('locations', [])}
    layout = a.layout or ('big' if all(c.startswith('LOC-') for c in codes) else 'std')
    # Never print a partial sheet (Jay, 2026-11-22): fill the empty spaces with the next blank
    # stickers of the same department, reserved so the numbers are never reused.
    per = LAYOUTS[layout]['cols'] * LAYOUTS[layout]['rows']; spare = (-len(codes)) % per
    last_dept = depts.get(codes[-1].split('-')[0])
    if spare and not a.demo and not a.no_fill and last_dept:
        extra = reserve(D['_cookie'], last_dept['name'], spare)
        codes = codes + extra
        print('Filled %d empty space(s) with blank stickers %s to %s' % (spare, extra[0], extra[-1]))
    label = 'demo' if a.demo else ((a.blank and a.blank.upper() + '-blank') or a.dept or ('today' if a.today else 'places' if a.locations else 'selected')).lower()
    # The external SSD changes drive letter (E:, D:, F: …); use whichever one holds the Foundry folder.
    root = next((d + r':\_PERSONAL\Foundry' for d in 'EDFGH' if os.path.isdir(d + r':\_PERSONAL\Foundry')), r'C:\_PERSONAL\Foundry')
    out = a.out or os.path.join(root, '26_Rialto_Inventory', 'Stickers', datetime.date.today().isoformat() + '_' + label)
    os.makedirs(os.path.join(out, 'singles'), exist_ok=True)
    imgs = []
    for c in codes:
        dept = LOC_DEPT if c.startswith('LOC-') else depts.get(c.split('-')[0], {'p': c.split('-')[0], 'name': '', 'room': '', 'color': '#616161'})
        im = sticker(c, dept, locs.get(c) if c.startswith('LOC-') else by_code.get(c), layout, org)
        im.save(os.path.join(out, 'singles', c + '.png'), dpi=(DPI, DPI)); imgs.append(im)
    # Unique sheet names: Liene Photo reuses an earlier upload that has the same file name.
    per = LAYOUTS[layout]['cols'] * LAYOUTS[layout]['rows']; stamp = datetime.datetime.now().strftime('%H%M%S')
    for i, sh in enumerate(sheets(imgs, layout), 1):
        part = codes[(i - 1) * per:i * per]
        sh.save(os.path.join(out, 'sheet-%d_%s_to_%s_%s.png' % (i, part[0], part[-1], stamp)), dpi=(DPI, DPI))
    print('%d stickers (%s layout) -> %s' % (len(codes), layout, out))
    print('In Liene Photo: Upload images -> pick sheet-N.png -> Use it -> set W 3.5, H 6.6, X 0.02, Y 0.04 -> Make-it')


if __name__ == '__main__':
    main()
