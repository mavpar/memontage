#!/usr/bin/env python3
# Memontage. Copyright 2026 mavpar. SPDX-License-Identifier: Apache-2.0
"""Runs Memontage from drop to export on made-up clips, then checks the colour and sound rules. Takes a few minutes.
Usage: python3 tests/test_memontage.py [--keep]     --keep saves the sample film it makes in the current folder"""

import datetime, hashlib, json, os, re, shutil, subprocess, sys, tempfile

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
bad = done = 0


def hl(*a):
    q = subprocess.run(
        [sys.executable, os.path.join(S, 'hl.py'), *a], cwd=E, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )
    return q.returncode, q.stdout.decode(errors='replace')


def ok(name, x, info=''):
    global bad, done
    bad += not x
    done += 1
    print('PASS' if x else 'FAIL', name, '' if x else str(info)[-600:])


def draft_ok():  # page, yes, draft, yes. Every render needs them
    out = ''
    for c in (('plan',), ('approve', 'plan'), ('render', '--draft'), ('approve', 'draft')):
        r, o = hl(*c)
        out += o
        if r:
            break
    return r, out


def probe(f):
    q = subprocess.run(
        ['ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json', f], stdout=subprocess.PIPE
    )
    return json.loads(q.stdout)


md5 = lambda f: hashlib.md5(open(f, 'rb').read()).hexdigest()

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
    # ---------- v2.8, the approvals ----------
    PR = os.path.join(E, '_memontage')
    r, o = hl('render', '--draft')
    ok('a draft is refused before the timeline page', r != 0 and 'hl.py plan' in o, o)
    r, o = hl('approve', 'plan')
    ok('approve plan is refused without a page', r != 0 and 'no timeline page' in o, o)
    r, o = hl('plan')
    pg = os.path.join(PR, 'review', 'plan_01.html')
    h = open(pg, encoding='utf-8').read() if os.path.exists(pg) else ''
    ok(
        'the first page holds a picture of every shot, needs no internet, and says first version once',
        r == 0
        and h.count('src="data:image/jpeg;base64,') == 5
        and not re.search(r'(src|href)="?http|url\(', h)
        and h.lower().count('first version') == 1
        and '<b>New</b>' not in h,
        o,
    )
    r, o = hl('render', '--draft')
    ok('a page alone is not a yes', r != 0 and 'approve plan' in o, o)
    r, o = hl('approve', 'plan')
    ok('approve plan', r == 0 and 'render --draft' in o, o)
    r, o = hl('render', '--out', 'v1')
    ok('a full render is refused without a draft', r != 0 and 'render --draft' in o, o)
    r, o = hl('approve', 'draft')
    ok('approve draft is refused without a draft', r != 0 and 'no draft' in o, o)
    r, o = hl('render', '--draft')
    ok(
        'a draft is made after one yes, and keeps its plan',
        r == 0 and os.path.exists(f'{PR}/versions/draft/plan.json'),
        o,
    )
    r, o = hl('render', '--out', 'v1')
    ok('a draft alone is not a yes', r != 0 and 'approve draft' in o, o)
    r, o = hl('status')
    ok('status says what is missing', 'yes to the draft' in o and 'Next: hl.py approve draft' in o, o)
    r, o = hl('approve', 'draft')
    ok('approve draft', r == 0 and 'render --out' in o, o)
    r, o = hl('render', '--out', 'draft')
    ok('a full film cannot be called draft', r != 0 and 'kept for drafts' in o, o)
    tl, bf = os.path.join(PR, 'timeline.csv'), os.path.join(PR, 'brief.json')
    was = {f: open(f).read() for f in (tl, bf)}
    sj, oj, mj = (
        os.path.join(PR, *q) for q in (('music', 'song.json'), ('grade', 'overrides.json'), ('approvals.json',))
    )
    asked = open(mj).read()

    def cancels(edit):  # after this edit both approvals must be gone. Then everything is put back
        kept = {f: open(f, 'rb').read() if os.path.exists(f) else None for f in (tl, bf, sj, oj)}
        tune = open(os.path.join(E, 'tune.mp3'), 'rb').read()
        edit()
        o1, o2 = hl('render', '--draft'), hl('render', '--out', 'vx')
        for f, q in kept.items():
            open(f, 'wb').write(q) if q is not None else os.path.exists(f) and os.remove(f)
        open(os.path.join(E, 'tune.mp3'), 'wb').write(tune)
        return all(q[0] != 0 and 'the plan has changed since' in q[1] for q in (o1, o2)), o1[1] + o2[1]

    def cell(a, b):
        return lambda: open(tl, 'w').write(was[tl].replace(a, b, 1))

    def setting(k, **v):
        def go():
            q = json.loads(was[bf])
            q[k] = {**q[k], **v} if isinstance(q[k], dict) else v['to']
            json.dump(q, open(bf, 'w'))

        return go

    for name, edit in (
        ('a shorter shot', cell('A,3,', 'A,2.5,')),
        ('another crop', cell('CLIP_03,1,1,1.2', 'CLIP_03,1,1,1.3')),
        ('another sound level', cell('-8,,,HERO', '-9,,,HERO')),
        ('another colour', lambda: hl('grade', '--set', 'CLIP_01@1', 'exp=0.8')),
        ('another look', lambda: hl('styles', '--set', 'warmth=-.4')),
        ('another closing title', setting('title_card', lines=['', 'Another title'])),
        ('an opening title', setting('opening_title', on=True, lines=['Hello'])),
        ('other sound settings', setting('sound', duck=5)),
        ('another film size', setting('size', to=[1280, 720])),
        ('another song level', setting('song_loudness', to=-18)),
        ('another song order', lambda: (hl('song', 'tune.mp3', '--order', '10-20,0-10'), hl('song', '--approve'))),
        (
            'another song under the same name',
            lambda: (
                shutil.copy(os.path.join(E, 'CLIP_02.mp4'), os.path.join(E, 'tune.mp3')),
                hl('song', '--approve'),
            ),
        ),
    ):
        ok('both approvals are cancelled by ' + name, *cancels(edit))
    open(tl, 'w').write(was[tl].replace(',one', ',other words').replace('HERO,three', 'FRIEND,three'))
    os.utime(os.path.join(E, 'tune.mp3'))
    os.utime(os.path.join(E, 'CLIP_01.mp4'))
    os.rename(E, E + '_moved')
    os.rename(E + '_moved', E)
    r, o = hl('status')
    ok(
        'other words, another tag and new file times cancel nothing',
        'Next: hl.py render --out' in o and open(mj).read() == asked,
        o,
    )
    r, o = hl('render', '--out', 'v1', '--budget', '0.01', '--jobs', '1')
    ok('a render that runs out of time stops', r == 0 and 'Run the same command again' in o and 'Done' not in o, o)
    for _ in range(12):  # small steps, as in a shell with a time limit
        r, o = hl('render', '--out', 'v1', '--budget', '8')
        if r or 'Done:' in o:
            break
    ok('it goes on without a new yes', r == 0 and 'Done:' in o and open(mj).read() == asked, o)
    open(tl, 'w').write(was[tl])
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
    r, o = draft_ok()
    d_ = os.path.join(E, '_memontage', 'renders', 'draft.mp4')
    shutil.copy(d_, os.path.join(W, 'on.mp4'))
    b['opening_title']['on'] = False
    json.dump(b, open(bf, 'w'))
    r2, o2 = draft_ok()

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
    # ---------- v2.8, what changed ----------
    b.update(photos={'use': 'yes', 'about': 1, 'kind': ''})
    b['title_card']['lines'] = []
    json.dump(b, open(bf, 'w'))
    base = [
        '0,CLIP_01,0,1,1,,,,,,,,,,one',
        '2,CLIP_02,0,1,1,,,,,,,,,,two',
        '4,CLIP_03,0,1,1,,,,,,,,,,three',
        '6,CLIP_04,0,1,1,,,,,,,,,,four',
        '8,CLIP_01,4,1,1,,,,,,,,,,five',
        '10,CLIP_02,4,1,1,,,,,,,,,,six',
        '12,PHOTO_01,,,1,,,,,,,,,,seven',
        '14,CLIP_03,4,1,1,,,,,,,,,,eight',
    ]
    put = lambda L, end: open(tl, 'w').write(H7 + ''.join('A,' + x + '\n' for x in L) + f',{end},END,,,,,,,,,,,,,\n')
    put(base, 16)
    hl('grade')
    r, o = draft_ok()
    ok('a second draft', r == 0, o)
    put(
        [
            '0,CLIP_01,0,1,1,,,,,,,,,,one',
            '1.5,CLIP_03,0,1,1.2,,,,,,,,,,three',
            '3.5,CLIP_04,0,1,1,,,,,-10,,,,,four',
            '5.5,CLIP_02,0,1,1,,,,,,,,,,two',
            '7.5,CLIP_01,4,1,1,,,,,,,,,,five',
            '9.5,CLIP_02,4,1,1,,,,,,,,,,six & <last>',
            '11.5,CLIP_04,5,1,1,,,,,,,,,,nine',
            '13.5,CLIP_03,4,.5,1,,,,.5,,,,,,eight',
        ],
        15.5,
    )
    b['title_card']['lines'] = ['', 'The end']
    json.dump(b, open(bf, 'w'))
    hl('grade')
    hl('grade', '--set', 'CLIP_01@4', 'exp=0.8')
    r, o = hl('plan')
    h = open(HL.Proj(E).p('review', HL.pages(HL.Proj(E))[0]), encoding='utf-8').read()
    Rw = re.findall(r'<tr class="(changed|same)">(.*?)</tr>', h, re.S)
    seen = [(c, re.findall(r'<b>([A-Z][a-z ]+)</b>', x.split('class="what')[1])) for c, x in Rw]
    want = [['Trimmed'], ['Reframed'], ['Sound'], ['Moved'], ['Colour'], [], ['New'], ['Speed', 'Dissolve']]
    ok('the page names every kind of change', [x for _, x in seen] == want, (seen, o))
    ok(
        'a shot that only starts earlier is not marked as moved',
        len(Rw) == 8 and Rw[5][0] == 'same' and 'Starts 0.5s earlier' in Rw[5][1],
        Rw[5][1][-300:] if len(Rw) > 5 else o,
    )
    ok('the removed photo is listed at the end', 'PHOTO_01' in h.split('Removed shots')[-1] and 'Removed shots' in h, o)
    ok('a change for the whole film is at the top', 'Closing title: added' in h.split('<h2>Shots')[0], o)
    ok('text from the timeline cannot break the page', 'six &amp; &lt;last&gt;' in h, o)
    was2 = open(tl).read()
    r, o = hl('approve', 'draft', '--skip')
    r2, o2 = hl('approve', 'plan')
    A2 = json.load(open(mj))
    ok('a skipped draft is allowed and written down', r + r2 == 0 and A2['draft'].get('skipped') is True, o + o2)
    r, o = hl('render', '--out', 'v2')
    ok('a full render works after a skipped draft', r == 0 and 'Done:' in o, o)
    open(tl, 'w').write(was2.replace('5.5,CLIP_02', '5,CLIP_02'))
    r, o = hl('render', '--out', 'v3')
    ok('a change cancels a skipped draft too', r != 0 and 'the plan has changed since' in o, o)
    open(tl, 'w').write(was2)
    # ---------- v2.8, the copy for Apple Photos ----------
    film = os.path.join(E, '_memontage', 'renders', 'v1.mp4')
    mov = film[:-4] + '_apple_photos.mov'
    before = md5(film), os.stat(film).st_mtime_ns
    day = ('--date', '2026-01-10 18:30', '--tz', 'America/New_York')
    r, o = hl('apple', 'v1', *day)
    ok('the Apple Photos copy is refused before the film is final', r != 0 and 'approve final v1' in o, o)
    r, o = hl('approve', 'final', 'v9')
    ok('a film that does not exist cannot be final', r != 0 and 'no full film called v9' in o, o)
    r, o = hl('approve', 'final', 'draft')
    r2, o2 = hl('approve', 'final', 'v1_480p_8mb')
    ok('a draft or a smaller copy cannot be final', r != 0 and r2 != 0, o + o2)
    r, o = hl('approve', 'final', 'v1')
    ok('approve final', r == 0 and 'v1' in json.load(open(mj))['final'], o)
    r, o = hl('apple', 'v1')
    ok('without a date it only suggests one', 'Suggestion: 2026-01-10' in o and not os.path.exists(mov), o)
    r, o = hl('apple', 'v1', *day[:2])
    ok('without a time zone it is refused', r != 0 and 'time zone is missing' in o and not os.path.exists(mov), o)
    r, o = hl('apple', 'v1', '--date', '2026-03-08 02:30', '--tz', 'America/New_York')
    ok('a time that the clocks skipped is refused', r != 0 and 'does not exist' in o, o)
    r, o = hl('apple', 'v1', '--budget', '0', *day)
    ok('the copy waits when time runs out', r == 0 and 'Run the same command again' in o and not os.path.exists(mov), o)
    r, o = hl('apple', 'v1', *day)
    x, y = (probe(film), probe(mov)) if os.path.exists(mov) else ({}, {})
    vid = lambda j: next(s for s in j['streams'] if s['codec_type'] == 'video')
    ok(
        'the copy has every frame, the same length and the right format',
        r == 0
        and vid(x)['nb_frames'] == vid(y)['nb_frames']
        and abs(float(x['format']['duration']) - float(y['format']['duration'])) < 0.05
        and (vid(y)['profile'], vid(y)['pix_fmt'], vid(y)['color_space']) == ('High', 'yuv420p', 'bt709'),
        o,
    )
    tags = y['format']['tags'] if y else {}
    utc = datetime.datetime(2026, 1, 10, 23, 30, tzinfo=datetime.timezone.utc).timestamp()
    ok(
        'the copy has both dates and the file date',
        tags.get('creation_time', '')[:19] == '2026-01-10T23:30:00'
        and tags.get('com.apple.quicktime.creationdate') == '2026-01-10T18:30:00-0500'
        and os.path.getmtime(mov) == utc,
        tags,
    )
    ok(
        'the dates are where Apple software looks for them',
        y
        and re.search(
            rb'moov.*meta.{4}hdlr.{8}mdta.*com\.apple\.quicktime\.creationdate', open(mov, 'rb').read(), re.S
        ),
    )
    ok('the film itself did not change', before == (md5(film), os.stat(film).st_mtime_ns))
    r, o = hl('apple', 'v1', *day)
    ok('the copy is never overwritten', r != 0 and 'never overwritten' in o, o)
    # ---------- the repository itself ----------
    sums = {
        'face_model.onnx': '8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4',
        'speech_model.onnx': '59892301a48e373121ff29ef512598b4e5ff7ebba1a461e05d490fb3c21b354b',
    }
    got = {f: hashlib.sha256(open(os.path.join(S, f), 'rb').read()).hexdigest() for f in sums}
    ok('both models are the published files', got == sums, got)
    q = subprocess.run(
        ['git', '-C', ROOT, 'ls-files', '-co', '--exclude-standard'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    )
    files = q.stdout.decode().split('\n')[:-1]
    if q.returncode:  # a download without git
        out_ = {'.git', '.venv', 'dist', '__pycache__', 'sample_event'}
        files = [
            os.path.relpath(os.path.join(d, f), ROOT)
            for d, ds, fs in os.walk(ROOT)
            for f in fs
            if not out_ & set(os.path.relpath(os.path.join(d, f), ROOT).split(os.sep))
            and f != 'memontage_sample_film.mp4'
        ]
    mail = re.compile(rb'[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}')
    allowed = set(mail.findall(open(os.path.join(S, 'face_model_LICENSE.txt'), 'rb').read()))
    home = re.compile(rb'(/Users/|/home/|[A-Za-z]:\\+Users\\+)[A-Za-z0-9._-]+')
    found = []
    for f in files:
        if not os.path.exists(os.path.join(ROOT, f)):
            continue
        t_ = open(os.path.join(ROOT, f), 'rb').read()
        if os.path.splitext(f)[1].lower() in HL.VID | HL.IMG | HL.RAW | HL.AUD | {'.gif'}:
            found.append((f, 'media'))
        found += [(f, m.group()) for m in home.finditer(t_)]
        found += [(f, m) for m in mail.findall(t_) if m not in allowed]
    ok(
        'the repository holds no home folder, no media and no other email address',
        len(files) > 15 and len(allowed) == 1 and not found,
        found or files,
    )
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
print(f'All {done} tests passed.' if not bad else f'{bad} of {done} tests failed.')
sys.exit(bool(bad))
