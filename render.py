import json, math, subprocess, sys
import numpy as np, skia
import sim

W, H, FPS = 1080, 1350, 60
HEADER_H, FOOTER_H = 150, 110
VIEW_Y0, VIEW_H = HEADER_H, H - HEADER_H - FOOTER_H
FONT_DIR = 'fonts/'
TF = {w: skia.Typeface.MakeFromFile(FONT_DIR + f'Inter-{w}.ttf') for w in ('Regular', 'Medium', 'SemiBold', 'Bold')}


def C(hexs, a=255):
    hexs = hexs.lstrip('#')
    return skia.ColorSetARGB(a, int(hexs[0:2], 16), int(hexs[2:4], 16), int(hexs[4:6], 16))


BG, GRID, INK, MUTED, ACCENT = '#EEF2F7', '#DCE3EC', '#1E2433', '#6B7280', '#E5533D'
COLORS = dict(gemini='#4C8DF6', alibaba='#FF6A00', meta='#0866FF', deepseek='#4D6BFE', mistral='#FA500F', xai='#6B7280', claude='#D97757', openai='#111418')
KEYS, NAMES = sim.KEYS, sim.NAMES
SAMPLING = skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear)
SPRITES = {k: skia.Image.open(f'sprites/{k}.png').makeRasterImage().withDefaultMipmaps() for k in KEYS}


def paint(color, a=255, stroke=None, cap=None):
    p = skia.Paint(AntiAlias=True, Color=C(color, a) if isinstance(color, str) else color)
    if stroke:
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(stroke)
        p.setStrokeCap(cap or skia.Paint.kRound_Cap)
    return p


def text(c, s, x, y, size, color=INK, weight='Regular', align='left', a=255):
    f = skia.Font(TF[weight], size)
    f.setSubpixel(True)
    w = f.measureText(s)
    if align == 'center':
        x -= w / 2
    elif align == 'right':
        x -= w
    c.drawString(s, x, y, f, paint(color, a))
    return w


def draw_logo_world(c, key, x, y, ang, alpha=1.0):
    S = sim.SHAPES[key]
    c.save()
    c.translate(x, y)
    c.rotate(math.degrees(ang))
    c.translate(*S['origin'])
    c.scale(S['scale'], S['scale'])
    p = skia.Paint(AntiAlias=True)
    p.setAlphaf(alpha)
    c.drawImage(SPRITES[key], 0, 0, SAMPLING, p)
    c.restore()


def draw_logo_box(c, key, cx, cy, box, alpha=1.0):
    img = SPRITES[key]
    s = box / max(img.width(), img.height())
    w, h = img.width() * s, img.height() * s
    p = skia.Paint(AntiAlias=True)
    p.setAlphaf(alpha)
    c.drawImageRect(img, skia.Rect.MakeXYWH(cx - w / 2, cy - h / 2, w, h), SAMPLING, p)


def ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def ease_out(t):
    t = min(max(t, 0.0), 1.0)
    return 1 - (1 - t) ** 3


# ---------------------------------------------------------------- race

class Race:
    INTRO = 2.6

    def __init__(self, seed):
        self.runs = {k: sim.run(k, seed, record=True) for k in KEYS}
        self.finish = {k: self.runs[k]['finish'] for k in KEYS}
        self.t_end = max(self.finish.values())
        self.duration = self.INTRO + self.t_end + 2.2
        n = int(self.duration * FPS) + 1
        self.cam = np.zeros(n)
        cam = -40.0
        for i in range(n):
            st = max(0.0, i / FPS - self.INTRO)
            ys = [self.state(k, st)[1] for k in KEYS if self.finish[k] > st]
            target = (np.median(ys) if ys else sim.FINISH_Y) - VIEW_H * 0.45
            target = min(max(target, -40), sim.HEIGHT - VIEW_H + 20)
            if i / FPS > self.INTRO:
                cam += (target - cam) * (1 - math.exp(-3.2 / FPS))
            self.cam[i] = cam
        self.slot = {k: float(i) for i, k in enumerate(KEYS)}
        self.last_frame = -1

    def state(self, k, st):
        tr = self.runs[k]['traj']
        f = st * FPS
        i = min(int(f), len(tr) - 1)
        j = min(i + 1, len(tr) - 1)
        a = f - int(f) if i < len(tr) - 1 else 0
        return tuple(tr[i][q] * (1 - a) + tr[j][q] * a for q in range(5))

    def order(self, st):
        def keyf(k):
            if self.finish[k] <= st:
                return (0, self.finish[k])
            return (1, -self.state(k, st)[1])
        return sorted(KEYS, key=keyf)

    def draw_course(self, c, cam, st):
        c.save()
        c.clipRect(skia.Rect.MakeXYWH(0, VIEW_Y0, W, VIEW_H))
        c.drawRect(skia.Rect.MakeXYWH(0, VIEW_Y0, W, VIEW_H), paint(BG))
        c.translate(0, VIEW_Y0 - cam)
        gp = paint(GRID, stroke=1.5)
        g0 = int(cam // 60) * 60
        for y in range(g0, int(cam + VIEW_H) + 60, 60):
            c.drawLine(0, y, W, y, gp)
        for x in range(sim.WALL_L, W, 60):
            c.drawLine(x, cam, x, cam + VIEW_H, gp)
        for name, y0 in sim.SECTIONS[1:]:
            text(c, name.upper(), sim.WALL_L + 18, y0 + 30, 20, MUTED, 'SemiBold', a=150)
        # finish line
        sq = 30
        for i in range(int((sim.WALL_R - sim.WALL_L) / sq) + 1):
            for r in range(2):
                if (i + r) % 2 == 0:
                    c.drawRect(skia.Rect.MakeXYWH(sim.WALL_L + i * sq, sim.FINISH_Y - sq + r * sq, sq, sq), paint(INK))
        text(c, 'FINISH', W / 2, sim.FINISH_Y + 80, 30, INK, 'Bold', 'center', 120)
        c.drawRect(skia.Rect.MakeLTRB(0, sim.FLOOR_Y, W, sim.FLOOR_Y + 400), paint(INK))
        rp = paint(INK, stroke=sim.RAMP_W * 2)
        for a, b in sim.RAMPS + sim.DEFLECTORS:
            c.drawLine(*a, *b, rp)
        for p in sim.PEGS:
            c.drawCircle(*p, sim.PEG_R, paint(INK))
            c.drawCircle(p[0] - sim.PEG_R * 0.3, p[1] - sim.PEG_R * 0.3, sim.PEG_R * 0.25, paint('#FFFFFF', 40))
        # paddle (kinematic, identical for every run)
        pa = self.state(KEYS[0], st)[3]
        px, py = sim.PADDLE['pos']
        arm = sim.PADDLE['arm']
        pp = paint(ACCENT, stroke=14)
        for q in (0, math.pi / 2):
            dx, dy = math.cos(pa + q) * arm, math.sin(pa + q) * arm
            c.drawLine(px - dx, py - dy, px + dx, py + dy, pp)
        c.drawCircle(px, py, 10, paint(INK))
        # seesaw: each run has its own plank, drawn as ghosts
        sx, sy = sim.SEESAW['pos']
        h = sim.SEESAW['half']
        tri = skia.Path()
        tri.addPoly([skia.Point(sx, sy), skia.Point(sx - 48, sy + 80), skia.Point(sx + 48, sy + 80)], True)
        c.drawPath(tri, paint('#9AA3B2'))
        for k in KEYS:
            sa = self.state(k, st)[4]
            dx, dy = math.cos(sa) * h, math.sin(sa) * h
            c.drawLine(sx - dx, sy - dy, sx + dx, sy + dy, paint(ACCENT, 70, stroke=14))
        c.drawCircle(sx, sy, 9, paint(INK))
        c.restore()
        # side walls
        c.drawRect(skia.Rect.MakeXYWH(0, VIEW_Y0, sim.WALL_L, VIEW_H), paint(INK))
        c.drawRect(skia.Rect.MakeXYWH(sim.WALL_R, VIEW_Y0, W - sim.WALL_R, VIEW_H), paint(INK))

    def draw_logos(self, c, cam, st, intro):
        c.save()
        c.clipRect(skia.Rect.MakeXYWH(0, VIEW_Y0, W, VIEW_H))
        c.translate(0, VIEW_Y0 - cam)
        order = self.order(st)
        for k in reversed(order):
            x, y, ang, _, _ = self.state(k, st)
            draw_logo_world(c, k, x, y, ang, 0.45 if intro else 0.92)
        c.restore()
        # edge markers for logos outside the view
        for k in order:
            x, y, *_ = self.state(k, st)
            if y < cam - 30 or y > cam + VIEW_H + 30:
                top = y < cam
                my = VIEW_Y0 + 34 if top else VIEW_Y0 + VIEW_H - 34
                c.drawCircle(x, my, 27, paint('#FFFFFF', 235))
                c.drawCircle(x, my, 27, paint(INK, 60, stroke=2))
                draw_logo_box(c, k, x, my, 34)
                ay = my - 36 if top else my + 36
                tri = skia.Path()
                d = -1 if top else 1
                tri.addPoly([skia.Point(x - 8, ay), skia.Point(x + 8, ay), skia.Point(x, ay + 9 * d)], True)
                c.drawPath(tri, paint(INK, 160))

    def draw_header(self, c, st, dt):
        c.drawRect(skia.Rect.MakeXYWH(0, 0, W, HEADER_H), paint('#FFFFFF'))
        c.drawLine(0, HEADER_H, W, HEADER_H, paint('#D5DBE4', stroke=2))
        order = self.order(st)
        for i, k in enumerate(order):
            self.slot[k] += (i - self.slot[k]) * (1 - math.exp(-13 * dt))
        cw = W / 8
        for i in range(8):
            text(c, str(i + 1), cw * i + 22, 32, 22, MUTED, 'SemiBold')
        for k in KEYS:
            cx = cw * self.slot[k] + cw / 2
            done = self.finish[k] <= st
            draw_logo_box(c, k, cx, 72, 58)
            if done:
                rank = order.index(k)
                col = ACCENT if rank == 0 else INK
                text(c, f'{self.finish[k]:.2f} s', cx, 132, 22, col, 'SemiBold', 'center')

    def draw_footer(self, c, st, cam):
        y0 = H - FOOTER_H
        c.drawRect(skia.Rect.MakeXYWH(0, y0, W, FOOTER_H), paint('#FFFFFF'))
        c.drawLine(0, y0, W, y0, paint('#D5DBE4', stroke=2))
        text(c, 'LogoBench', 36, y0 + 66, 42, INK, 'Bold')
        mid = cam + VIEW_H * 0.45
        sec = [n for n, y in sim.SECTIONS if y <= mid + 40][-1]
        if st <= 0:
            sec = 'Start'
        elif st >= self.t_end:
            sec = 'Finished'
        text(c, sec, W / 2 + 40, y0 + 64, 32, MUTED, 'Medium', 'center')
        text(c, f'{min(st, self.t_end):.1f} s', W - 36, y0 + 66, 42, INK, 'Bold', 'right')

    def draw_intro(self, c, vt, cam):
        a = ease(min(vt / 0.3, (self.INTRO - vt) / 0.35))
        if a <= 0:
            return
        x0, y0 = sim.START[0], sim.START[1] - cam + VIEW_Y0
        c.drawCircle(x0, y0, 70, paint(ACCENT, int(255 * a), stroke=4))
        lines = ['All 8 logos drop from this exact spot,', 'one at a time, with the same spin.', 'Equal area, so equal mass. No collisions.']
        bx, by = 400, y0 - 60
        r = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(bx, by, 610, 150), 18, 18)
        c.drawRRect(r, paint('#FFFFFF', int(240 * a)))
        c.drawRRect(r, paint(INK, int(40 * a), stroke=2))
        for i, s in enumerate(lines):
            text(c, s, bx + 26, by + 46 + i * 40, 27, INK if i < 2 else MUTED, 'SemiBold' if i < 2 else 'Medium', a=int(255 * a))
        c.drawLine(bx, by + 60, x0 + 74, y0 - 4, paint(ACCENT, int(255 * a), stroke=3))

    def frame(self, c, vt):
        i = min(int(round(vt * FPS)), len(self.cam) - 1)
        cam = self.cam[i]
        st = max(0.0, vt - self.INTRO)
        intro = vt < self.INTRO
        c.clear(C(BG))
        self.draw_course(c, cam, st)
        self.draw_logos(c, cam, st, intro)
        self.draw_header(c, st, 1 / FPS)
        self.draw_footer(c, st, cam)
        if intro:
            self.draw_intro(c, vt, cam)


# ---------------------------------------------------------------- stats

class Stats:
    def __init__(self, path):
        res = json.load(open(path))
        self.n = len(res)
        self.times = {k: [r[i]['finish'] for r in res] for i, k in enumerate(KEYS)}
        self.splits = {k: [r[i]['splits'] for r in res] for i, k in enumerate(KEYS)}
        self.wins = {k: 0 for k in KEYS}
        for r in res:
            fin = [(x['finish'], x['key']) for x in r if x['finish'] is not None]
            self.wins[min(fin)[1]] += 1
        self.median = {k: float(np.median([t for t in self.times[k] if t is not None])) for k in KEYS}
        self.dnf = {k: sum(t is None for t in self.times[k]) for k in KEYS}
        self.by_median = sorted(KEYS, key=lambda k: self.median[k])
        self.by_wins = sorted(KEYS, key=lambda k: -self.wins[k])
        groups = [('Top ramps', [0]), ('Pegs + paddle', [1, 2]), ('Middle ramps', [3]), ('Seesaw + last ramp', [4, 5])]
        self.sec_names = [n for n, _ in groups]
        self.sec = {}
        for k in KEYS:
            rows = np.array([np.diff([0.0] + s) for s in self.splits[k] if len(s) == len(sim.SPLITS)])
            self.sec[k] = [float(np.median(rows[:, idx].sum(1))) for _, idx in groups]


def card_base(c, title, subtitle, a=1.0):
    c.clear(C('#F7F9FC'))
    text(c, 'LogoBench', 56, 110, 56, INK, 'Bold')
    text(c, title, 56, 166, 32, INK, 'SemiBold')
    if subtitle:
        for i, s in enumerate(subtitle):
            text(c, s, 56, 210 + i * 34, 25, MUTED, 'Medium')


def kde(xs, grid, bw=0.22):
    xs = np.asarray(xs)
    if len(xs) == 0:
        return np.zeros_like(grid)
    d = (grid[:, None] - xs[None, :]) / bw
    return np.exp(-0.5 * d * d).sum(1)


def card_ridge(c, S, t, dur):
    card_base(c, f'Finish times in {S.n:,} races',
              ['Every race uses a new random drop angle and spin,', 'shared by all 8 logos. Line = median.'])
    n = int(S.n * ease_out(t / (dur * 0.55)))
    allt = [x for k in KEYS for x in S.times[k] if x is not None]
    lo, hi = math.floor(np.percentile(allt, 0.5)), math.ceil(np.percentile(allt, 99.5))
    grid = np.linspace(lo, hi, 300)
    x0, x1 = 250, W - 60
    top, rowh = 330, 106
    peak = max(kde([x for x in S.times[k] if x is not None], grid).max() for k in KEYS) / 0.75
    X = lambda v: x0 + (v - lo) / (hi - lo) * (x1 - x0)
    for i, k in enumerate(S.by_median):
        base = top + (i + 1) * rowh
        xs = [x for x in S.times[k][:n] if x is not None]
        dens = kde(xs, grid) / peak * rowh * 1.5
        path = skia.Path()
        path.moveTo(X(grid[0]), base)
        for g, d in zip(grid, dens):
            path.lineTo(X(g), base - d)
        path.lineTo(X(grid[-1]), base)
        path.close()
        c.drawPath(path, paint(COLORS[k], 200))
        c.drawPath(path, paint('#FFFFFF', 255, stroke=2))
        c.drawLine(x0, base, x1, base, paint('#C9D1DC', stroke=1.5))
        draw_logo_box(c, k, 92, base - 28, 52)
        if xs:
            med = float(np.median(xs))
            c.drawLine(X(med), base, X(med), base - rowh * 0.95, paint(INK, 200, stroke=3, cap=skia.Paint.kButt_Cap))
            text(c, f'{med:.1f} s', 150, base - 18, 28, INK, 'SemiBold')
    axis_y = top + 8 * rowh + 46
    for v in range(lo, hi + 1, 2):
        text(c, f'{v} s', X(v), axis_y, 22, MUTED, 'Medium', 'center')
    text(c, f'{n:,} / {S.n:,} races', W - 60, 300, 26, ACCENT, 'SemiBold', 'right')


def card_sections(c, S, t, dur):
    card_base(c, 'Where the time goes', ['Median seconds spent on each part of the course.', 'Green = fastest logo on that part, red = slowest.'])
    order = S.by_median
    cols = S.sec_names
    x0, y0 = 170, 360
    cw, ch = (W - 60 - x0) / len(cols), 96
    for j, name in enumerate(cols):
        text(c, name, x0 + cw * j + cw / 2, y0 - 22, 23, MUTED, 'SemiBold', 'center')
    for j in range(len(cols)):
        vals = np.array([S.sec[k][j] for k in order])
        lo, hi = vals.min(), vals.max()
        strength = min(1.0, (hi - lo) / 0.6)
        a = ease((t - 0.3 - j * 0.35) / 0.5)
        for i, k in enumerate(order):
            v = S.sec[k][j]
            z = 0 if hi - lo < 1e-6 else (v - lo) / (hi - lo)
            g, r = np.array([46, 160, 103]), np.array([229, 83, 61])
            col = (g * (1 - z) + r * z).astype(int)
            cell = skia.Rect.MakeXYWH(x0 + cw * j + 4, y0 + ch * i + 4, cw - 8, ch - 8)
            c.drawRoundRect(cell, 10, 10, skia.Paint(AntiAlias=True, Color=skia.ColorSetARGB(int(255 * a * (0.12 + 0.75 * strength * abs(z - 0.5) * 2)), *col)))
            text(c, f'{v:.1f} s', cell.centerX(), cell.centerY() + 10, 28, INK, 'SemiBold', 'center', int(255 * a))
    for i, k in enumerate(order):
        draw_logo_box(c, k, 90, y0 + ch * i + ch / 2, 54)
    text(c, 'Columns are separate medians, so rows don\u2019t sum to finish time.', 56, y0 + ch * 8 + 56, 22, MUTED, 'Medium')


def card_wins(c, S, t, dur):
    card_base(c, f'Wins in {S.n:,} races', ['A win = fastest finish time in that race.', 'Bars show 95% range from chance alone.'])
    order = S.by_wins
    x0, x1, y0, rh = 300, W - 250, 330, 110
    mx = max(S.wins.values()) * 1.15
    text(c, 'Median time', W - 60, y0 - 6, 22, MUTED, 'SemiBold', 'right')
    for i, k in enumerate(order):
        cy = y0 + rh * i + rh / 2 + 10
        a = ease_out((t - 0.2 - i * 0.12) / 1.1)
        w = S.wins[k]
        p = w / S.n
        ci = 1.96 * math.sqrt(S.n * p * (1 - p))
        X = lambda v: x0 + v / mx * (x1 - x0)
        c.drawRoundRect(skia.Rect.MakeLTRB(x0, cy - 30, X(w * a), cy + 30), 8, 8, paint(COLORS[k]))
        draw_logo_box(c, k, 70, cy, 50)
        text(c, NAMES[k], 112, cy + 10, 28, INK, 'SemiBold')
        if a > 0.95:
            ep = paint(INK, 200, stroke=3, cap=skia.Paint.kButt_Cap)
            c.drawLine(X(w - ci), cy, X(w + ci), cy, ep)
            c.drawLine(X(w - ci), cy - 12, X(w - ci), cy + 12, ep)
            c.drawLine(X(w + ci), cy - 12, X(w + ci), cy + 12, ep)
        text(c, f'{round(w * a)}', X(max(w * a, w + ci * (a > 0.95))) + 14, cy + 11, 32, INK, 'Bold')
        text(c, f'{S.median[k]:.1f} s', W - 60, cy + 10, 28, MUTED, 'SemiBold', 'right')
        if S.dnf[k]:
            text(c, f'{S.dnf[k]} DNF', W - 60, cy + 38, 18, ACCENT, 'SemiBold', 'right')
    winner = order[0]
    rnd = S.by_median.index('openai') + 1
    foot = f'{NAMES[winner]} wins. OpenAI, the roundest logo, wins {S.wins["openai"]} races.'
    a = ease((t - 2.2) / 0.6)
    text(c, foot, 56, H - 70, 27, INK, 'SemiBold', a=int(255 * a))


# ---------------------------------------------------------------- main

def main():
    seed, out = int(sys.argv[1]), sys.argv[2]
    preview = sys.argv[3:] and sys.argv[3]
    S = Stats('results.json')
    race = Race(seed)
    segs = [(race.duration, lambda c, t, d: race.frame(c, t)),
            (7.5, lambda c, t, d: card_ridge(c, S, t, d)),
            (6.5, lambda c, t, d: card_sections(c, S, t, d)),
            (7.5, lambda c, t, d: card_wins(c, S, t, d))]
    total = sum(d for d, _ in segs)
    print('total', total, 'race', race.duration, {k: round(v, 2) for k, v in race.finish.items()}, file=sys.stderr)
    surf = skia.Surface(W, H)
    c = surf.getCanvas()
    if preview:
        for ts in preview.split(','):
            vt = float(ts)
            acc = 0
            for d, f in segs:
                if vt < acc + d:
                    if f is segs[0][1]:
                        for q in range(int(vt * FPS)):
                            race.draw_header(c, q / FPS - race.INTRO, 1 / FPS)
                    f(c, vt - acc, d)
                    break
                acc += d
            surf.makeImageSnapshot().save(f'preview_{ts}.png')
        return
    ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                           '-c:v', 'libx264', '-preset', 'slow', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    fade = 0.35
    for d_i, (d, f) in enumerate(segs):
        for q in range(int(round(d * FPS))):
            t = q / FPS
            f(c, t, d)
            a = 0.0
            if d_i > 0 and t < fade:
                a = 1 - t / fade
            if d_i < len(segs) - 1 and t > d - fade:
                a = (t - (d - fade)) / fade
            if a > 0:
                c.drawRect(skia.Rect.MakeWH(W, H), paint('#F7F9FC', int(255 * ease(a))))
            ff.stdin.write(surf.makeImageSnapshot().tobytes())
    ff.stdin.close()
    ff.wait()


if __name__ == '__main__':
    main()
