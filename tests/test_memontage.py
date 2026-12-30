#!/usr/bin/env python3
# Memontage. Copyright 2026 mavpar. SPDX-License-Identifier: Apache-2.0
"""Runs Memontage from drop to export on made-up clips, then checks the colour and sound rules. Takes a few minutes.
Usage: python3 tests/test_memontage.py [--keep]     --keep saves the sample film it makes in the current folder"""

import json, os, shutil, subprocess, sys, tempfile

try:
    import numpy as np
except ImportError:
    sys.exit('STOP: Python packages are missing. Run: pip install -r requirements.txt')
if not shutil.which('ffmpeg'):
    sys.exit('STOP: ffmpeg is missing. On a Mac: brew install ffmpeg')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = os.path.join(ROOT, 'memontage', 'scripts')
sys.path.insert(0, S)
sys.dont_write_bytecode = True
W = tempfile.mkdtemp(prefix='memontage_')
E = os.path.join(W, 'event')
os.environ['HL_CACHE'] = os.path.join(W, 'cache')
bad = 0


def hl(*a):
    q = subprocess.run(
        [sys.executable, os.path.join(S, 'hl.py'), *a], cwd=E, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )
    return q.returncode, q.stdout.decode(errors='replace')


def ok(name, x, info=''):
    global bad
    bad += not x
    print('PASS' if x else 'FAIL', name, '' if x else str(info)[-600:])


try:
    subprocess.run(
        [sys.executable, os.path.join(ROOT, 'examples', 'make_sample_event.py'), E],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    r, o = hl('new', '.', '--tz', 'America/New_York')
    ok('new finds 4 clips, 1 photo and 1 song', r == 0 and '4 videos' in o and '1 photos, 1 songs' in o, o)
    r, o = hl('log')
    ok('log', r == 0 and '5 of 5 files logged' in o, o)
    r, o = hl('song', 'tune.mp3')
    ok('song waits for a yes', r == 0 and 'Not approved yet' in o, o)
    T = 'section,start,source,in,speed,zoom,cx,cy,fit,dissolve,sound_db,sound_lead,sound_tail,tags,what\nA,0,CLIP_01,1,1,1,,,,,-8,,,HERO,one\nA,3,CLIP_02,1,1,1,,,,,-8,,,,two\nA,6,PHOTO_01,,,1,,,,.5,,,,,photo\nA,8.5,CLIP_03,1,1,1.2,,,,,-8,,,HERO,three\nA,11.5,CLIP_04,1,1,1,,,,,,,,,four\n,24.5,END,,,,,,,,,,,,\n'.replace(
        '24.5', '15'
    )
    open(os.path.join(E, '_memontage', 'timeline.csv'), 'w').write(T)
    f = os.path.join(E, '_memontage', 'brief.json')
    b = json.load(open(f))
    b['people'][0].update(who='made up', seconds=12)
    b['title_card'].update(lines=['', 'Sample event'], size=1.3)
    json.dump(b, open(f, 'w'))
    r, o = hl('check')
    ok('check compares seconds per person with the brief', 'HERO is seen for 6s, the brief asks for 12s' in o, o)
    r, o = hl('grade')
    ok('grade', r == 0 and '5 shots measured' in o, o)
    r, o = hl('render', '--out', 'v1')
    ok('render refuses without a look', r != 0 and 'not picked a film look' in o, o)
    r, o = hl('styles')
    ok('styles draws the sheet', r == 0 and os.path.exists(os.path.join(E, '_memontage', 'log', 'styles_01.jpg')), o)
    hl('styles', '--pick', '3')
    r, o = hl('render', '--out', 'v1')
    ok('render refuses without a yes to the song', r != 0 and 'not approved this song' in o, o)
    hl('song', '--approve')
    r, o = hl('sound')
    ok('sound checks', r == 0 and '1. Abrupt endings' in o and 'NOT CHECKED' not in o, o)
    r, o = hl('render', '--out', 'v1')
    ok('render', r == 0 and 'Done:' in o, o)
    r, o = hl('goldfish', 'v1')
    ok('review sheet holds every second', 'Pictures on the sheets: 15 of 15' in o and 'MISMATCH' not in o, o)
    r, o = hl('export', 'v1', '--mb', '8', '--height', '480')
    ok(
        'export stays under the size limit',
        r == 0
        and 'OVER' not in o
        and os.path.getsize(os.path.join(E, '_memontage', 'renders', 'v1_480p_8mb.mp4')) < 8e6,
        o,
    )
    r, o = hl('render', '--out', 'v1')
    ok('a version is never overwritten', r != 0 and 'exists' in o, o)
    import look as K

    Y = lambda c: float(K.enc(K.lin(np.array(c) / 255.0) @ K.Yw))
    tones = [
        (243, 226, 214),
        (228, 196, 172),
        (208, 166, 138),
        (186, 140, 110),
        (160, 114, 86),
        (134, 90, 66),
        (108, 70, 52),
        (84, 54, 42),
        (62, 42, 34),
        (44, 34, 30),
    ]
    worst = -1
    for c in tones:
        for lum in ([20, 110, 235, 115], [8, 55, 180, 62]):
            for f in K.LOOKS.values():
                p = K.params2(dict(skin=c, lum=lum, own=True))
                p['f'] = f
                worst = max(worst, Y(K.grade((np.array(c) / 255.0)[None], p)[0] * 255) - Y(c))
    ok('no skin tone comes out lighter, in any look or light', worst <= 0, worst)
    p = K.params2(dict(skin=None, lum=[20, 110, 235, 115], own=False))
    ok('no face, no skin grading', 'skin' not in p, p)
    # ---------- v2.7 ----------
    import cv2, hl as HL, sound as SO

    bf = os.path.join(E, '_memontage', 'brief.json')

    r, o = hl('log')
    ok(
        'log asks about photos and about clips to play in full',
        'Photos: 1 usable. Ask' in o and 'play in full?' in o,
        o,
    )
    rng = np.random.default_rng(3)
    pic = np.full((1200, 1600, 3), 90, np.uint8)
    for _ in range(150):
        x, y = rng.integers(0, 1500), rng.integers(0, 1100)
        c = tuple(int(v) for v in rng.integers(0, 255, 3))
        cv2.rectangle(pic, (int(x), int(y)), (int(x + rng.integers(20, 200)), int(y + rng.integers(20, 160))), c, -1)
    other = cv2.GaussianBlur(pic[::-1, ::-1, ::-1], (0, 0), 1.2).copy()
    third = cv2.circle(np.full_like(pic, 200), (800, 600), 400, (40, 90, 160), -1)
    rng.shuffle(third.reshape(-1, 40, 3))
    for k, (n, q) in enumerate(
        (('P_A', pic), ('P_COPY', pic[20:1180, 30:1580]), ('P_OTHER', other), ('P_FREE', third))
    ):
        cv2.imwrite(os.path.join(E, n + '.jpg'), q)
        os.utime(os.path.join(E, n + '.jpg'), (1768046400 + (2 if k == 1 else k * 900),) * 2)
    hl('new', '.')
    hl('log')
    b = json.load(open(bf))
    b['photos'] = {'use': 'no', 'about': None, 'kind': ''}
    b['play_in_full'] = ['CLIP_03']
    json.dump(b, open(bf, 'w'))
    tl = os.path.join(E, '_memontage', 'timeline.csv')
    H7 = 'section,start,source,in,speed,zoom,cx,cy,fit,dissolve,sound_db,sound_lead,sound_tail,music_db,tags,what\n'
    open(tl, 'w').write(
        H7
        + 'A,0,P_A,,,1.3,.4:.6,.5,,,,,,,,a photo\nA,2,CLIP_01,1,1,1,,,,,-8,,,,HERO,sound that swells\nA,5,P_OTHER,,,1,,,blur,,,,,,,another\nA,7,P_COPY,,,1,,,,,,,,,,nearly the first photo\nA,9,CLIP_03,1,1,1,,,,,-8,,,0,HERO,music kept\n,12,END,,,,,,,,,,,,,\n'
    )
    r, o = hl('check')
    ok('check knows that the user wants no photos', 'wants no photos, but 3 are in the film' in o, o)
    ok('check misses the rest of a clip that must play in full', 'CLIP_03 must play in full' in o, o)
    b['photos'] = {'use': 'yes', 'about': 3, 'kind': 'candid'}
    b['play_in_full'] = []
    json.dump(b, open(bf, 'w'))
    r, o = hl('check')
    ok('check is content with three photos', 'photos, the user' not in o and 'wants' not in o, o)
    hl('grade')
    r, o = hl('preview')
    ok('preview draws the first and last frame of every photo', r == 0 and 'first and last frame of 3 photos' in o, o)
    ok(
        'preview finds the near copy, not the other photo',
        '04 0:07.0 P_COPY and 01 0:00.0 P_A: nearly the same picture' in o and 'P_OTHER' not in o.split('Repeats:')[1],
        o,
    )
    ok(
        'preview suggests a swap',
        'swap for: ' in o and os.path.exists(os.path.join(E, '_memontage', 'review', 'repeats_01.jpg')),
        o,
    )
    open(tl, 'a').close()
    q = open(tl).read().replace('nearly the first photo', 'nearly the first photo, callback')
    open(tl, 'w').write(q)
    r, o = hl('repeats')
    ok('a repeat on purpose is left alone', r == 0 and 'P_COPY' not in o, o)
    A = 16 / 9
    r_ = dict(m=dict(kind='still'), z=1.0, cx='', cy='', fit='')
    keep = HL.faces
    HL.faces = lambda *a, **k: [[0.4, 0.12, 0.1, 0.14, 0.4]]
    im = np.zeros((750, 1000, 3), np.uint8)
    u0, u1 = HL.cut_faces(dict(r_, cy='0.4:0.55'), im, 0.0, A), HL.cut_faces(dict(r_, cy='0.4:0.55'), im, 1.0, A)
    HL.faces = lambda *a, **k: [[0.4, 0.02, 0.1, 0.1, 0.4]]
    b0, b1 = HL.cut_faces(dict(r_, fit='blur'), im, 0.0, A), HL.cut_faces(dict(r_, fit='blur'), im, 1.0, A)
    HL.faces = keep
    ok('a pan that cuts a head only at its end is caught', not u0 and u1, (u0, u1))
    ok('a blurred-side photo that zooms into a head is caught', not b0 and b1, (b0, b1))
    r, o = hl('sound')
    ok(
        'the music dips for the lively clip and not where music_db is 0',
        '4. Music under voices and play: 1.' in o and 'CLIP_01 (play): music down 8 dB' in o,
        o,
    )
    t = np.arange(48000 * 3) / 48000
    q = dict(lead=0, d=3.0, r=dict(sound_db='0'))
    hum = np.repeat((0.2 * rng.standard_normal(len(t)))[:, None], 2, 1)
    ok('steady noise such as rain is not taken for a voice', SO.voice(q, hum, None) == '')
    M = np.ones((48000 * 20, 2), 'f4')
    e = SO.dip(M, [[5, 7, 8], [9, 11, 8]])
    step = np.abs(np.diff(20 * np.log10(M[::480, 0]))).max()
    ok(
        'the dip is smooth, reaches 8 dB, joins close voices and comes back',
        abs(e.max() - 8) < 0.01 and step < 0.2 and e[48000 * 8] > 7.9 and e[0] == 0 and e[-1] == 0,
        (e.max(), step),
    )
    b['opening_title'].update(on=True, lines=['Sample opening', 'January 2026'], seconds=3)
    json.dump(b, open(bf, 'w'))
    r, o = hl('render', '--draft', '--out', 'x')
    d_ = os.path.join(E, '_memontage', 'renders', 'draft.mp4')
    shutil.copy(d_, os.path.join(W, 'on.mp4'))
    b['opening_title']['on'] = False
    json.dump(b, open(bf, 'w'))
    r2, o2 = hl('render', '--draft', '--out', 'x')

    def frame(p, s):
        q = subprocess.run(
            [
                'ffmpeg',
                '-v',
                'error',
                '-ss',
                str(s),
                '-i',
                p,
                '-frames:v',
                '1',
                '-vf',
                'scale=480:270',
                '-pix_fmt',
                'gray',
                '-f',
                'rawvideo',
                '-',
            ],
            stdout=subprocess.PIPE,
        ).stdout
        return np.frombuffer(q, 'u1').astype(int)

    D = [np.abs(frame(os.path.join(W, 'on.mp4'), s) - frame(d_, s)).max() for s in (1.5, 2.4, 3.5)]
    ok(
        'the opening title shows, runs over a cut, ends on time and turns off',
        r + r2 == 0 and D[0] > 60 and D[1] > 60 and D[2] < 25,
        (D, o[-300:], o2[-300:]),
    )
    film = os.path.join(E, '_memontage', 'renders', 'v1.mp4')
    OLD, NEW = os.path.join(E, '_highlight'), os.path.join(E, '_memontage')
    ok(
        'the project is in _memontage, in the root of the videos folder',
        os.path.exists(NEW) and not os.path.exists(OLD),
    )
    r, o = subprocess.getstatusoutput(f'cd "{E}" && "{sys.executable}" _memontage/tools/hl.py status')
    ok('the tools are installed in _memontage/tools and run from there', r == 0 and 'v1.mp4' in o, o)
    os.rename(NEW, OLD)  # projects made before v2.6 have the old folder name
    r, o = hl('status')
    r2, o2 = hl('new', '.')
    ok('an older _highlight project opens, and no second one is made', r + r2 == 0 and not os.path.exists(NEW), o + o2)
    os.rename(OLD, NEW)
    if '--keep' in sys.argv and os.path.exists(film):
        print('Sample film:', shutil.copy(film, 'memontage_sample_film.mp4'))
finally:
    shutil.rmtree(W, ignore_errors=True)
print('All tests passed.' if not bad else f'{bad} tests failed.')
sys.exit(bool(bad))
