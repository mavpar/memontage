# Memontage. Copyright 2026 mavparadeza. SPDX-License-Identifier: Apache-2.0
"""The film's sound: smooth clip sound under and across the cuts, music underneath, and three checks. Originals are only read.
Every clip sound starts before its cut and fades slowly after it, so nothing stops at a cut. hl.py fills in H."""

import os, csv, json, subprocess, hashlib, numpy as np

H = None
SR = 48000
VSR = 16000
ease = lambda u: np.sin(np.clip(u, 0, 1) * np.pi / 2) ** 2  # two of these crossing add up to exactly 1
db = lambda x: 20 * np.log10(np.maximum(x, 1e-7))
KEEP = 0.3  # the fade begins this long before the cut
SLOW = 2.0  # when a clip runs out early, the fade starts earlier instead of getting shorter than this


def num(v, d):
    v = str(v or '').strip()
    return max(0.0, H.ts(v)) if v else d


def plan(P, R):
    """one entry for each shot with clip sound; times are seconds from that shot's cut"""
    s = P.snd
    Q = []
    tot = R[-1]['t0'] + R[-1]['d']
    for i, r in enumerate(R):
        if not (r.get('sound_db') and r['m'].get('audio')):
            continue
        room = float(r['m'].get('adur') or r['m']['dur']) - r['tin'] - 0.05
        q = dict(
            r=r,
            i=i,
            id=r['id'],
            t0=r['t0'],
            d=r['d'],
            src=r['source'],
            tin=r['tin'],
            room=room,
            cross_in=0,
            cross_out=0,
            cap=1e9,
        )
        q['lead'] = min(num(r.get('sound_lead'), s['lead']), r['tin'], r['t0'])
        q['tail'] = num(r.get('sound_tail'), s['tail'])
        Q.append(q)
    for q in Q:
        shape(q)
    for a, q in enumerate(Q):  # the same recording must never be heard twice at once
        for p in Q[:a]:
            if (
                p['src'] != q['src']
                or p['t0'] + p['end'] <= q['t0'] - q['lead']
                or p['tin'] + p['end'] <= q['tin'] - q['lead']
                or p['tin'] - p['lead'] >= q['tin'] + q['end']
            ):
                continue
            x = min(0.5, q['tin'], p['room'] - p['d'], p['d'] / 2, q['d'] / 2)
            if q['i'] == p['i'] + 1 and x >= 0.15:
                go = (
                    p['tin'] + q['t0'] - p['t0']
                )  # one crossfade across the cut; if the clip simply runs on, line it up to the sample
                if abs(go - q['tin']) < 0.06:
                    q['tin'] = go
                p['cross_out'] = q['cross_in'] = x
                q['lead'] = x
                shape(p)
                shape(q)
            else:
                p['cap'] = min(p['cap'], max(0.4, q['t0'] - q['lead'] - p['t0']))
                shape(p)
    return Q


def shape(q):
    if q['cross_out']:
        q['end'] = q['d'] + q['cross_out']
        q['hold'] = q['d'] - q['cross_out']
    else:
        q['end'] = max(0.05, min(q['d'] + q['tail'], q['room'], q['cap']))
        q['hold'] = min(max(min(q['d'] - KEEP, q['end'] - SLOW), 0.4), q['end'] * 0.3 if q['end'] < 1.3 else 1e9)
    q['attack'] = 2 * q['cross_in'] if q['cross_in'] else 1.2 if q['lead'] > 0.3 else 0.5
    return q


def env(q, t):
    return ease((t + q['lead']) / q['attack']) * ease((q['end'] - t) / (q['end'] - q['hold']))


def warn_plan(Q):
    W = []
    for q in Q:
        n = f"{q['id']} {H.mmss(q['t0'])} {q['src']}"
        if q['end'] < q['d'] - 0.05:
            W.append(
                f"{n}: the clip's sound is gone {q['d']-q['end']:.1f}s before its cut, because the clip runs out. Use an earlier moment, or leave its sound off"
            )
        if q['end'] - q['hold'] <= 0.5:
            W.append(f"{n}: clip sound ends in {q['end']-q['hold']:.1f}s. That sounds abrupt")
    return W


# ---------- reading and mixing ----------
def pcm(args, af='anull', ch=2, sr=SR):
    q = subprocess.run(
        ['ffmpeg', '-v', 'error'] + args + ['-vn', '-af', af, '-ar', str(sr), '-ac', str(ch), '-f', 'f32le', '-'],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if q.returncode:
        H.die('cannot read this sound: ' + q.stderr.decode()[-300:])
    return np.frombuffer(q.stdout, 'f4').reshape(-1, ch)


def level(x, w):  # smoothed loudness of a stretch of sound, same length as x
    p = (x.astype('f8') ** 2).mean(1)
    c = np.cumsum(np.pad(p, (w // 2 + 1, w - w // 2 - 1)))
    return np.sqrt(np.maximum(c[w - 1 :][: len(x)] - np.pad(c, (1, 0))[: len(x)], 0) / w + 1e-14)


def one(P, q):
    """reads one clip sound and gives it its shape. Returns the raw and the finished sound, and where time 0 is"""
    r = q['r']
    s, o = H.seek(P, r['m'], q['tin'] - q['lead'])
    x = pcm(
        s, f"atrim=start={o:.4f}:duration={q['lead']+q['end']:.3f},asetpts=PTS-STARTPTS,highpass=f=150"
    ) * np.float32(10 ** (float(r['sound_db']) / 20))
    got = len(x) / SR - q['lead']
    if got < q['end'] - 0.06:
        q['room'] = max(0.1, got)
        shape(q)  # the sound track is shorter than the picture
    t = np.arange(len(x)) / SR - q['lead']
    e = env(q, t)
    if len(x) and not q['cross_in'] and not q['cross_out']:
        v = level(x, int(0.3 * SR))
        body = (t >= 0) & (t <= q['d'])
        top = v[body].max() if body.any() else 1
        g = np.where(body, 1, np.minimum(1, top * 0.8 / v))
        k = int(0.25 * SR)  # nothing outside the shot may be louder than the sound inside it
        if len(g) > k:
            g = np.convolve(np.pad(g, (k // 2, k - k // 2 - 1), mode='edge'), np.ones(k) / k, 'valid')
        e = e * g
    return x, (x * e[:, None]).astype('f4')


def music(P, tot):
    """the song at its level, never lowered at a cut, with the slow fade at the end"""
    N = int(round(tot * SR))
    f = P.song()
    fade = float(P.snd['music_end'])
    out = np.zeros((N, 2), 'f4')
    if not f:
        return out, 'no song'
    S = H.jload(P.p('music', 'song.json'), {})
    m = pcm(['-i', f, '-t', f'{tot+1:.3f}'])
    L = len(m) / SR
    full = float(S.get('seconds') or H.probe(f).get('dur') or L)
    own = str(P.snd['own_ending']).lower()
    b = [
        float(db(np.sqrt((m[int(k * SR) : int((k + 0.5) * SR)] ** 2).mean())))
        for k in np.arange(0, max(0.5, min(L, full) - 0.5), 0.5)
    ]
    ends = full <= tot + 0.3
    last = float(db(np.sqrt((m[-int(0.4 * SR) :] ** 2).mean()))) if len(m) else 0.0
    dies = ends and len(b) > 8 and last <= np.median(b) - 18
    keep = own == 'keep' and ends or own == 'auto' and dies
    g = 10 ** ((P.brief['song_loudness'] - S.get('lufs', -14.0)) / 20)
    n = min(N, len(m))
    out[:n] = m[:n] * np.float32(g)
    E = min(tot, L)
    if not keep and fade > 0:
        out *= ease((E - np.arange(N) / SR) / fade)[:, None].astype('f4')
    note = "keeps the song's own ending" if keep else f'fades over the last {fade:g}s'
    if own == 'keep' and not ends:
        note += " (the film stops before the song's own ending, so there is none to keep)"
    return out, note


# ---------- speech ----------
_V = None


def speech(P, q):
    """chance of speech every 0.032 s from the first to the last heard moment, or None when the model cannot run"""
    global _V
    if _V is None:
        try:
            import onnxruntime as o

            o.set_default_logger_severity(4)
            s = o.SessionOptions()
            s.intra_op_num_threads = 1
            _V = o.InferenceSession(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'speech_model.onnx'), s)
        except Exception:
            _V = False
    if not _V:
        return None
    r = q['r']
    a = max(0, q['tin'] - q['lead'] - 0.3)
    n = q['tin'] + q['end'] + 0.6 - a
    c = os.path.join(
        P.cache,
        'sp_'
        + hashlib.md5(repr((q['src'], r['m']['size'], round(a, 3), round(n, 3))).encode()).hexdigest()[:12]
        + '.json',
    )
    p = H.jload(c)
    if p is None:
        s, o = H.seek(P, r['m'], a)
        x = pcm(s, f'atrim=start={o:.4f}:duration={n:.3f},asetpts=PTS-STARTPTS', 1, VSR)[:, 0]
        x = x * min(20, 0.5 / (np.abs(x).max() + 1e-9)) if len(x) else x
        st = np.zeros((2, 1, 128), 'f4')
        cx = np.zeros((1, 64), 'f4')
        p = []
        for i in range(0, len(x) - 511, 512):
            w = x[i : i + 512][None].astype('f4')
            y, st = _V.run(None, {'input': np.hstack([cx, w]), 'state': st, 'sr': np.array(VSR, 'int64')})
            cx = w[:, -64:]
            p.append(round(float(y[0, 0]), 3))
        H.jsave(p, c)
    return np.arange(len(p)) * 0.032 + 0.016 + a - q['tin'], np.array(p) > 0.5


def talk(S, a, b, share):
    if S is None:
        return False
    t, s = S
    k = (t >= a) & (t < b)
    return bool(k.any() and s[k].mean() >= share)


# ---------- the three checks ----------
def abrupt(x, y, q):
    """measured on the finished clip sound: the moment it drops 20 dB or more in half a second although the clip itself goes on"""
    if q['cross_out'] or not len(y):
        return None
    h = int(0.05 * SR)
    n = len(y) // h
    if n < 12:
        return 'very short'
    L = lambda z: db(np.sqrt((z[: n * h].reshape(n, h, 2).astype('f8') ** 2).mean((1, 2))))
    X, Y = L(x), L(y)
    X = np.append(X, [X[-1]] * 10)
    Y = np.append(Y, [-140.0] * 10)
    t = np.arange(n) * 0.05 - q['lead']
    e = env(q, t)
    lo = max(X[:n].max() - 40, -75)
    for j in range(n):
        if (
            t[j] >= q['hold'] - 0.6
            and e[j] > 0.5
            and X[j] > lo
            and Y[j] - Y[j + 10] >= 20
            and (Y[j] - Y[j + 10]) - (X[j] - X[j + 10]) >= 12
        ):
            return t[j]
    return None


def report(P, R, name=None, mix=False):
    """builds the sound, runs the checks, writes review/NAME_sound.csv. Returns the finished sound when mix is set"""
    tot = sum(r['n'] for r in R) / float(P.fps)
    N = int(round(tot * SR))
    Q = plan(P, R)
    nat = np.zeros((N, 2), 'f4')
    A = []
    T = []
    rows = []
    sp = True
    mm = H.mmss
    M, note = music(P, tot)
    for q in Q:
        x, y = one(P, q)
        i = int(round((q['t0'] - q['lead']) * SR))
        j = max(0, i)
        z = y[j - i :][: N - j]
        nat[j : j + len(z)] += z
        w = f"{q['id']} {mm(q['t0'])} {q['src']}"
        S = speech(P, q)
        sp = sp and S is not None
        z0 = abrupt(x, y, q)
        f = q['end'] - q['hold']
        if z0 is not None and z0 != 'very short' and q['t0'] + z0 < tot - 0.6:
            A.append(f"{w}: clip sound drops away in half a second or less at {mm(q['t0']+z0)}")
        elif z0 == 'very short' or f <= 0.5:
            A.append(f"{w}: clip sound ends in {f:.1f}s at {mm(q['t0']+q['end'])}")
        if q['end'] < q['d'] - 0.05:
            A.append(f"{w}: clip sound is gone {q['d']-q['end']:.1f}s before its cut. The clip runs out")
        if (
            not q['cross_out']
            and talk(S, q['hold'] + 0.5 * f, q['hold'] + 0.75 * f, 0.6)
            and q['t0'] + q['hold'] + 0.5 * f < tot
        ):
            T.append(
                f"{w}: someone may be talking while the sound fades out, {mm(q['t0']+q['hold']+.4*f)} to {mm(min(tot,q['t0']+q['hold']+.8*f))}"
            )
        if (
            not q['cross_in']
            and talk(S, -q['lead'] + 0.2 * q['attack'], -q['lead'] + 0.5 * q['attack'], 0.6)
            and talk(S, -q['lead'] - 0.25, -q['lead'] + 0.1, 0.5)
        ):
            T.append(f"{w}: someone may already be talking when the sound comes in, near {mm(q['t0']-q['lead'])}")
        for k, a, b in (('before the cut', -q['lead'], 0.0), ('after the cut', q['d'], q['end'])):
            b = min(b, tot - q['t0'])
            if b - a < 0.05:
                continue
            u = y[int((a + q['lead']) * SR) : int((b + q['lead']) * SR)]
            m = M[int((q['t0'] + a) * SR) : int((q['t0'] + b) * SR)]
            l = float(db(np.sqrt((u**2).mean()))) if len(u) else -140.0
            ml = float(db(np.sqrt((m**2).mean()))) if len(m) else -140.0
            rows.append(
                [
                    mm(q['t0'] + a),
                    mm(q['t0'] + b),
                    round(b - a, 1),
                    q['id'],
                    q['src'],
                    round(q['tin'] + a, 1),
                    round(q['tin'] + b, 1),
                    k,
                    round(l),
                    round(ml) if P.song() else '',
                    'unknown' if S is None else 'possible speech' if talk(S, a, b, 0.15) else '',
                ]
            )
    out = P.p('review', (name or 'plan') + '_sound.csv')
    with open(out, 'w', newline='') as o:
        w = csv.writer(o)
        w.writerow(
            [
                'film_from',
                'film_to',
                'seconds',
                'shot',
                'clip',
                'clip_from',
                'clip_to',
                'where',
                'clip_level_db',
                'music_level_db',
                'speech',
            ]
        )
        w.writerows(rows)
    print(f"Sound: {len(Q)} clip sounds. Music {note}.")
    print(f"1. Abrupt endings: {len(A) or 'none'}")
    [print('   look at ', a) for a in A]
    print(
        f"2. Speech that may be cut by a fade: {(len(T) or 'none') if sp else 'NOT CHECKED, run pip install onnxruntime'}"
    )
    [print('   look at ', a) for a in T]
    V = [r for r in rows if r[-1] == 'possible speech']
    print(
        f"3. Clip sound heard outside its own shot: {len(rows)} stretches, {sum(r[2] for r in rows):.0f}s, {len(V)} with possible speech. All of them: {out}"
    )
    for r in V:
        print(f"   listen   {r[0]} to {r[1]}  shot {r[3]} {r[4]}, {r[7]}, clip {r[8]} dB, music {r[9]} dB")
    if not mix:
        return
    if Q:
        nat *= ease((tot - np.arange(N) / SR) / min(float(P.snd['music_end']) or 1.2, tot / 2))[:, None].astype('f4')
    M += nat
    return M
