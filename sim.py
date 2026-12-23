import json, math, random, sys
import numpy as np, pymunk

SHAPES = json.load(open('shapes.json'))
KEYS = list(SHAPES)
NAMES = dict(gemini='Gemini', alibaba='Alibaba', meta='Meta', deepseek='DeepSeek', mistral='Mistral', xai='xAI', claude='Claude', openai='OpenAI')
W = 1080
WALL_L, WALL_R = 24, 1056
GRAVITY = 1500
DT = 1 / 240
FPS = 60
START = (250, 130)
TIMEOUT = 40.0
LOGO_FRICTION, COURSE_FRICTION = 0.45, 0.55
LOGO_ELASTIC, COURSE_ELASTIC = 0.3, 0.3

RAMPS = [
    ((WALL_L, 300), (800, 580)),
    ((WALL_R, 700), (280, 980)),
    ((WALL_L, 1720), (390, 1840)),
    ((WALL_R, 1720), (690, 1840)),
    ((WALL_L, 2200), (800, 2480)),
    ((WALL_R, 2600), (280, 2880)),
    ((WALL_L, 3330), (840, 3630)),
]
PEG_R = 40
PEG_ROWS = [1150, 1320, 1490]
PEGS = [(float(x), y) for r, y in enumerate(PEG_ROWS) for x in ((270, 540, 810) if r % 2 == 0 else (405, 675))]
DEFLECTORS = []
PADDLE = dict(pos=(540, 2000), arm=140, omega=2.6)
SEESAW = dict(pos=(540, 3110), half=270, limit=math.radians(24))
FINISH_Y = 3760
FLOOR_Y = 3960
HEIGHT = 4000
SECTIONS = [('Ramps', 0), ('Pegs', 1060), ('Paddle', 1680), ('Ramps', 2150), ('Seesaw', 2950), ('Last ramp', 3250)]
SPLITS = [y for _, y in SECTIONS[1:]] + [FINISH_Y]
RAMP_W = 7


def build_space():
    space = pymunk.Space()
    space.gravity = (0, GRAVITY)
    space.iterations = 25
    sb = space.static_body
    segs = [pymunk.Segment(sb, (WALL_L, -400), (WALL_L, FLOOR_Y), 4), pymunk.Segment(sb, (WALL_R, -400), (WALL_R, FLOOR_Y), 4),
            pymunk.Segment(sb, (WALL_L, FLOOR_Y), (WALL_R, FLOOR_Y), 4)]
    segs += [pymunk.Segment(sb, a, b, RAMP_W) for a, b in RAMPS + DEFLECTORS]
    segs += [pymunk.Circle(sb, PEG_R, p) for p in PEGS]
    for s in segs:
        s.friction, s.elasticity = COURSE_FRICTION, COURSE_ELASTIC
    space.add(*segs)
    paddle = pymunk.Body(body_type=pymunk.Body.KINEMATIC)
    paddle.position = PADDLE['pos']
    paddle.angular_velocity = PADDLE['omega']
    a = PADDLE['arm']
    arms = [pymunk.Segment(paddle, (-a, 0), (a, 0), 7), pymunk.Segment(paddle, (0, -a), (0, a), 7)]
    for s in arms:
        s.friction, s.elasticity = COURSE_FRICTION, COURSE_ELASTIC
    space.add(paddle, *arms)
    h = SEESAW['half']
    seesaw = pymunk.Body(12, pymunk.moment_for_segment(12, (-h, 0), (h, 0), 6))
    seesaw.position = SEESAW['pos']
    plank = pymunk.Segment(seesaw, (-h, 0), (h, 0), 7)
    plank.friction, plank.elasticity = COURSE_FRICTION, 0.1
    space.add(seesaw, plank,
              pymunk.PivotJoint(sb, seesaw, SEESAW['pos']),
              pymunk.RotaryLimitJoint(sb, seesaw, -SEESAW['limit'], SEESAW['limit']))
    return space, paddle, seesaw


def make_logo(key, space):
    body = pymunk.Body()
    shapes = []
    for p in SHAPES[key]['polys']:
        s = pymunk.Poly(body, p, radius=0.5)
        s.density = 1.0
        s.friction, s.elasticity = LOGO_FRICTION, LOGO_ELASTIC
        shapes.append(s)
    space.add(body, *shapes)
    return body


def race_params(seed):
    r = random.Random(seed)
    return dict(dx=r.uniform(-20, 20), angle=r.uniform(0, 2 * math.pi), spin=r.uniform(-1.5, 1.5))


def run(key, seed, record=False):
    space, paddle, seesaw = build_space()
    body = make_logo(key, space)
    p = race_params(seed)
    body.position = (START[0] + p['dx'], START[1])
    body.angle = p['angle']
    body.angular_velocity = p['spin']
    space.reindex_shapes_for_body(body)
    t, steps_per_frame = 0.0, round(1 / (FPS * DT))
    splits, traj = [], []
    prev_y = body.position.y
    finish = None
    step = 0
    while t < TIMEOUT:
        if record and step % steps_per_frame == 0:
            traj.append((body.position.x, body.position.y, body.angle, paddle.angle, seesaw.angle))
        space.step(DT)
        t += DT
        step += 1
        y = body.position.y
        while len(splits) < len(SPLITS) and y >= SPLITS[len(splits)]:
            yl = SPLITS[len(splits)]
            splits.append(t - DT + DT * (yl - prev_y) / max(y - prev_y, 1e-9))
        prev_y = y
        if finish is None and len(splits) == len(SPLITS):
            finish = splits[-1]
            if not record:
                break
        if record and finish is not None and t > finish + 3:
            break
    return dict(key=key, seed=seed, finish=finish, splits=splits, traj=traj if record else None,
                stuck_at=None if finish else (body.position.x, body.position.y))


def batch(seed):
    return [run(k, seed) for k in KEYS]


if __name__ == '__main__':
    from multiprocessing import Pool
    n, out = int(sys.argv[1]), sys.argv[2]
    with Pool() as pool:
        res = pool.map(batch, range(n), chunksize=2)
    json.dump(res, open(out, 'w'))
    for i, k in enumerate(KEYS):
        ts = [r[i]['finish'] for r in res if r[i]['finish'] is not None]
        stuck = [tuple(round(v) for v in r[i]['stuck_at']) for r in res if r[i]['finish'] is None]
        print(f"{k:9s} dnf={n - len(ts):4d} median={np.median(ts) if ts else float('nan'):.2f} min={min(ts) if ts else 0:.2f} max={max(ts) if ts else 0:.2f} stuck={stuck[:4]}")
    wins = {k: 0 for k in KEYS}
    for r in res:
        fin = [(x['finish'], x['key']) for x in r if x['finish'] is not None]
        if fin:
            wins[min(fin)[1]] += 1
    print(wins)
