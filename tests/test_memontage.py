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
