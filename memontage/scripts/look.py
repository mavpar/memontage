# Memontage. Copyright 2026 mavparadeza. SPDX-License-Identifier: Apache-2.0
"""Per-shot balance plus one shared film look, baked to 3D LUTs. Works in linear light and OkLCh.
The look is an original: creamy highlights, lifted blacks, calm orange, clean pinks."""

import numpy as np, json, csv, os


def lin(x):
    return np.where(x <= 0.04045, x / 12.92, ((np.maximum(x, 0) + 0.055) / 1.055) ** 2.4)


def enc(x):
    x = np.maximum(x, 0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


M1 = np.array(
    [
        [0.4122214708, 0.5363325363, 0.0514459929],
        [0.2119034982, 0.6806995451, 0.1073969566],
        [0.0883024619, 0.2817188376, 0.6299787005],
    ]
)
M2 = np.array(
    [
        [0.2104542553, 0.7936177850, -0.0040720468],
        [1.9779984951, -2.4285922050, 0.4505937099],
        [0.0259040371, 0.7827717662, -0.8086757660],
    ]
)
I1, I2 = np.linalg.inv(M1), np.linalg.inv(M2)


def lch(l):
    q = np.cbrt(np.maximum(l @ M1.T, 0)) @ M2.T
    return q[..., 0], np.hypot(q[..., 1], q[..., 2]), np.degrees(np.arctan2(q[..., 2], q[..., 1])) % 360


def unl(L, C, h):
    r = np.radians(h)
    q = np.stack([L, C * np.cos(r), C * np.sin(r)], -1) @ I2.T
    return (q**3) @ I1.T


def dh(a, b):
    return (a - b + 180) % 360 - 180


def bump(x, c, w, f):
    d = np.abs(dh(x, c))
    return np.clip((w + f - d) / f, 0, 1) ** 2 * (3 - 2 * np.clip((w + f - d) / f, 0, 1))


def ss(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


Yw = np.array([0.2126, 0.7152, 0.0722])
SKIN_H = 47.5
SKIN_C = 0.074  # default skin target: hue is similar for everyone, brightness is not (see skin_luma in brief.json)


def shoulder(x, xm, a=0.60, top=0.99):  # soft roll-off: slope 1 at the knee, brightest input lands just under white
    if xm <= top:
        return x
    r = (xm - a) / (top - a)
    lo, hi = 1e-6, 60.0
    for _ in range(60):
        k = (lo + hi) / 2
        if k / (1 - np.exp(-k)) < r:
            lo = k
        else:
            hi = k
    t = (x - a) / (xm - a)
    return np.where(x <= a, x, a + (top - a) * (1 - np.exp(-k * np.maximum(t, 0))) / (1 - np.exp(-k)))


def balance(rgb, p):
    l = lin(rgb)
    Y = (l @ Yw)[..., None]
    g = np.array(p['wb'])
    g = g / (g @ Yw)
    k = 1 - 0.45 * ss(enc(Y), 0.70, 1.0)  # hold back the correction in whites so they stay creamy, not yellow
    l = l * (1 + (g - 1) * k)
    return l * p['exp']


def film(l, p):
    # exposure headroom: compress luminance only, keep colour ratio, then blend with per-channel for film-like highlights
    xm = float(enc(np.array(p['exp'])))
    v = enc(l)
    Yv = enc((l @ Yw))[..., None]
    s = shoulder(Yv, xm) / np.maximum(Yv, 1e-5)
    a = lin(np.maximum(v * s, 0))
    b = lin(shoulder(v, xm * 1.05))
    w = ss(Yv, 0.55, 1.05)
    l = a * (1 - w) + b * w
    L, C, h = lch(l)
    # 1 skin: pull only skin-like colour to a natural hue, white cloth and bright objects sit outside this window
    if p.get('skin'):
        h0, c0 = p['skin']
        m = (
            bump(h, h0, p.get('w', 15), 13)
            * ss(C, 0.012, 0.032)
            * (1 - ss(C, p.get('c1', max(0.095, c0 * 1.25)), p.get('c2', max(0.135, c0 * 1.6))))
            * ss(L, 0.18, 0.32)
        )
        h = h + m * np.clip(p.get('ks', 0.85) * dh(p.get('th', SKIN_H), h0), -34, 34)
        C = C * (1 + m * 0.85 * (np.clip(p.get('tc', SKIN_C) / max(c0, 0.02), 0.62, 1.5) - 1))
    # 2 overall colour density, gentle on what is already strong
    C = C * (1 + (p['sat'] - 1) * (1 - ss(C, 0.12, 0.24)) * (1 - (m if p.get('skin') else 0)))
    om = bump(h, 58, 20, 16) * ss(C, 0.07, 0.12)
    C = C * (1 - 0.30 * om)
    h = h - 4 * om  # no orange cast: calm wood, brass and warm bulbs
    # 3 print film hues: greens softer and warmer, blues a touch toward cyan, pinks kept clean
    gm = bump(h, 140, 32, 28)
    h = h - gm * 13
    C = C * (1 - 0.24 * gm)
    bm = bump(h, 262, 30, 25)
    h = h - bm * 8
    C = C * (1 - 0.10 * bm)
    # 4 saturation ceiling with a soft knee, so strong colours never clip
    kn = 0.185
    C = np.where(C > kn, kn + 0.075 * np.tanh((C - kn) / 0.075), C)
    # 5 tone: lifted airy black, open mids, soft shoulder
    y = np.clip(L, 0, 1.2)
    y = y - 0.022 * np.sin(2 * np.pi * np.clip(y, 0, 1))
    y = y + 0.040 * np.sin(np.pi * np.clip((y - 0.18) / 0.82, 0, 1)) * (1 - 0.35 * y)
    y = 0.135 + (0.972 - 0.135) * np.clip(y, 0, 1) ** 1.06
    if p.get('fill'):
        y = y + p['fill'] * np.sin(np.pi * np.clip((L - 0.14) / 0.62, 0, 1))  # soft fill light for backlit faces
    C = C * (0.55 + 0.45 * ss(L, 0.10, 0.40)) * (1 - 0.45 * ss(y, 0.90, 0.975))
    o = unl(y, C, h)
    # 6 cream in the highlights, a breath of warmth lower down
    q = enc(o)
    Yq = (q @ Yw)[..., None]
    q = (
        q
        + ss(Yq, 0.45, 0.95) * np.array([0.006, 0.002, -0.022])
        + (1 - ss(Yq, 0, 0.35)) * np.array([0.004, 0.0, 0.004])
    )
    return np.clip(q, 0, 1)


def params(st, luma=0.535, hue=SKIN_H, chroma=SKIN_C, sat=1.1, even=0.8):
    """st: skin [r,g,b] 0..255 (or None) and lum [p2,p50,p98,mean] 0..255 of one shot"""
    med, mean = st['lum'][1] / 255, max(st['lum'][3] / 255, 0.02)
    if st.get('skin'):
        l = lin(np.array(st['skin']) / 255)
        RG, BG = l[0] / l[1], l[2] / l[1]
        gb = np.clip((0.70 / BG) ** 0.42, 0.68, 1.05)
        gr = np.clip((2.0 / RG) ** 0.55, 0.72, 1.0) if RG > 2.0 else np.clip((1.75 / RG) ** 0.18, 0.96, 1.04)
        wb = np.array([gr, 1.0, gb])
        Ys = float(enc(np.array((l * wb / (wb @ Yw)) @ Yw)))
        e = (lin(np.array(luma)) / lin(np.array(Ys))) ** even
        if st.get('own'):
            cap = (lin(np.array(luma + 0.01)) / lin(np.array(max(mean, 0.12)))) ** 0.85
            e = min(e, cap)
        else:
            e = (
                lin(np.array(0.44)) / lin(np.array(max(0.5 * med + 0.5 * mean, 0.03)))
            ) ** 0.7  # no face in this shot: expose from the frame
        p = dict(
            wb=[round(float(gr), 3), 1.0, round(float(gb), 3)],
            exp=round(float(np.clip(e, 0.80, 2.6)), 3),
            sat=sat,
            th=hue,
            tc=chroma,
        )
        L, C, h = lch(balance((np.array(st['skin']) / 255)[None], p))
        p['skin'] = [round(float(h[0]), 1), round(float(C[0]), 4)]
        return p
    e = (lin(np.array(0.44)) / lin(np.array(max(0.5 * med + 0.5 * mean, 0.03)))) ** 0.7
    return dict(wb=[1.0, 1.0, 0.95], exp=round(float(np.clip(e, 0.85, 2.2)), 3), sat=sat)


# ---------- second colour engine, for projects made with v2.4 or later ----------
# A face is never made lighter than it was filmed. Skin colour is only touched when a face was really found in the shot.
LOOKS = {
    'clean': dict(warmth=0.0, fade=0.0, shadows=0.0, color=0.0),
    'warm': dict(warmth=0.7, fade=0.15, shadows=0.35, color=0.15),
    'soft fade': dict(warmth=0.2, fade=0.8, shadows=-0.2, color=-0.1),
}


def windows(L, C, h, p):
    """how much each colour looks like this shot's own faces: a tight window for colour, a wider one for holding brightness"""
    h0, c0, l0 = p['skin']
    w = p.get('w', 9)
    m = (
        bump(h, h0, w, 8)
        * ss(C, c0 * 0.45, c0 * 0.7)
        * (1 - ss(C, c0 * 1.35, c0 * 1.35 + 0.03))
        * ss(L, l0 - 0.32, l0 - 0.18)
        * (1 - ss(L, l0 + 0.2, l0 + 0.32))
    )
    return m, bump(h, h0, w + 12, 16) * ss(C, min(0.008, c0 * 0.3), min(0.022, c0 * 0.7)) * (
        1 - ss(C, c0 * 2 + 0.03, c0 * 2 + 0.09)
    ) * ss(L, l0 * 0.45, l0 * 0.8)


def film2(rgb, p):
    f = {**LOOKS['clean'], **(p.get('f') or {})}
    L0 = lch(lin(rgb))[0]
    l = balance(rgb, p)
    xm = max(1.0, float(enc(np.array(p['exp']))))
    v = enc(l)
    Yv = enc((l @ Yw))[..., None]
    s = shoulder(Yv, xm) / np.maximum(Yv, 1e-5)
    a = lin(np.maximum(v * s, 0))
    b = lin(shoulder(v, xm * 1.05))
    w = ss(Yv, 0.55, 1.05)
    L, C, h = lch(a * (1 - w) + b * w)
    m = hold = 0.0
    if p.get('skin'):
        m, hold = windows(L, C, h, p)
        if not p.get('own'):
            m = 0.0
        h = h + m * np.clip(0.6 * dh(p.get('th', SKIN_H), p['skin'][0]), -12, 12)
        C = C * (1 + m * 0.6 * (np.clip(p.get('tc', SKIN_C) / max(p['skin'][1], 0.02), 0.75, 1.3) - 1))
    C = C * (1 + (p['sat'] - 1) * (1 - ss(C, 0.12, 0.24)) * (1 - m)) * (1 + 0.5 * f['color'] * (1 - 0.6 * m))
    C = C * (1 - 0.10 * bump(h, 58, 20, 16) * ss(C, 0.07, 0.12) * (1 - m))
    g = bump(h, 140, 32, 28)
    h = h - 4 * g
    C = C * (1 - 0.10 * g)
    C = np.where(C > 0.185, 0.185 + 0.075 * np.tanh((C - 0.185) / 0.075), C)
    x = np.clip(L, 0, 1.05)
    x = (
        x
        - (0.12 + 0.5 * f['shadows']) * x * np.maximum(1 - x, 0) ** 2
        + 0.05 * np.clip(x - 0.35, 0, 1) * np.maximum(1 - x, 0)
    )
    lo = 0.03 + 0.17 * max(f['fade'], 0)
    lo = min(lo, max(0.03, 0.5 * p['skin'][2])) if p.get('skin') else lo
    y = lo + (0.982 - 0.045 * max(f['fade'], 0) - lo) * np.clip(x, 0, 1)
    if not p.get('lighten'):
        y = (
            y * (1 - hold) + np.minimum(y, np.maximum(L0 - 0.011 - 0.012 * ss(L0, 0.62, 0.82), 0)) * hold
        )  # the glow adds a little light later, so leave room for it
    C = C * (0.6 + 0.4 * ss(L, 0.08, 0.35)) * (1 - 0.45 * ss(y, 0.92, 0.985))
    r = np.radians(h)
    k = f['warmth'] * (0.35 + 0.65 * ss(y, 0.35, 0.9)) * (1 - 0.65 * m)
    A = C * np.cos(r) + 0.006 * k
    B = C * np.sin(r) + 0.030 * k
    q = enc(unl(y, np.hypot(A, B), np.degrees(np.arctan2(B, A)) % 360))
    return np.clip(q, 0, 1)


def params2(st, sat=1.05, luma=0.535, hue=SKIN_H, chroma=SKIN_C, even=0.8, lighten=False):
    """st: skin [r,g,b] or None, lum [p2,p50,p98,mean], own (a face was found in this shot), people (someone is tagged or seen in this clip), spread (hue width of the faces)"""
    if st.get('skin') is not None:
        st = dict(st, skin=[float(x) for x in st['skin']])
    old = params(
        dict(st, skin=st['skin'] if st.get('own') or not st.get('maybe') else None), luma, hue, chroma, sat, even
    )
    p = dict(v=2, wb=old['wb'], exp=old['exp'], sat=sat, th=hue, tc=chroma)
    if lighten:
        p['lighten'] = 1
    elif st.get('own') or st.get('people'):
        p['exp'] = 1.0
    else:
        p['exp'] = round(min(max(old['exp'], 0.96), 1.35), 3)  # nobody here: a dark place may be opened up a little
    if st.get('skin'):
        L, C, h = lch(balance((np.array(st['skin']) / 255)[None], p))
        p['skin'] = [round(float(h[0]), 1), round(float(C[0]), 4), round(float(L[0]), 3)]
        p['own'] = bool(st.get('own'))
        p['w'] = round(float(np.clip(st.get('spread') or 9, 6, 13)), 1)
    return p


def grade(rgb, p):
    return film2(rgb, p) if p.get('v') == 2 else film(balance(rgb, p), p)


N = 33


def cube(p, path):
    g = np.linspace(0, 1, N)
    B, G, R = np.meshgrid(g, g, g, indexing='ij')
    o = grade(np.stack([R, G, B], -1).reshape(-1, 3), p)
    with open(path, 'w') as f:
        f.write(f'TITLE "{os.path.basename(path)[:-5]}"\nLUT_3D_SIZE {N}\n')
        np.savetxt(f, o, fmt='%.5f')
    return o.reshape(N, N, N, 3)


def apply(img, p):
    return (grade(img[..., ::-1].reshape(-1, 3) / 255.0, p).reshape(img.shape)[..., ::-1] * 255 + 0.5).astype(np.uint8)
