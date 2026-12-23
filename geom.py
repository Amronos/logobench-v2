import numpy as np, pymunk, pymunk.autogeometry as ag, json
from PIL import Image
from scipy import ndimage
KEYS = 'gemini alibaba meta deepseek mistral xai claude openai'.split()
TARGET_AREA = np.pi * 42**2
N = 160  # mask resolution along long side

def poly_area(p):
    x = np.array([q[0] for q in p]); y = np.array([q[1] for q in p])
    return 0.5 * (np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))

def build(key):
    im = Image.open(f'sprites/{key}.png')
    W, H = im.size
    k = N / max(W, H)
    w, h = max(2, round(W * k)), max(2, round(H * k))
    a = np.array(im.resize((w, h), Image.LANCZOS))[:, :, 3] > 100
    a = ndimage.binary_fill_holes(a)
    lab, n = ndimage.label(a)
    sizes = ndimage.sum(a, lab, range(1, n + 1))
    a = np.isin(lab, [i + 1 for i, s in enumerate(sizes) if s > 0.02 * a.sum()])
    pad = np.pad(a, 1).astype(float)
    def sample(p):
        x, y = int(round(p[0])), int(round(p[1]))
        if 0 <= x < pad.shape[1] and 0 <= y < pad.shape[0]:
            return pad[y, x]
        return 0.0
    lines = ag.march_soft(pymunk.BB(0, 0, pad.shape[1] - 1, pad.shape[0] - 1), pad.shape[1], pad.shape[0], 0.5, sample)
    polys = []
    for line in lines:
        line = ag.simplify_curves(line, 0.6)
        if len(line) < 4: continue
        if line[0] != line[-1]: line = list(line) + [line[0]]
        if poly_area(line) < 0: line = line[::-1]
        for hull in ag.convex_decomposition(line, 0.4):
            if abs(poly_area(hull)) > 0.5:
                polys.append([(q[0] - 1, q[1] - 1) for q in hull])
    # mask pixel coords -> sprite px: / k
    area = sum(abs(poly_area(p)) for p in polys)
    s = np.sqrt(TARGET_AREA / area)  # mask px -> world px
    # centroid
    cx = sum(abs(poly_area(p)) * np.mean([q[0] for q in p]) for p in polys) / area
    cy = sum(abs(poly_area(p)) * np.mean([q[1] for q in p]) for p in polys) / area
    world = [[((q[0] - cx) * s, (q[1] - cy) * s) for q in p] for p in polys]
    # sprite placement: sprite pixel (u,v) -> world: ((u*k - cx)*s, (v*k - cy)*s)
    return dict(key=key, polys=world, scale=k * s, origin=(-cx * s, -cy * s), size=(W, H))

if __name__ == '__main__':
    out = {k: build(k) for k in KEYS}
    json.dump(out, open('shapes.json', 'w'))
    for k, v in out.items(): print(k, len(v['polys']), 'pieces')
