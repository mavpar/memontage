#!/usr/bin/env python3
# Memontage. Copyright 2026 mavpar. SPDX-License-Identifier: Apache-2.0
"""Memontage turns your event clips into a highlight film. Originals are only ever read.

  hl.py new  DROP [DROP2 ...] [--project DIR]    start a project from dropped files or folders
  hl.py status                                   where this project stands and what comes next
  hl.py log                                      watch everything: thumbnails, faces, shake, loud moments
  hl.py styles [SRC@T ...]                       three film looks on your own clips, side by side
  hl.py styles --pick 2                          only after the user has chosen. Or --set warmth=.3 fade=.5
  hl.py song FILE [--order "0-64.5,95.8-end"]    beats, energy map, optional re-ordering
  hl.py song --approve                           only after the user has said yes to this song
  hl.py check                                    test timeline.csv before anything is rendered
  hl.py crop                                     propose face-led crops for rows with a blank zoom
  hl.py grade [--set SRC@IN exp=1.2 wb=.9,1,.8]  measure skin and light, or override one shot
  hl.py sound                                    the sound checks and the music dip, no render
  hl.py preview                                  cropped and graded frames of every shot, moving photos, repeats, no render
  hl.py repeats                                  only the repeat check: moments that are in the film twice
  hl.py plan                                     the timeline page: every shot with a picture, and what changed
  hl.py approve plan | draft | final v3          only after the user has said yes. approve draft --skip if they skip it
  hl.py render --draft                           a small, quick film. Needs approve plan
  hl.py render --out NAME                        build the film. Needs approve plan and approve draft
  hl.py goldfish FILM                            fresh-eyes sheets, 8 seconds per row, plus technical checks
  hl.py export FILM --mb 24 --height 720         a copy that fits a size limit
  hl.py apple v3 [--date "2026-01-10 18:30" --tz America/New_York]   a smaller copy for Apple Photos, with the right date

Run inside the event folder or its _memontage folder, or add --project DIR. Long commands take --budget SECONDS and
continue where they stopped when run again. Needs ffmpeg, numpy,
opencv-python, pillow, rawpy, pi-heif, onnxruntime."""

VERSION = '2.8.1'
import argparse, contextlib, copy, csv, datetime, hashlib, html, io, json, multiprocessing, os, re, shutil, subprocess, sys
import base64, struct, threading, time
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor, wait, FIRST_COMPLETED
from fractions import Fraction

os.environ.setdefault('OPENCV_LOG_LEVEL', 'ERROR')
try:
    import numpy as np, cv2
except ImportError as e:
    sys.exit(
        f'STOP: the Python package for "{e.name}" is missing. Install all of them with: pip install numpy opencv-python pillow rawpy pi-heif onnxruntime'
    )

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import look, sound

sound.H = sys.modules[__name__]
VID = {'.mp4', '.mov', '.mts', '.m2ts', '.m4v', '.avi', '.mkv', '.mpg', '.3gp', '.webm', '.mxf'}
IMG = {'.jpg', '.jpeg', '.png', '.tif', '.tiff', '.webp'}
RAW = {'.arw', '.cr2', '.cr3', '.nef', '.dng', '.raf', '.rw2', '.orf', '.heic', '.heif'}
AUD = {'.mp3', '.wav', '.m4a', '.flac', '.aac', '.aif', '.aiff'}
COLS = [
    'section',
    'start',
    'source',
    'in',
    'speed',
    'zoom',
    'cx',
    'cy',
    'fit',
    'dissolve',
    'sound_db',
    'sound_lead',
    'sound_tail',
    'music_db',
    'tags',
    'what',
]
BRIEF = {
    "title": "",
    "event": "",
    "date": "",
    "audience": "family only",
    "story_in_one_line": "",
    "length_seconds": 180,
    "size": [1920, 1080],
    "fps": "30000/1001",
    "song_mood": "",
    "song": "",
    "song_approved": "",
    "song_loudness": -16,
    "sound": {"lead": 0.8, "tail": 2.4, "music_end": 5.0, "own_ending": "auto", "duck": 8.0, "voice_over": 8.0},
    "title_card": {"lines": [], "side": "left", "height": None, "size": 1.0, "seconds": 6.0, "font": ""},
    "opening_title": {
        "on": False,
        "lines": [],
        "seconds": 5.0,
        "side": "left",
        "height": None,
        "size": 1.0,
        "color": "light",
        "font": "",
    },
    "people": [{"tag": "HERO", "who": "", "want": "more", "seconds": None, "share": ""}],
    "more_footage": "",
    "photos": {"use": "", "about": None, "kind": ""},
    "play_in_full": None,
    "must_have": [],
    "leave_out": [],
    "look": {
        "skin_luma": 0.535,
        "skin_hue": 47.5,
        "skin_chroma": 0.074,
        "skin_even": 0.8,
        "grain": 5,
        "glow": 0.16,
        "lighten_faces": False,
    },
    "film_look": {"name": "", "warmth": 0.0, "fade": 0.0, "shadows": 0.0, "color": 0.0},
    "sensitive": "Frame faces, not chests. Cut at the collar, or go wide enough to show the whole outfit.",
}


def die(m):
    sys.exit('STOP: ' + m)


def jload(p, d=None):
    return json.load(open(p)) if os.path.exists(p) else d


def jsave(o, p):
    t = p + '.part'
    json.dump(o, open(t, 'w'), indent=1)
    os.replace(t, p)


def run(c, **k):
    return subprocess.run(c, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **k)


FOLDER, OLD = '_memontage', '_highlight'  # projects made before v2.6 are in _highlight, and they stay there


class Proj:
    def __init__(s, d):
        d = os.path.abspath(d)
        s.d = next(
            (
                x
                for x in (d, os.path.join(d, FOLDER), os.path.join(d, OLD), os.path.dirname(d))
                if os.path.exists(os.path.join(x, 'project.json'))
            ),
            d,
        )
        s.cfg = jload(os.path.join(s.d, 'project.json'))
        if s.cfg is None:
            die('no project.json in ' + s.d + '. Run "hl.py new DROP" first, or add --project DIR.')
        zone(s.cfg.get('tz'))
        s.v2 = s.cfg.get('color') == 2  # projects from before v2.4 keep their colour until grade --redo
        s.use(jload(s.p('brief.json'), {}))
        s.media = jload(s.p('log', 'media.json'), {})
        s.cache = os.path.join(
            os.environ.get('HL_CACHE') or os.path.join(os.path.expanduser('~'), '.cache', 'highlight'), s.cfg['id']
        )
        os.makedirs(s.cache, exist_ok=True)  # one cache per project: cameras reuse file names

    def use(s, raw):  # the settings of the film, from brief.json or from the copy saved with an older version
        s.raw = raw
        s.brief = {**BRIEF, **s.raw}
        s.look = {**BRIEF['look'], **s.brief.get('look', {})}
        # projects from before v2.7 have no duck and no voice_over, so their music stays at one level
        s.snd = {**BRIEF['sound'], 'duck': 0, 'voice_over': 0, **s.raw.get('sound', {})}
        s.W, s.H = s.brief['size']
        s.flook = {**BRIEF['film_look'], **s.brief.get('film_look', {})}
        s.fps = Fraction(s.brief['fps'])

    def p(s, *a):
        q = os.path.join(s.d, *a)
        os.makedirs(os.path.dirname(q), exist_ok=True)
        return q

    def src(s, k):
        if k in s.media:
            return s.media[k]
        near = [q for q in s.media if k.lower() in q.lower()][:6]
        die(
            f'"{k}" is not in the log. '
            + ('Did you mean: ' + ', '.join(near) + '?' if near else 'Names are in the first column of log/clips.csv.')
        )

    def name(s, k):  # Excel turns 00020 into 20
        if k in s.media or not k.isdigit():
            return k
        q = [x for x in s.media if x.isdigit() and int(x) == int(k)]
        return q[0] if len(q) == 1 else k

    def path(s, m):
        return os.path.normpath(os.path.join(s.d, s.cfg['root'], m['file']))

    def song(s):
        f = s.brief.get('song')
        return os.path.normpath(os.path.join(s.d, f)) if f else ''

    def song_id(s):
        f = s.song()
        return (
            f"{s.brief['song']} ({os.path.getsize(f)} bytes)" if f and os.path.exists(f) else ''
        )  # another song, or another edit of it, needs a new yes

    def song_ok(s):
        return not s.song() or s.brief.get('song_approved') == s.song_id()


def ts(v):
    v = str(v).strip()
    if ':' in v:
        a = v.split(':')
        return sum(float(x) * 60**i for i, x in enumerate(reversed(a)))
    return float(v)


def mmss(t):
    return '%d:%04.1f' % (t // 60, t % 60)


# ---------- probe ----------
def heic():  # pi-heif only reads. pillow-heif also carries a GPL encoder that is not needed here, so it is only the fallback
    try:
        import pi_heif as h
    except ImportError:
        import pillow_heif as h
    h.register_heif_opener()


def probe(f):
    ext = os.path.splitext(f)[1].lower()
    st = os.stat(f)
    o = dict(
        kind='still' if ext in IMG | RAW else 'video' if ext in VID else 'song', size=st.st_size, taken=st.st_mtime
    )
    if o['kind'] == 'still':
        o['cam'] = os.path.basename(os.path.dirname(f))
        try:
            from PIL import Image

            if ext in ('.heic', '.heif'):
                heic()
            im = Image.open(f)
            e = im.getexif()
            o['cam'] = str(e.get(272) or o['cam']).strip('\0 ')
            w, h = im.size
            o.update({} if ext in RAW else dict(w=h, h=w) if e.get(274, 1) in (5, 6, 7, 8) else dict(w=w, h=h))
            d = e.get_ifd(0x8769).get(36867) or e.get(306)
            if d:
                o['taken'] = time.mktime(time.strptime(d[:19], '%Y:%m:%d %H:%M:%S'))
        except Exception:
            pass
        return o
    q = run(['ffprobe', '-v', 'error', '-print_format', 'json', '-show_format', '-show_streams', f])
    j = json.loads(q.stdout or b'{}')
    S = j.get('streams', [])
    v = next((x for x in S if x['codec_type'] == 'video' and not x.get('disposition', {}).get('attached_pic')), None)
    o['dur'] = float(j.get('format', {}).get('duration') or 0)
    au = [x for x in S if x['codec_type'] == 'audio']
    o['audio'] = bool(au)
    o.update(dict(adur=float(au[0]['duration'])) if au and au[0].get('duration') else {})
    if o['kind'] == 'video':
        if not v or o['dur'] < 0.2:
            return (q.stderr.decode().strip().splitlines() or ['no picture inside'])[0][-160:]
        w, h = v['width'], v['height']
        rot = next(
            (abs(int(float(q['rotation']))) for q in v.get('side_data_list', []) if 'rotation' in q),
            abs(int(v.get('tags', {}).get('rotate', 0))),
        )
        o['w'], o['h'] = (h, w) if rot % 180 == 90 else (w, h)
        o['fps'] = round(float(Fraction(v['avg_frame_rate'])) if v['avg_frame_rate'] != '0/0' else 30.0, 3)
        if 'field_order' in v and v['field_order'] in ('tt', 'bb', 'tb', 'bt'):
            o['interlaced'] = True
        if v.get('color_transfer') in ('arib-std-b67', 'smpte2084'):
            o['hdr'] = v['color_transfer']
        o['full'] = (
            [v.get('color_space', '') or '', v.get('color_primaries', '') or '']
            if v.get('color_range') == 'pc' or v.get('pix_fmt', '').startswith('yuvj')
            else None
        )
        o['cam'] = j['format'].get('tags', {}).get('com.apple.quicktime.model') or os.path.basename(os.path.dirname(f))
        t = {**v.get('tags', {}), **j['format'].get('tags', {})}.get('creation_time')
        if t:
            try:
                import calendar

                o['taken'] = calendar.timegm(time.strptime(t[:19], '%Y-%m-%dT%H:%M:%S'))
            except ValueError:
                pass
    return o


DONE = {
    'edit',
    'edits',
    'export',
    'exports',
    'render',
    'renders',
    'final',
    'finals',
    'output',
    'outputs',
    'proxy',
    'proxies',
}


def zone(z):  # phone video stores UTC and photos store local time, so without the event's zone they sort hours apart
    if z:
        try:
            import zoneinfo

            zoneinfo.ZoneInfo(z)
        except Exception:
            die(f'"{z}" is not a time zone name. Example: America/New_York')
        os.environ['TZ'] = z
        hasattr(time, 'tzset') and time.tzset()


def install(d):
    """Puts a copy of the tools inside the project, so a film can always be made again with the version that made it."""
    t = os.path.join(d, '_kit' if os.path.basename(d) == OLD else 'tools')
    if os.path.realpath(HERE) == os.path.realpath(t):
        return
    if os.path.exists(os.path.join(t, 'hl.py')):
        there = re.search(r"^VERSION ?= ?'(.+?)'", open(os.path.join(t, 'hl.py'), encoding='utf-8').read(), re.M)
        there = there[1] if there else 'unknown'
        if there != VERSION:
            print(f'NOTE: {t} holds version {there}, this is {VERSION}. Nothing was replaced.')
        return
    os.makedirs(t, exist_ok=True)
    for f in sorted(os.listdir(HERE)):
        if f.endswith(('.py', '.onnx', '.txt')):
            shutil.copyfile(os.path.join(HERE, f), os.path.join(t, f))
    print(f'Tools {VERSION} installed in {t}')


def cmd_new(a):
    drops = [os.path.abspath(os.path.expanduser(x)) for x in a.drop]
    for x in drops:
        if not os.path.exists(x):
            die('not found: ' + x)
    base = drops[0] if os.path.isdir(drops[0]) else os.path.dirname(drops[0])
    d = os.path.abspath(a.project or base)
    if (
        not os.path.exists(os.path.join(d, 'project.json'))
        and os.path.basename(d) not in (FOLDER, OLD)
        and (not a.project or os.path.isdir(d) and os.listdir(d))
    ):
        # pointing at the event folder finds the project inside it, also an older one
        old = os.path.exists(os.path.join(d, OLD, 'project.json')) and not os.path.exists(
            os.path.join(d, FOLDER, 'project.json')
        )
        d = os.path.join(d, OLD if old else FOLDER)
    os.makedirs(d, exist_ok=True)
    install(d)
    had = (jload(os.path.join(d, 'project.json')) or {}).get('tz')
    zone(a.tz or had)
    cfg = jload(os.path.join(d, 'project.json')) or dict(
        id=hashlib.md5(f'{d}{time.time()}'.encode()).hexdigest()[:10],
        root=os.path.relpath(os.path.commonpath([x if os.path.isdir(x) else os.path.dirname(x) for x in drops]), d),
        drops=[],
        made=time.strftime('%Y-%m-%d'),
        color=2,
    )
    root = os.path.normpath(os.path.join(d, cfg['root']))
    F = []  # paths are kept relative, so the event folder can move
    cfg['tz'] = a.tz or had
    left = {}
    for x in drops:
        if os.path.isfile(x):
            F.append(x)
            continue
        for r, ds, fs in os.walk(x):
            ds[:] = sorted(
                q
                for q in ds
                if q[0] not in '._' and not os.path.exists(os.path.join(r, q, 'project.json')) and q not in a.skip
            )
            for q in [q for q in ds if q.lower() in DONE and q not in a.include]:
                ds.remove(q)
                left[os.path.relpath(os.path.join(r, q), x)] = sum(
                    os.path.splitext(f)[1].lower() in VID | IMG | RAW
                    for _, _, g in os.walk(os.path.join(r, q))
                    for f in g
                )
            F += [os.path.join(r, f) for f in sorted(fs) if f[0] != '.']
    F = [f for f in dict.fromkeys(F) if os.path.splitext(f)[1].lower() in VID | IMG | RAW | AUD]
    if not F:
        die(
            'no video, photo or music files found in '
            + ', '.join(drops)
            + (f". Skipped: {', '.join(left)}. Add --include NAME to use one" if left else '')
        )
    old = jload(os.path.join(d, 'log', 'media.json'), {})
    again = [k for k, m in old.items() if m.pop('bad', None)]
    if a.tz and a.tz != had:
        for m in old.values():
            if m['kind'] == 'still' and os.path.exists(os.path.join(root, m['file'])):
                m['taken'] = probe(os.path.join(root, m['file']))['taken']
    have = {m['file']: k for k, m in old.items()}
    M = dict(old)
    new = sorted(
        (f for f in F if os.path.relpath(f, root) not in have), key=lambda f: os.path.splitext(f)[1].lower() in RAW
    )
    bad = []
    twins = []
    live = []
    stem = lambda f: os.path.splitext(f)[0]
    heic = {stem(f) for f in F if os.path.splitext(f)[1].lower() in IMG | RAW}
    with ThreadPoolExecutor(8) as ex:
        P = list(ex.map(probe, new))
    for f, o in zip(new, P):
        if isinstance(o, str):
            bad.append(f + ': ' + o)
            continue
        rel = os.path.relpath(f, root)
        k = stem(os.path.basename(f))
        ext = os.path.splitext(f)[1].lower()
        if (
            ext in RAW
            and k in M
            and M[k]['kind'] == 'still'
            and (stem(M[k]['file']) == stem(rel) or abs(M[k]['taken'] - o['taken']) < 2)
        ):
            twins.append(k)
            continue  # RAW or HEIC twin of a JPEG
        if ext == '.mov' and stem(f) in heic and o.get('dur', 9) < 4 and f not in drops:
            live.append(k)
            continue  # the moving half of an iPhone Live Photo
        q = os.path.normpath(f).split(os.sep)
        n = 1
        while k in M:
            n += 1
            k = '/'.join(q[-n:])  # same name on another card: add folders until it is unique, never replace
        o['file'] = rel
        M[k] = o
    os.makedirs(os.path.join(d, 'log'), exist_ok=True)
    jsave(M, os.path.join(d, 'log', 'media.json'))
    cfg['drops'] = list(dict.fromkeys(cfg['drops'] + [os.path.relpath(x, d) for x in drops]))
    jsave(cfg, os.path.join(d, 'project.json'))
    if not os.path.exists(
        os.path.join(d, 'brief.json')
    ):  # film speed follows the footage: 25 fps clips in a 29.97 film judder
        c = {}
        for m in M.values():
            if m['kind'] == 'video':
                q = (
                    '25'
                    if any(abs(m['fps'] - x) < 0.1 for x in (25, 50, 100))
                    else '24000/1001' if abs(m['fps'] - 24) < 0.1 else '30000/1001'
                )
                c[q] = c.get(q, 0) + m['dur']
        jsave({**BRIEF, 'fps': max(c, key=c.get) if c else BRIEF['fps']}, os.path.join(d, 'brief.json'))
    n = lambda k: [m for m in M.values() if m['kind'] == k]
    V = n('video')
    print(
        f"Project: {d}\n{len(V)} videos ({sum(m['dur'] for m in V)/60:.0f} min), {len(n('still'))} photos, {len(n('song'))} songs. New this time: {len(new)-len(bad)-len(twins)-len(live)}"
    )
    if twins:
        print(f'   {len(twins)} RAW or HEIC copies skipped, the JPEG is used')
    if live:
        print(f'   {len(live)} Live Photo clips skipped. To use one, run new again with that .MOV file')
    cams = {}
    for m in V:
        c = f"{m['cam']} {m['w']}x{m['h']} {m['fps']:g}fps" + (' HDR' if m.get('hdr') else '')
        cams[c] = cams.get(c, 0) + 1
    for c, k in sorted(cams.items(), key=lambda x: -x[1]):
        print('  ', k, 'x', c)
    for b in bad:
        print('   UNREADABLE, tell the user:', b)
    for q, c in left.items():
        print(
            f'   Skipped folder "{q}" ({c} files), it looks like finished work. If it is raw footage, run new again with --include "{os.path.basename(q)}"'
        )
    if again:
        print('   Will try again, unreadable last time:', ', '.join(again))
    W = sorted(m['taken'] for m in M.values() if m['kind'] != 'song')
    f = lambda s: time.strftime('%Y-%m-%d %H:%M', time.localtime(s))
    W and print(
        f"Filmed {f(W[0])} to {f(W[-1])}, time zone {cfg['tz'] or 'NOT SET. Photos and phone clips may sort hours apart. Run new again with --tz, for example --tz America/New_York'}"
    )
    print('Next: hl.py log')


# ---------- log ----------
_D = None
SURE = 0.88  # food, wheels and stones score up to about .85 and are often as wide as tall. Clear faces score .88 or more. Measured on real footage


def faces(im, minw=18, sure=False):
    global _D
    if _D is None:
        _D = cv2.FaceDetectorYN.create(os.path.join(HERE, 'face_model.onnx'), '', (320, 320), 0.6)
    h, w = im.shape[:2]
    _D.setInputSize((w, h))
    _, F = _D.detect(im)
    return (
        []
        if F is None
        else [
            [
                *(q[:4] / np.array([w, h, w, h])).round(4).tolist(),
                round(float(np.hypot(q[10] - q[12], q[11] - q[13]) / q[2]), 2),
            ]
            for q in F
            if q[2] >= minw and (not sure or q[14] >= SURE and q[3] >= 1.05 * q[2])
        ]
    )


def still(P, m, maxw=4200):
    f = P.path(m)
    ext = os.path.splitext(f)[1].lower()
    if ext in RAW:
        j = os.path.join(P.cache, 'raw_' + hashlib.md5(f.encode()).hexdigest()[:10] + '.jpg')
        if not os.path.exists(j):
            if ext in ('.heic', '.heif'):
                if shutil.which('sips'):
                    run(['sips', '-s', 'format', 'jpeg', f, '--out', j])
                else:
                    try:
                        heic()
                        from PIL import Image

                        q = Image.open(f)
                        q.convert('RGB').save(j, quality=94, icc_profile=q.info.get('icc_profile'))
                    except ImportError:
                        die('HEIC photos need "pip install pi-heif" here, or export them as JPEG.')
            else:
                try:
                    import rawpy

                    cv2.imwrite(j, rawpy.imread(f).postprocess(use_camera_wb=True)[:, :, ::-1], [1, 94])
                except ImportError:  # no RAW developer: use the largest preview the camera stored inside the file
                    b = open(f, 'rb').read()
                    best = b''
                    for q in re.finditer(b'\xff\xd8\xff', b):
                        e = b.find(b'\xff\xd9', q.start())
                        while 0 < e and e - q.start() < 200000 and b.find(b'\xff\xd9', e + 2) > 0:
                            e = b.find(b'\xff\xd9', e + 2)
                        if e > 0 and e - q.start() > len(best):
                            best = b[q.start() : e + 2]
                    if not best:
                        raise ValueError('cannot read this RAW file. Run "pip install rawpy" or export a JPEG')
                    open(j, 'wb').write(best)
        f = j
    im = cv2.imread(f)
    if im is None:
        raise ValueError('cannot read this photo')
    try:  # iPhone photos are Display P3; without this they look slightly dull
        from PIL import Image, ImageCms
        import io

        icc = Image.open(f).info.get('icc_profile')
        if icc and b's\0R\0G\0B' not in icc and b'sRGB' not in icc:
            im = np.array(
                ImageCms.profileToProfile(
                    Image.fromarray(im[:, :, ::-1]),
                    ImageCms.ImageCmsProfile(io.BytesIO(icc)),
                    ImageCms.createProfile('sRGB'),
                )
            )[:, :, ::-1].copy()
    except Exception:
        pass
    if im.shape[1] > maxw:
        im = cv2.resize(im, None, fx=maxw / im.shape[1], fy=maxw / im.shape[1], interpolation=cv2.INTER_AREA)
    return im


def develop(P, M):  # RAW developing stays in the main process, its library can hang inside worker processes
    B = {}
    for m in M:
        if m['kind'] == 'still' and os.path.splitext(m['file'])[1].lower() in RAW:
            try:
                still(P, m)
            except Exception as e:
                B[m['file']] = str(e)[:120]
    return B


_Z = None


def pre_vf(
    m, small='', hdr=True
):  # interlace first, then shrink, then phone HDR: converting full 4K frames is about six times slower
    global _Z
    v = []
    if m.get('interlaced'):
        v.append('yadif=1')
    if small:
        v.append(small)
    if not hdr:
        return v
    if m.get('hdr') or m.get('full'):
        if _Z is None:
            _Z = b' zscale ' in run(['ffmpeg', '-hide_banner', '-filters']).stdout
        if m.get('full') and not m.get(
            'hdr'
        ):  # full range (and often P3 colour) into the same standard as camera clips, while reading. The original is not touched
            cs, pr = m['full']
            mt = '709' if cs == 'bt709' else '2020_ncl' if cs.startswith('bt2020') else '170m'
            pi = {'smpte432': 'smpte432', 'bt2020': '2020'}.get(pr)
            if _Z and pi:
                v.append(f'zscale=rin=full:min={mt}:tin=709:pin={pi}:r=limited:m=709:t=709:p=709,format=yuv420p')
            else:
                v.append(
                    f"scale=in_range=full:out_range=limited:in_color_matrix={'bt709' if mt=='709' else 'bt2020' if mt[:4]=='2020' else 'bt601'}:out_color_matrix=bt709,format=yuv420p"
                )
            v.append('setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709')
        elif _Z:
            v.append(
                'zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p'
            )
    return v


def seek(P, m, t):  # AVCHD cameras need a run-up to decode cleanly
    pre = 6.0 if m['file'].lower().endswith(('.mts', '.m2ts')) else 1.0
    a = max(0, t - pre)
    return ['-ss', f'{a:.4f}', '-i', P.path(m)], t - a


LF = 12


def shake_of(D):  # D: 1920-wide pixel moves per frame at LF fps; returns high-passed path
    X = np.cumsum(D, 0)
    s = LF * 0.35
    r = int(3 * s)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / s) ** 2)
    k /= k.sum()
    return np.stack([c - np.convolve(np.pad(c, r, mode='edge'), k, 'valid') for c in X.T], 1)


PART = 10  # seconds. Long clips are logged in parts and each part is saved, so a call that is cut off can be repeated


def nparts(m):
    return max(1, int(np.ceil((m['dur'] - 0.5) / PART)))


def pfile(P, k, j):
    return os.path.join(tdir(P, k), f'part_{j:04d}.json')


def log_part(a):
    P, k, m, j = a
    out = tdir(P, k)
    os.makedirs(out, exist_ok=True)
    w = 640
    h = int(round(w * m['h'] / m['w'] / 2) * 2)
    cv2.setNumThreads(1)
    s, o = seek(P, m, j * PART)
    last = j == nparts(m) - 1
    L = PART + (1 if last else 0)
    lim = L * LF
    p = subprocess.Popen(
        ['ffmpeg', '-v', 'quiet', '-threads', '2']
        + s
        + [
            '-an',
            '-t',
            f'{o+L:.3f}',
            '-vf',
            ','.join([f'trim=start={o:.4f}', 'setpts=PTS-STARTPTS'] + pre_vf(m, f'fps={LF},scale={w}:{h}')),
            '-f',
            'rawvideo',
            '-pix_fmt',
            'bgr24',
            '-',
        ],
        stdout=subprocess.PIPE,
        bufsize=w * h * 6,
    )
    D = []
    F = []
    prev = None
    i = 0
    win = None
    n = w * h * 3
    while i < lim:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        f = np.frombuffer(b, np.uint8).reshape(h, w, 3)
        g = cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (w // 2, h // 2), interpolation=cv2.INTER_AREA).astype(
            np.float32
        )
        if win is None:
            win = cv2.createHanningWindow((g.shape[1], g.shape[0]), cv2.CV_32F)
        D.append((0, 0) if prev is None else tuple(v * 1920 / (w / 2) for v in cv2.phaseCorrelate(prev, g, win)[0]))
        prev = g
        if i % (LF // 2) == 0:
            q = faces(f)
            big = max(q, key=lambda z: z[3]) if q else None
            roi = (
                g
                if big is None
                else g[
                    int(max(0, big[1]) * h / 2) : int((big[1] + big[3]) * h / 2) + 1,
                    int(max(0, big[0]) * w / 2) : int((big[0] + big[2]) * w / 2) + 1,
                ]
            )
            F.append(
                dict(
                    t=round(j * PART + i / LF, 2),
                    faces=q,
                    sharp=round(float(cv2.Laplacian(roi, cv2.CV_32F).var()), 1) if roi.size > 50 else 0,
                    luma=round(float(g.mean())),
                )
            )
            cv2.imwrite(f'{out}/{j*PART*2+i//(LF//2):05d}.jpg', f, [1, 82])
        i += 1
    p.stdout.close()
    p.wait()
    if not last and F:
        D += [(0, 0)] * (lim - len(D))
    jsave(dict(D=D, F=F), pfile(P, k, j))
    return k


def log_video(a):  # joins the parts and scores every window
    P, k, m = a
    out = tdir(P, k)
    Q = [jload(pfile(P, k, j)) for j in range(nparts(m))]
    F = []
    D = []
    loud = []
    for j, q in enumerate(Q):
        if len(F) < j * PART * 2:
            break  # nothing after a hole: the clip is damaged or shorter than it says
        F += q['F']
        D += q['D']
    if not F:
        raise ValueError('no pictures could be decoded')
    if m.get('audio'):
        x = (
            np.frombuffer(
                run(
                    ['ffmpeg', '-v', 'quiet', '-i', P.path(m), '-vn', '-ac', '1', '-ar', '8000', '-f', 's16le', '-']
                ).stdout,
                np.int16,
            ).astype(np.float32)
            / 32768
        )
        c = len(x) // 4000
        if c:
            e = 20 * np.log10(np.sqrt((x[: c * 4000].reshape(c, 4000) ** 2).mean(1)) + 1e-5)
            md = np.median(e)
            loud = [[round(j / 2, 1), round(float(e[j]), 1)] for j in np.argsort(-e)[:4] if e[j] > md + 5]
    D = np.array(D or [(0, 0)])
    X = shake_of(D)
    W = []
    L = int(2.2 * LF)
    step = LF // 2
    for s in range(0, max(1, len(X) - L + 1), step):
        q = [f for f in F if s / LF <= f['t'] <= (s + L) / LF]
        big = [max(f['faces'], key=lambda z: z[3]) for f in q if f['faces']]
        W.append(
            dict(
                t=round(s / LF, 2),
                shake=round(float(np.sqrt((X[s : s + L] ** 2).sum(1).mean()))),
                pan=round(float(np.abs(D[s : s + L].sum(0)).max())),
                face=round(float(np.median([b[3] for b in big])), 2) if big else 0,
                mouth=round(float(np.median([b[4] for b in big])), 2) if big else 0,
                seen=round(len(big) / max(1, len(q)), 1),
                sharp=round(float(np.median([f['sharp'] for f in q])), 0) if q else 0,
            )
        )
    r = dict(frames=F, windows=W, loud=loud)
    jsave(r, os.path.join(out, 'log.json'))
    return k


def log_still(a):
    P, k, m = a
    out = os.path.join(P.cache, 'th', hashlib.md5(f"{k}{P.media[k]['size']}".encode()).hexdigest()[:10])
    os.makedirs(out, exist_ok=True)
    im = still(P, m, 1600)
    h, w = im.shape[:2]
    s = 640 / max(h, w)
    t = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    cv2.imwrite(out + '/00000.jpg', t, [1, 85])
    jsave(
        dict(
            frames=[
                dict(
                    t=0,
                    faces=faces(cv2.resize(im, None, fx=min(1, 1000 / w), fy=min(1, 1000 / w))),
                    sharp=0,
                    luma=round(float(t.mean())),
                )
            ],
            wh=still(P, m, 9000).shape[1::-1],
        ),
        out + '/log.json',
    )
    return k


def safe(a):
    fn, P, k, *x = a
    try:
        fn((P, k, *x))
        return k, None
    except Exception as e:
        return k, str(e)[:120] or type(e).__name__


def tdir(P, k):
    return os.path.join(P.cache, 'th', hashlib.md5(f"{k}{P.media[k]['size']}".encode()).hexdigest()[:10])


def lg(P, k):
    return jload(os.path.join(tdir(P, k), 'log.json'))


def pool(fn, jobs, budget, n, thread=False):
    t0 = time.time()
    done = 0
    it = iter(jobs)
    R = []
    with (
        ThreadPoolExecutor(n) if thread else ProcessPoolExecutor(n, mp_context=multiprocessing.get_context('spawn'))
    ) as ex:  # spawn: forked workers can lock up with OpenCV
        run_ = set()

        def add():
            if time.time() - t0 < budget:
                j = next(it, None)
                if j is not None:
                    run_.add(ex.submit(fn, j))

        for _ in range(n):
            add()
        while run_:
            d, _ = wait(run_, return_when=FIRST_COMPLETED)
            for f in d:
                run_.discard(f)
                R.append(f.result())
                add()
    return R


def text(im, s, x=5, y=16, c=(0, 255, 255), z=0.45):
    cv2.putText(im, s, (x, y), 0, z, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(im, s, (x, y), 0, z, c, 1, cv2.LINE_AA)


def tile(cells, cols, cw, ch, out, per=None):
    per = per or len(cells)
    fs = []
    for pg in range(0, len(cells), per):
        C = cells[pg : pg + per]
        sh = np.full((-(-len(C) // cols) * ch, cols * cw, 3), 24, np.uint8)
        for i, (im, s, hi) in enumerate(C):
            if im is None:
                continue
            k = min((cw - 3) / im.shape[1], (ch - 3) / im.shape[0])
            q = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
            text(q, s, c=(0, 255, 255) if hi else (255, 255, 255))
            y, x = i // cols * ch, i % cols * cw
            sh[y : y + q.shape[0], x : x + q.shape[1]] = q
        f = out % (pg // per + 1)
        cv2.imwrite(f, sh, [1, 82])
        fs.append(f)
    return fs


def cmd_log(a):
    P = Proj(a.project)
    need = lambda: [
        (P, k, m)
        for k, m in sorted(P.media.items(), key=lambda x: x[1]['taken'])
        if m['kind'] != 'song' and not m.get('bad') and not os.path.exists(os.path.join(tdir(P, k), 'log.json'))
    ]

    def go(fn, T):
        for k, e in pool(safe, [(fn,) + t for t in T], a.budget, a.jobs):
            if e:
                P.media[k]['bad'] = e
                print('UNREADABLE, tell the user:', P.media[k]['file'], '-', e)

    t0 = time.time()
    vids = [t for t in need() if t[2]['kind'] == 'video']
    todo = [t + (j,) for t in vids for j in range(nparts(t[2])) if not os.path.exists(pfile(P, t[1], j))]
    go(log_part, todo)
    a.budget -= time.time() - t0
    go(
        log_video,
        [
            t
            for t in need()
            if t[2]['kind'] == 'video' and all(os.path.exists(pfile(P, t[1], j)) for j in range(nparts(t[2])))
        ],
    )
    todo = sum(
        not os.path.exists(pfile(P, t[1], j)) for t in need() if t[2]['kind'] == 'video' for j in range(nparts(t[2]))
    )
    if not any(t[2]['kind'] == 'video' for t in need()):
        B = develop(P, [t[2] for t in need()])
        for k, m in P.media.items():
            if m['file'] in B:
                m['bad'] = B[m['file']]
                print('UNREADABLE, tell the user:', m['file'], '-', m['bad'])
        go(log_still, need())
    jsave(P.media, P.p('log', 'media.json'))
    tot = sum(m['kind'] != 'song' and not m.get('bad') for m in P.media.values())
    left = len(need())
    print(
        f'{tot-left} of {tot} files logged.'
        + (f' About {todo*PART/60:.1f} minutes of video still to watch.' if todo else '')
    )
    if left:
        print('Run the same command again to continue.')
        return
    ch = False
    for k, m in P.media.items():
        if (
            m['kind'] == 'still'
            and not m.get('bad')
            and (os.path.splitext(m['file'])[1].lower() in RAW or 'w' not in m)
        ):
            m['w'], m['h'] = lg(P, k)['wh']
            ch = True
    if ch:
        jsave(P.media, P.p('log', 'media.json'))
    rows = []
    V = []
    S = []
    for k, m in sorted(P.media.items(), key=lambda x: x[1]['taken']):
        if m['kind'] == 'song' or m.get('bad'):
            continue
        L = lg(P, k)
        d = tdir(P, k)
        when = time.strftime('%Y-%m-%d %H:%M', time.localtime(m['taken']))
        if m['kind'] == 'still':
            S.append((cv2.imread(d + '/00000.jpg'), k, True))
            rows.append([k, 'still', '', when, f"{m['w']}x{m['h']}", len(L['frames'][0]['faces']), '', '', ''])
            continue
        n = len(L['frames'])
        st = max(1, round(m['dur'] / 12)) if m['dur'] > 8 else 0.5
        t = 0.0
        while t < m['dur'] - 0.1:
            i = min(n - 1, int(round(t * 2)))
            V.append((cv2.imread(f'{d}/{i:05d}.jpg'), f'{k} {t:g}s', t == 0))
            t += st
        while len(V) % 8:
            V.append((None, '', 0))
        B = []  # steady windows with the best face first, no overlaps
        for w in sorted(
            L['windows'],
            key=lambda w: -(
                min(w['face'], 0.35) * 3 * w['seen']
                + 0.25 * min(w['mouth'], 1)
                + min(w['sharp'], 150) / 600
                - min(w['shake'], 60) / 45
            ),
        ):
            if all(abs(w['t'] - b['t']) >= 2.2 for b in B):
                B.append(w)
            if len(B) == 4:
                break
        rows.append(
            [
                k,
                'video',
                round(m['dur'], 1),
                when,
                f"{m['w']}x{m['h']} {m['fps']:g}",
                max((len(f['faces']) for f in L['frames']), default=0),
                ' | '.join(f"{w['t']:g}s shake {w['shake']} face {w['face']:.2f}" for w in B),
                ' '.join(f'{x[0]:g}s' for x in L['loud']),
                round(np.median([w['shake'] for w in L['windows']])) if L['windows'] else '',
            ]
        )
    with open(P.p('log', 'clips.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(
            [
                'source',
                'kind',
                'seconds',
                'taken',
                'format',
                'most_faces',
                'best_windows',
                'loud_moments',
                'typical_shake',
            ]
        )
        w.writerows(rows)
    os.makedirs(P.p('log', 'sheets') + '/', exist_ok=True)
    fs = tile(V, 8, 250, 144, P.p('log', 'sheets', 'video_%02d.jpg'), 104) + tile(
        S, 8, 250, 170, P.p('log', 'sheets', 'photos_%02d.jpg'), 88
    )
    print('Wrote log/clips.csv and', len(fs), 'sheets in log/sheets. Look at every sheet before planning.')
    n = len(photos(P))
    if n and not wants(P):
        print(
            f'Photos: {n} usable. Ask at stop 1: "Do you want photos in the film?" If yes: roughly how many, and posed, candid or both?'
        )
    elif not n:
        print('Photos: none. Skip the photos question.')
    if any(m['kind'] == 'video' for m in P.media.values()) and P.brief.get('play_in_full') is None:
        print('Ask at stop 1: must any clip play in full?')


def photos(P):  # every photo that opens. A soft photo counts too, because many good family photos are not sharp
    return [k for k, m in P.media.items() if m['kind'] == 'still' and not m.get('bad')]


def wants(P):  # what the user said about photos: 'yes', 'no' or ''
    v = (P.brief.get('photos') or {}).get('use')
    v = {True: 'yes', False: 'no'}.get(v, str(v or '').strip().lower())
    return 'yes' if v.startswith('y') else 'no' if v.startswith('n') else ''


def cmd_look(a):  # close look at chosen moments
    P = Proj(a.project)
    C = []
    for s in a.spans:
        k, _, r = s.rpartition('@') if '@' in s else (s, '', '')
        k = P.name(k)
        m = P.src(k)
        L = lg(P, k)
        x = [ts(v) for v in r.split('-')] if r else [0, m.get('dur', 0)]
        t = x[0]
        if not L:
            die('the thumbnails are gone (the cache was cleared). Run "hl.py log" again.')
        while t <= (x[1] if len(x) > 1 else x[0]) + 0.01:
            C.append(
                (cv2.imread(f"{tdir(P,k)}/{min(len(L['frames'])-1,int(round(t*2))):05d}.jpg"), f'{k} {t:g}s', t == x[0])
            )
            t += 0.5
    print(
        '\n'.join(
            tile(
                C,
                7,
                285,
                164 if all(c[0] is None or c[0].shape[1] >= c[0].shape[0] for c in C) else 380,
                P.p('log', 'look_%02d.jpg'),
                84,
            )
        )
    )


# ---------- song ----------
def cmd_song(a):
    P = Proj(a.project)
    if a.approve:
        if not P.song_id():
            die('there is no song to approve yet. Run hl.py song FILE first.')
        B = jload(P.p('brief.json'))
        B['song_approved'] = P.song_id()
        jsave(B, P.p('brief.json'))
        print('Approved by the user:', B['song_approved'])
        return
    if not a.file:
        die('name the song file, or use --approve after the user has said yes.')
    f = (
        a.file
        if os.path.exists(a.file)
        else next(
            (
                P.path(m)
                for m in P.media.values()
                if m['kind'] == 'song' and os.path.basename(m['file']) == os.path.basename(a.file)
            ),
            None,
        )
        or P.path(P.src(a.file))
    )
    named = os.path.basename(f)
    sr = 22050
    g = lambda q: np.frombuffer(
        run(['ffmpeg', '-v', 'quiet', '-i', q, '-ac', '1', '-ar', str(sr), '-f', 'f32le', '-']).stdout, np.float32
    )

    def beats(x):
        hop = 512
        n = 2048
        fr = np.lib.stride_tricks.sliding_window_view(np.pad(x, n // 2), n)[::hop]
        S = np.concatenate(
            [np.abs(np.fft.rfft(fr[i : i + 2000] * np.hanning(n), axis=1))[:, :700] for i in range(0, len(fr), 2000)]
        )
        S = np.log1p(20 * S)
        o = np.maximum(np.diff(S, axis=0, prepend=S[:1]), 0).mean(1)
        o = (o - o.mean()) / (o.std() + 1e-9)
        fs = sr / hop
        ac = np.correlate(o, o, 'full')[len(o) - 1 :]
        lg_ = np.arange(int(fs * 60 / 180), int(fs * 60 / 70))
        per = lg_[np.argmax(ac[lg_] * np.exp(-0.5 * (np.log2(60 * fs / lg_ / 120) / 0.6) ** 2))]
        C = o.copy()
        B = np.full(len(o), -1)
        for i in range(per, len(o)):
            j = np.arange(max(0, i - 2 * per), i - per // 2)
            sc = C[j] - 90 * np.log((i - j) / per) ** 2
            b = int(np.argmax(sc))
            if sc[b] > 0:
                C[i] += sc[b]
                B[i] = j[b]
        i = len(C) - per + int(np.argmax(C[-per:]))
        q = []
        while i >= 0:
            q.append(i / fs)
            i = B[i]
        return np.array(q[::-1])

    x = g(f)
    d = len(x) / sr
    if a.order:
        b = beats(x)
        full = np.frombuffer(
            run(['ffmpeg', '-v', 'quiet', '-i', f, '-ac', '2', '-ar', '48000', '-f', 'f32le', '-']).stdout, np.float32
        ).reshape(-1, 2)
        near = lambda t: 0.0 if t <= 0.05 else d if t >= d - 0.3 else float(b[np.abs(b - t).argmin()]) - 0.05
        out = np.zeros((0, 2), np.float32)
        cf = 576
        pos = 0
        for s in a.order.split(','):
            u, v = s.split('-')
            u, v = near(ts(u)), near(d if v.strip() == 'end' else ts(v))
            q = full[max(0, int(u * 48000) - (cf if len(out) else 0)) : int(v * 48000)].copy()
            print(f'film {mmss(pos)} to {mmss(pos+v-u)} = song {mmss(u)} to {mmss(v)}')
            pos += v - u
            if len(out):
                r = np.linspace(0, 1, cf)[:, None]
                out[-cf:] = out[-cf:] * np.sqrt(1 - r) + q[:cf] * np.sqrt(r)
                q = q[cf:]
            out = np.vstack([out, q])
        n = 1
        while os.path.exists(P.p('music', f'song_edit_{n}.wav')):
            n += 1
        f = P.p('music', f'song_edit_{n}.wav')
        run(
            [
                'ffmpeg',
                '-v',
                'error',
                '-y',
                '-f',
                'f32le',
                '-ar',
                '48000',
                '-ac',
                '2',
                '-i',
                '-',
                '-c:a',
                'pcm_s24le',
                f,
            ],
            input=(out * min(1, 0.97 / np.abs(out).max())).astype(np.float32).tobytes(),
        )
        x = g(f)
        d = len(x) / sr
    b = beats(x)
    e = [
        20 * np.log10(np.sqrt((x[int(t * sr) : int((t + 4) * sr)] ** 2).mean()) + 1e-6) for t in np.arange(0, d - 1, 4)
    ]
    md = np.median(e)
    m = re.search(
        rb'I:\s+(-?[\d.]+) LUFS\s*\n\s*Threshold',
        run(['ffmpeg', '-hide_banner', '-i', f, '-vn', '-af', 'ebur128', '-f', 'null', '-']).stderr[-1500:],
    )
    lufs = float(m.group(1)) if m else -14.0
    jsave(
        dict(
            file=os.path.relpath(f, P.d),
            name=named,
            order=a.order or '',
            seconds=round(d, 2),
            bpm=round(60 / float(np.median(np.diff(b))), 1),
            lufs=lufs,
            beats=[round(float(q), 3) for q in b],
        ),
        P.p('music', 'song.json'),
    )
    B = jload(P.p('brief.json'))
    B['song'] = os.path.relpath(f, P.d)
    jsave(B, P.p('brief.json'))
    print(
        f"{os.path.basename(f)}: {mmss(d)}, about {60/np.median(np.diff(b)):.0f} BPM, {len(b)} beats, {lufs} LUFS\nEnergy every 4 s (louder = longer). Quiet dips suit tender moments, jumps suit reveals:"
    )
    for i, q in enumerate(e):
        print(f'  {mmss(i*4):>6} {"#"*int(np.clip(12+(q-md)*1.6,1,40))}')
    print(
        'Song approved by the user.'
        if Proj(a.project).song_ok()
        else 'Not approved yet. Ask the user, then run hl.py song --approve. A full render waits for it.'
    )


# ---------- timeline ----------
def rows(f):  # a comma typed inside "what" splits the row; put it back together
    R = []
    for r in csv.DictReader(open(f, encoding='utf-8-sig')):
        x = r.pop(None, None)
        if x and 'what' in r:
            r['what'] = ','.join([r['what'] or ''] + x).strip(', ')
        if any((v or '').strip() for v in r.values()):
            R.append(r)
    return R


def timeline(P, f=None):
    f = f or P.p('timeline.csv')
    if not os.path.exists(f):
        die('no timeline.csv yet. Columns: ' + ','.join(COLS) + '. The last row needs source END.')
    R = [{k: (v or '').strip() for k, v in r.items()} for r in rows(f)]
    lost = [c for c in ('start', 'source') if R and c not in R[0]]
    if lost:
        die('timeline.csv has no column called ' + ' or '.join(lost) + '. Columns: ' + ','.join(COLS))
    for i, r in enumerate(R):
        r['source'] = P.name(r['source'])
        for c in (
            'start',
            'in',
            'speed',
            'zoom',
            'cx',
            'cy',
            'dissolve',
            'sound_db',
            'sound_lead',
            'sound_tail',
            'music_db',
        ):
            try:
                [ts(x) for x in ((r.get(c) or '0').split(':') if c in ('cx', 'cy') else [r.get(c) or '0'])]
            except ValueError:
                die(f'row {i+1} ({r["source"]}): "{r[c]}" is not a number in column {c}.')
    if not R or R[-1]['source'].upper() != 'END':
        die('the last row of timeline.csv must have source END and the film length as start.')
    F = float(P.fps)
    E = [round(ts(r['start']) * F) for r in R]
    out = []
    for i, r in enumerate(R[:-1]):
        n = E[i + 1] - E[i]
        if n < 3:
            die(f"row {i+1} ({r['source']}): start times must go up. {r['start']} is followed by {R[i+1]['start']}.")
        m = P.src(r['source'])
        if m.get('bad'):
            die(f"row {i+1}: {r['source']} cannot be read ({m['bad']}).")
        sp = float(r.get('speed') or 1)
        r.update(
            id=f'{i+1:02d}',
            n=n,
            f0=E[i],
            t0=E[i] / F,
            d=n / F,
            m=m,
            sp=sp,
            tin=ts(r['in']) if r.get('in') else 0.0,
            xf=round(float(r.get('dissolve') or 0) * F) if i else 0,
            z=float(r['zoom']) if r.get('zoom') else 1.0,
        )
        out.append(r)
    M = [
        r['m'] for r in out if r['m']['kind'] == 'video' and 'full' not in r['m']
    ]  # logs made before v2.4 did not note the colour range
    if M:
        with ThreadPoolExecutor(8) as ex:
            for m, q in zip(M, ex.map(lambda m: probe(P.path(m)) if os.path.exists(P.path(m)) else '', M)):
                m['full'] = q.get('full') if isinstance(q, dict) else None
        try:
            jsave(P.media, P.p('log', 'media.json'))
        except OSError:
            pass
    for i, r in enumerate(out):
        r['tail'] = out[i + 1]['xf'] if i + 1 < len(out) else 0
    if E[0]:
        die('the first shot must start at 0.')
    return out


def key(r):
    return r['source'] if r['m']['kind'] == 'still' else f"{r['source']}@{r['tin']:.2f}"


def pair(v, d):
    q = [float(x) for x in str(v or d).split(':')]
    return q[0], q[-1]


def window(r, w, h, A, u=0.0, z=None):  # crop box in source pixels at progress u
    z = z or r['z']
    bw = min(w, h * A) / z
    bh = bw / A
    u = u * u * (3 - 2 * u)
    cx = (1 - u) * pair(r.get('cx'), 0.5)[0] + u * pair(r.get('cx'), 0.5)[1]
    cy = (1 - u) * pair(r.get('cy'), 0.5)[0] + u * pair(r.get('cy'), 0.5)[1]
    return np.clip(cx * w - bw / 2, 0, w - bw), np.clip(cy * h - bh / 2, 0, h - bh), bw, bh


def blurfit(im, W, H):
    h, w = im.shape[:2]
    k = max(W / w, H / h)
    g = cv2.resize(im, (int(np.ceil(w * k / 8)), int(np.ceil(h * k / 8))))
    y, x = (g.shape[0] - H // 8) // 2, (g.shape[1] - W // 8) // 2
    g = cv2.resize(cv2.GaussianBlur(g[y : y + H // 8, x : x + W // 8], (0, 0), 6), (W, H))
    g = cv2.convertScaleAbs(g, alpha=0.62)
    k = min(W / w, H / h)
    q = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    y, x = (H - q.shape[0]) // 2, (W - q.shape[1]) // 2
    g[y : y + q.shape[0], x : x + q.shape[1]] = q
    return g


def grab(P, r, u):  # one uncropped source frame, 960 wide, at progress u of the shot
    t = r['tin'] + u * (r['n'] - 1) / float(P.fps) * r['sp']
    c = os.path.join(
        P.cache, 'gr', hashlib.md5(f"{r['source']}{r['m']['size']}{t:.3f}".encode()).hexdigest()[:14] + '.jpg'
    )
    os.makedirs(os.path.dirname(c), exist_ok=True)
    if not os.path.exists(c):
        if r['m']['kind'] == 'still':
            im = still(P, r['m'], 1600)
            cv2.imwrite(
                c,
                cv2.resize(im, None, fx=960 / im.shape[1], fy=960 / im.shape[1], interpolation=cv2.INTER_AREA),
                [1, 92],
            )
        else:
            s, o = seek(P, r['m'], t)
            run(
                ['ffmpeg', '-v', 'quiet', '-y']
                + s
                + [
                    '-vf',
                    ','.join([f'trim=start={o:.4f}'] + pre_vf(r['m'], 'scale=960:-2')),
                    '-frames:v',
                    '1',
                    '-q:v',
                    '2',
                    c[:-4] + f'_{threading.get_ident()}.jpg',
                ]
            )
            q = c[:-4] + f'_{threading.get_ident()}.jpg'
            os.path.exists(q) and os.replace(q, c)
    im = cv2.imread(c)
    if im is None and r['m']['kind'] == 'video' and u > 0 and t > r['m']['dur'] - 0.6:
        return grab(P, r, u - 0.08)
    return im


def grabs(P, U, a):  # many frames at once, within the time budget
    R = {(q[0]['id'], q[1]): im for q, im in pool(lambda q: (q, grab(P, *q)), U, a.budget, a.jobs, True)}
    if len(R) < len(U):
        print(f'{len(R)} of {len(U)} pictures ready. Run the same command again to continue.')
        sys.exit()
    return [R[(r['id'], u)] for r, u in U]


def view(P, r, im, u, W=480):
    A = P.W / P.H
    H = int(W / A)
    if r.get('fit') == 'blur':
        if r['m']['kind'] != 'still':
            return blurfit(im, W, H)
        im = blurfit(im, int(W * 1.25), int(H * 1.25))  # the finished film also zooms slowly into this one
        r = dict(r, cx='', cy='', z=1.0)
    h, w = im.shape[:2]
    z = r['z'] * (1 + 0.05 * u) if r['m']['kind'] == 'still' else r['z']
    x, y, bw, bh = window(r, w, h, A, u, z)
    return cv2.resize(
        im[int(y) : int(np.ceil(y + bh)), int(x) : int(np.ceil(x + bw))], (W, H), interpolation=cv2.INTER_AREA
    )


def asked(p, T):  # seconds the brief wants for one person: "seconds": 40, or "share": "30%"
    if p.get('seconds'):
        return ts(p['seconds'])
    s = str(p.get('share') or '').strip()
    if not s:
        return 0.0
    try:
        v = float(s.rstrip('% '))
        return T * (v / 100 if '%' in s or v > 1 else v)
    except ValueError:
        die(f'brief.json: share "{s}" for {p.get("tag")} is not a number. Write 30% or 0.3')


def in_full(P, R):  # clips the user wants to see from start to end, and what is missing
    q = P.brief.get('play_in_full') or []
    q = [q] if isinstance(q, str) else q
    full, warn = set(), []
    for x in q:
        k = P.name(str(x).strip())
        k = k if k in P.media else os.path.splitext(k)[0]
        if k.lower() in ('', 'no', 'none'):
            continue
        if k not in P.media or P.media[k]['kind'] != 'video':
            warn.append(f'play_in_full: "{x}" is not a clip in log/clips.csv')
            continue
        full.add(k)
        best, run_ = (0.0, 0.0), None  # neighbouring shots that simply carry on count as one piece
        for r in R:
            if r['source'] != k or r['sp'] != 1:
                run_ = None
                continue
            run_ = (run_[0] if run_ and abs(run_[1] - r['tin']) < 0.1 else r['tin'], r['tin'] + r['d'])
            best = max(best, run_, key=lambda z: z[1] - z[0])
        dur = P.media[k]['dur']
        if best[1] - best[0] < dur - 0.6:
            warn.append(
                f'{k} must play in full, {dur:.1f}s. The film shows '
                + (f'{best[0]:.1f}s to {best[1]:.1f}s of it' if best[1] else 'none of it in one piece at normal speed')
            )
    return full, warn


def checks(P, R):  # what must be fixed, what to look at, what to say, and seconds and shots per person
    say = []
    bad = []
    warn = []
    A = P.W / P.H
    T = R[-1]['t0'] + R[-1]['d']
    U = []
    odd = []
    full, gaps = in_full(P, R)
    warn += gaps
    for i, r in enumerate(R):
        w = lambda s: warn.append(f"{r['id']} {mmss(r['t0'])} {r['source']}: {s}")
        m = r['m']
        if m['kind'] == 'song':
            bad.append(f"{r['id']}: {r['source']} is music, not a shot")
            continue
        if m['kind'] == 'video':
            e = r['tin'] + (r['n'] + r['tail']) / float(P.fps) * r['sp']
            if e > m['dur'] + 0.05:
                bad.append(
                    f"{r['id']} {mmss(r['t0'])} {r['source']}: needs footage up to {e:.2f}s but the clip ends at {m['dur']:.2f}s"
                )
            if r['sp'] == 1 and abs(m['fps'] / float(P.fps) - round(m['fps'] / float(P.fps))) > 0.04:
                odd.append(r)
            if m['fps'] * 1 / r['sp'] < float(P.fps) * 0.97 and r['sp'] < 1:
                w(f"slow motion from {m['fps']:g} fps footage will repeat frames")
            for q, s, z in U:
                if q == r['source'] and min(z, e) - max(s, r['tin']) > 0.3:
                    w('uses the same moment as an earlier shot')
            U.append((r['source'], r['tin'], e))
            L = lg(P, r['source'])
            if L and L['windows']:
                q = [x['shake'] for x in L['windows'] if r['tin'] - 1.1 <= x['t'] <= max(r['tin'], e - 1.6)]
                if q and np.median(q) * (0.75 if r['sp'] < 1 else 1) > 75:
                    w(f'shaky (about {np.median(q):.0f} px). Try a steadier window from log/clips.csv')
            p = R[i - 1] if i else None
            if (
                p
                and p['source'] == r['source']
                and abs(p['tin'] + p['d'] * p['sp'] - r['tin']) < 8
                and not r['xf']
                and abs(p['z'] - r['z']) < 0.3
                and p.get('fit') == r.get('fit')
            ):
                w('cuts to the same clip and framing as the shot before. Looks like a stutter')
        if i > 1 and all(R[i - j]['m']['kind'] == 'still' for j in range(3)) and not r['xf'] and wants(P) != 'yes':
            w('third photo in a row')
        if r['d'] < 1:
            w(f"only {r['d']:.1f}s long")
        if r['d'] > 7 and i < len(R) - 1 and r['source'] not in full:
            w(f"{r['d']:.1f}s is a long hold")
        if 'w' in m and r.get('fit') != 'blur':
            bw = min(m['w'], m['h'] * A) / r['z']
            if bw < P.W * 0.62:
                w(f'crop is only {bw:.0f} px wide for a {P.W} px film. Will look soft')
            if m['h'] > m['w'] and A > 1 and r['z'] >= 1 and not r.get('cy'):
                w('vertical source in a wide film: set cy, or fit=blur')
        if m.get('hdr') and not pre_vf(m):
            w('HDR phone clip, and this ffmpeg cannot convert it. Colours will look washed out')
    c = [r for r in R if 'callback' not in (r['tags'] + r['what']).lower()]
    last = {}  # compared per camera, because two cameras rarely share a clock
    for r in c:
        cam = tuple(
            r['m'].get(q) for q in (('cam', 'kind', 'w', 'h', 'fps') if r['m']['kind'] == 'video' else ('cam', 'kind'))
        )
        p = last.get(cam)
        late = (p['m']['taken'] - r['m']['taken']) / 60 if p else 0
        last[cam] = r
        if late > 30:
            warn.append(
                f"{r['id']} {mmss(r['t0'])} {r['source']}: filmed {late:.0f} min before {p['source']} (shot {p['id']}), but shown after it. Check outfit, cake, candles and light, or write \"callback\" in tags"
            )
    v = [r for r in R if r['m']['kind'] == 'video']
    st = [r for r in R if r['m']['kind'] == 'still']
    say.append(
        f"{len(R)} shots, {mmss(T)}, average {T/len(R):.1f}s. Video {sum(r['d'] for r in v):.0f}s, photos {sum(r['d'] for r in st):.0f}s ({100*sum(r['d'] for r in st)/T:.0f}%)."
    )
    S = jload(P.p('music', 'song.json'))
    if S and abs(S['seconds'] - T) > 1.5:
        warn.append(f"film is {T:.1f}s but the song is {S['seconds']:.1f}s")
    if odd:
        warn.append(
            f"{len(odd)} clips run at another speed than the film ({P.brief['fps']} fps) and may judder: "
            + ', '.join(f"{r['id']} {r['m']['fps']:g}" for r in odd[:8])
        )
    if not lg(P, v[0]['source'] if v else R[0]['source']):
        warn.append('the log cache is gone, so shake was not checked. Run "hl.py log" again')
    if P.song() and not os.path.exists(P.song()):
        bad.append('song not found: ' + P.song())
    if not P.song():
        if not any(r.get('sound_db') and r['m'].get('audio') for r in R):
            warn.append('NO SOUND: there is no song and no sound_db, so the film will be silent')
        if abs(P.brief['length_seconds'] - T) > 0.15 * P.brief['length_seconds']:
            warn.append(f"film is {T:.0f}s, the brief asks for {P.brief['length_seconds']:g}s")
    warn += ['sound: ' + x for x in sound.warn_plan(sound.plan(P, R))]
    if P.song() and not P.song_ok():
        warn.append('the user has not approved this song yet')
    if not P.brief.get('song_mood'):
        warn.append('brief.json has no song_mood. Ask: happy, calm or nostalgic?')
    if not any(p.get('who') for p in P.brief['people']):
        warn.append('brief.json does not say who anyone is yet')
    tags = {}
    for r in R:
        for t in re.split(r'[ ,;]+', r['tags']):
            if t:
                tags.setdefault(t, [0, 0])
                tags[t][0] += r['d']
                tags[t][1] += 1
    want = {p['tag']: p.get('want', '') for p in P.brief['people'] if p.get('tag')}
    goal = {p['tag']: asked(p, T) for p in P.brief['people'] if p.get('tag')}
    say.append('Seconds per person (a shot with two people counts for both):')
    for t, (s, n) in sorted(tags.items(), key=lambda x: -x[1][0]):
        say.append(
            f"   {t:<12} {s:5.1f}s ({100*s/T:.0f}%) in {n} shots"
            + (f"  (brief: {goal[t]:.0f}s)" if goal.get(t) else f"  (brief: {want[t]})" if want.get(t) else '')
        )
    for t, q in goal.items():
        s = tags.get(t, [0])[0]
        if q and abs(s - q) > max(3, 0.25 * q):
            warn.append(
                f"{t} is seen for {s:.0f}s, the brief asks for {q:.0f}s. That is {abs(s-q):.0f}s too {'little' if s<q else 'much'}"
            )
    if any(want.values()) and not any(goal.values()):
        warn.append('the brief has no seconds or share for anyone. Ask how much of the film each person should get')
    q = str(P.brief.get('more_footage') or '').strip().lower()
    if not q:
        warn.append('brief.json does not say if more footage is coming. Ask, phone clips above all')
    elif not q.startswith(('no', 'none')):
        warn.append(
            'more footage is still to come: '
            + str(P.brief['more_footage'])
            + '. Wait for it, or tell the user that the cut will change'
        )
    if 'photos' in P.raw:  # projects from before v2.7 were never asked
        ph = P.brief['photos'] or {}
        n = len({r['source'] for r in st})
        if not wants(P) and photos(P):
            warn.append(f'the user was not asked about photos yet. {len(photos(P))} are usable')
        elif wants(P) == 'no' and n:
            warn.append(f"the user wants no photos, but {n} are in the film: {', '.join(r['source'] for r in st[:6])}")
        elif wants(P) == 'yes' and not n:
            warn.append('the user wants photos, and there are none in the film')
        elif wants(P) == 'yes' and ph.get('about') and abs(n - float(ph['about'])) > max(2, 0.25 * float(ph['about'])):
            warn.append(f"the film has {n} photos, the user asked for about {ph['about']}")
        if n and ph.get('kind'):
            say.append(f"Photos asked for: {ph['kind']}. Confirm by eye.")
        if P.brief.get('play_in_full') is None and v:
            warn.append('the user was not asked if any clip must play in full')
    o = P.brief.get('opening_title') or {}
    if o.get('on') and not any(o.get('lines') or []):
        warn.append('the opening title is on, but it has no text. Set opening_title.lines')
    if o.get('on') and float(o.get('seconds') or 5) < 2:
        warn.append(f"the opening title is only {o.get('seconds')}s long. Few people can read it")
    if P.v2 and not P.brief.get('look_picked'):
        warn.append('the user has not picked a film look yet. Run hl.py styles')
    if not P.v2 and any(P.flook[k] for k in ('warmth', 'fade', 'shadows', 'color')):
        warn.append(
            'film_look does nothing yet: this project still uses the colour from before v2.4. Run hl.py grade --redo to switch it over'
        )
    for t in want:
        if t not in tags:
            warn.append(f'nobody tagged {t} appears in the film')
    for q, l in (('must_have', 'Must be in the film, confirm by eye'), ('leave_out', 'Must stay out, confirm by eye')):
        if P.brief.get(q):
            say.append(l + ': ' + '; '.join(P.brief[q]))
    return bad, warn, say, tags


def cmd_check(a):
    P = Proj(a.project)
    bad, warn, say, _ = checks(P, timeline(P))
    for x in say:
        print(x)
    for x in bad:
        print('MUST FIX ', x)
    for x in warn:
        print('look at  ', x)
    print('Ready.' if not bad else f'{len(bad)} must be fixed before rendering.')
    return not bad


def cmd_crop(a):
    P = Proj(a.project)
    R = timeline(P)
    A = P.W / P.H
    J = [r for r in R if (not r.get('zoom') or a.redo) and r.get('fit') != 'blur' and r['m']['kind'] != 'song']
    U = [(r, u) for r in J for u in (0.04, 0.35, 0.65, 0.96)]
    I = dict(zip([(r['id'], u) for r, u in U], grabs(P, U, a)))
    ed = {}
    grp = []
    for r in J:
        Fs = []
        for u in (0.04, 0.35, 0.65, 0.96):
            im = I[(r['id'], u)]
            q = [f for f in faces(im, 22)] if im is not None else []
            Fs.append(q)
        B = np.array([max(q, key=lambda z: z[3])[:4] for q in Fs if q])
        if len(B) < 2:
            continue
        if sum(sum(f[3] > 0.5 * max(z[3] for z in q) for f in q) > 1 for q in Fs if q) * 2 >= len(B):
            grp.append(r['id'])
            continue  # two or more people share the frame: a machine should not choose who gets cut
        w, h = r['m']['w'], r['m']['h']
        fh = np.median(B[:, 3])
        top = max(0, B[:, 1].min() - 0.42 * fh)
        bot = min(1, np.median(B[:, 1] + B[:, 3]) + 0.62 * fh)
        vis = min(1, w / A / h)
        mx = max(1.0, min(1.42 if r['m']['kind'] == 'video' else 1.9, min(w, h * A) / (P.W * 0.68)))
        side = w / h > A * 1.2  # a tall film from wide clips: always follow the face sideways
        if (fh < 0.13 or bot > 0.98 and top < 0.05) and not side:
            continue  # a wide shot, or already tight
        z = 1.0 if fh < 0.13 or bot > 0.98 and top < 0.05 else float(np.clip(vis / max(bot - top, 0.3), 1, mx))
        if z < 1.06 and not side:
            continue
        bh = vis / z
        ed[r['id']] = dict(
            zoom=f'{z:.2f}', cx=f'{np.median(B[:,0]+B[:,2]/2):.3f}', cy=f'{np.clip(bot-bh/2,bh/2,1-bh/2):.3f}'
        )
    f = P.p('timeline.csv')
    raw = rows(f)
    K = list(raw[0].keys())
    i = 0
    for q in raw:
        if (q['source'] or '').strip().upper() == 'END':
            continue
        i += 1
        e = ed.get(f'{i:02d}')
        if e:
            q.update(e)
    with open(f + '.part', 'w', newline='') as o:
        w = csv.DictWriter(o, K)
        w.writeheader()
        w.writerows(raw)
    os.replace(f + '.part', f)
    print(f'{len(ed)} of {len(J)} open shots got a face-led crop in timeline.csv. The rest stay full frame.')
    for k, e in ed.items():
        print('  ', k, R[int(k) - 1]['source'], e)
    if grp:
        print('Group shots left wide, decide by eye:', ', '.join(f"{k} {R[int(k)-1]['source']}" for k in grp))
    print('Next: hl.py preview. A face cut by the edge or a head touching the top needs a hand-set cx, cy, zoom.')


# ---------- grade ----------
def skin_of(ims, sure=False):
    A = []
    W = []
    L = []
    for im in ims:
        h, w = im.shape[:2]
        rgb = im[..., ::-1]
        Y = rgb @ np.array([0.2126, 0.7152, 0.0722])
        L.append([np.percentile(Y, p) for p in (2, 50, 98)] + [Y.mean()])
        for x, y, a, b, _ in faces(im, 26, sure):
            p = (
                rgb[
                    int(max(0, y + 0.35 * b) * h) : int((y + 0.8 * b) * h),
                    int(max(0, x + 0.22 * a) * w) : int((x + 0.78 * a) * w),
                ]
                .reshape(-1, 3)
                .astype(float)
            )
            if len(p) < 60:
                continue
            s = p.sum(1)
            k = (s > np.percentile(s, 35)) & (s < np.percentile(s, 92))
            A.append(np.median(p[k], 0))
            W.append(np.sqrt(a * b))
    return (None if not A else (np.array(A) * np.array(W)[:, None]).sum(0) / sum(W)), np.mean(L, 0)


def skin_sure(ims):  # skin of the clear faces; of possible faces only to hold their brightness, never to recolour
    s, l = skin_of(ims, True)
    if s is not None:
        return s, l, True
    s, l = skin_of(ims)
    return s, l, False


def patches(im, sure=False):  # the skin area of every face, as slices with the pixels that count
    h, w = im.shape[:2]
    o = []
    for x, y, a, b, _ in faces(im, 26, sure):
        s = (
            slice(int(max(0, y + 0.35 * b) * h), int((y + 0.8 * b) * h)),
            slice(int(max(0, x + 0.22 * a) * w), int((x + 0.78 * a) * w)),
        )
        q = im[s].reshape(-1, 3).astype(float)
        if len(q) >= 60:
            g = q.sum(1)
            o.append((s, (g > np.percentile(g, 35)) & (g < np.percentile(g, 92)), (x, y, a, b)))
    return o


def bright(im, s, k):
    return float(look.enc(look.lin(np.median(im[s].reshape(-1, 3)[k], 0)[::-1] / 255.0) @ look.Yw))


LIGHTER = 0.015  # 4 steps of 255: smaller changes cannot be seen


def lightened(pairs):  # (label, picture as filmed, same picture after grading): faces that came out lighter
    out = []
    n = 0
    for l, a, b in pairs:
        if a is None or b is None:
            continue
        if b.shape != a.shape:
            b = cv2.resize(b, a.shape[1::-1], interpolation=cv2.INTER_AREA)
        d = [(bright(b, s, k) - bright(a, s, k), bright(a, s, k)) for s, k, _ in patches(a)]
        n += len(d)
        if d and max(d)[0] > LIGHTER:
            out.append((l, max(d)))
    return n, out


def spill(im, p):  # share of the picture that has the face's colour but lies away from people
    q = cv2.resize(im, (320, int(320 * im.shape[0] / im.shape[1])), interpolation=cv2.INTER_AREA)
    h, w = q.shape[:2]
    m, _ = look.windows(*look.lch(look.balance(q[..., ::-1].reshape(-1, 3) / 255.0, p)), p)
    m = m.reshape(h, w)
    for x, y, a, b in [f[:4] for f in faces(im, 20)]:
        m[
            int(max(0, y - 0.6 * b) * h) : int(min(1, y + 6 * b) * h),
            int(max(0, x - 1.3 * a) * w) : int(min(1, x + 2.3 * a) * w),
        ] = 0
    return float((m > 0.4).mean())


def spread(ims):  # how wide the hue range of the faces is
    H = []
    for im in ims:
        for s, k, _ in patches(im, True):
            q = im[s].reshape(-1, 3)[k][:, ::-1] / 255.0
            h = look.lch(look.lin(q))[2]
            c = np.median(h)
            H.append(np.percentile(np.abs(look.dh(h, c)), 85))
    return float(np.median(H)) + 3 if H else None


def grades(P, R, d=None):  # d: the folder of a saved version
    d = d or os.path.join(P.d, 'grade')
    G = jload(os.path.join(d, 'measured.json'), {})
    O = jload(os.path.join(d, 'overrides.json'), {})
    out = {}
    for r in R:
        k = key(r)
        p = dict(G[k]) if k in G else None
        c = [(abs(float(q.split('@')[1]) - r['tin']), q) for q in O if '@' in q and q.split('@')[0] == r['source']]
        o = O.get(k) or (O[min(c)[1]] if c and min(c)[0] < 3 else O.get(r['source']))
        if p and o:
            p.update(o)
        if p and p.get('v') == 2 and len(p.get('skin') or [0] * 3) < 3:
            p['skin'] = list(p['skin']) + [float(look.lch(look.balance(np.full((1, 3), 0.5), p))[0][0])]
        if p and p.get('v') == 2:
            p['f'] = {
                k: float(P.flook[k]) for k in ('warmth', 'fade', 'shadows', 'color')
            }  # one look for every clip and every camera
        out[r['id']] = p
    return out


def cmd_grade(a):
    P = Proj(a.project)
    if a.redo and not a.set and not P.v2:
        P.cfg['color'] = 2
        jsave(P.cfg, P.p('project.json'))
        P.v2 = True
        print('This project now uses the colour from v2.4. Its films will look different from before.')
        o = P.p('grade', 'overrides.json')
        if os.path.exists(o):
            os.replace(o, P.p('grade', 'overrides_before_v2.4.json'))
            print(
                'Colour fixes set by hand were made for the old colour. They are kept in grade/overrides_before_v2.4.json and no longer used.'
            )
    if a.set:
        O = jload(P.p('grade', 'overrides.json'), {})
        k = a.set[0]
        k = k if '@' not in k else '%s@%.2f' % (k.split('@')[0], float(k.split('@')[1]))
        q = O.setdefault(k, {})
        if P.src(k.split('@')[0]) and a.set[1:] == ['clear']:
            O.pop(k)
        else:
            for s in a.set[1:]:
                n, v = s.split('=')
                q[n] = [float(x) for x in v.split(',')] if ',' in v else float(v)
        jsave(O, P.p('grade', 'overrides.json'))
        print('Saved. It stays with this moment even if shots are renumbered:', k, O.get(k))
        q = O.get(k) or {}
        if P.v2 and q.get('exp', 1) > 1.02 and not q.get('lighten'):
            print(
                'Faces keep the brightness they were filmed with while the rest gets brighter. If the user wants the face lighter too, add lighten=1'
            )
        return
    R = [r for r in timeline(P)]
    G = {} if a.redo else jload(P.p('grade', 'measured.json'), {})
    T = [r for r in R if key(r) not in G]
    st = {}
    U = [(r, u) for r in T for u in ((0.5,) if r['m']['kind'] == 'still' else (0.05, 0.5, 0.95))]
    I = grabs(P, U, a)
    for r in T:
        q = [i for (z, _), i in zip(U, I) if z is r and i is not None]
        s, l, o = skin_sure(q) if P.v2 else (*skin_of(q), True)
        st[r['id']] = dict(skin=s if s is None or not P.v2 else np.array(s), lum=l.tolist(), sure=o)
    C = {}
    lk = P.look
    for r in T:
        s = st[r['id']]['skin']
        if s is not None and st[r['id']]['sure']:
            C.setdefault(r['source'], []).append(s)
    for r in T:
        q = st[r['id']]
        own = q['skin'] is not None
        maybe = own and not q['sure']
        if r['source'] in C and not maybe:  # share half of the correction across one clip, so its shots match
            m = look.lin(np.mean(C[r['source']], 0) / 255)
            l = look.lin(q['skin'] / 255) if own else m
            x = 0.5 * l / l.sum() + 0.5 * m / m.sum()
            q['skin'] = (look.enc(x * l.sum() / x.sum()) * 255).tolist()
        q['own'] = own and not maybe
        im = [i for (z, _), i in zip(U, I) if z is r and i is not None][0]
        _, c, _ = look.lch(look.lin(cv2.resize(im, (64, 36))[..., ::-1].reshape(-1, 3) / 255.0))
        sat = round(float(np.clip(0.066 / max(np.percentile(c, 75), 0.02), 1.0, 1.22)), 2)
        if P.v2:
            q['people'] = bool(r['tags']) or r['source'] in C or maybe
            q['maybe'] = maybe
            q['spread'] = spread([i for (z, _), i in zip(U, I) if z is r and i is not None])
            G[key(r)] = look.params2(
                q,
                min(sat, 1.12),
                lk['skin_luma'],
                lk['skin_hue'],
                lk['skin_chroma'],
                lk['skin_even'],
                bool(lk['lighten_faces']),
            )
        else:
            G[key(r)] = look.params(q, lk['skin_luma'], lk['skin_hue'], lk['skin_chroma'], sat, lk['skin_even'])
    jsave(G, P.p('grade', 'measured.json'))
    g = grades(P, R)
    H = []
    F2 = []
    sp = []
    for r in R:
        for u in ((0.5,) if r['m']['kind'] == 'still' else (0.05, 0.5, 0.95)):
            im = grab(P, r, u)
            if im is None:
                continue
            im = cv2.resize(im, (640, int(640 * r['m']['h'] / r['m']['w'])), interpolation=cv2.INTER_AREA)
            gr = look.apply(im, g[r['id']])
            s, _ = skin_of([gr])
            F2.append((r['id'], im, gr))
            if u == 0.5 and g[r['id']].get('own'):
                sp.append((r['id'], spill(im, g[r['id']])))
            if s is not None:
                y = look.lin(s / 255)
                L, c, h = look.lch(y[None])
                H.append((r, float(look.enc(y @ look.Yw)), float(h[0])))
    print(f'{len(T)} shots measured, {len(R)-len(T)} kept.')
    n, X = lightened(F2)
    ok = {r['id'] for r in R if g[r['id']].get('lighten')}
    W = {}
    for i, (d, f) in X:
        if i not in ok:
            W[i] = max(W.get(i, (0, 0)), (d, f))
    print(
        f"Faces compared with how they were filmed: {n} in {len({i for i,a,_ in F2 if patches(a)})} shots. Lighter than filmed: {len(W) or 'none'}"
        + (f". Allowed by the user: {len({i for i,_ in X}&ok)}" if ok else '')
    )
    for i, (d, f) in W.items():
        print(
            f"look at   {i} {key(R[int(i)-1])}: a face came out lighter than filmed, {f:.2f} to {f+d:.2f}"
            + ('' if P.v2 else '. Colour from before v2.4 does this. hl.py grade --redo fixes it')
        )
    for i, q in sp:
        if q > 0.06:
            print(
                f"look at   {i} {key(R[int(i)-1])}: {100*q:.0f}% of the picture has the colour of the face but is away from people. Food, wood or leaves may shift with the skin. Check by eye. If so: hl.py grade --set {key(R[int(i)-1])} own=0"
            )
    if H and P.v2:
        print(f'Skin hue after grading: {np.median([x[2] for x in H]):.0f} (near 20 is pink, near 75 is yellow)')
    if H and not P.v2:
        print(
            f'Faces after grading: brightness {np.median([x[1] for x in H]):.2f} (target {lk["skin_luma"]}), skin hue {np.median([x[2] for x in H]):.0f} (target {lk["skin_hue"]:g}; near 20 is pink, near 75 is yellow)'
        )
        for r in R:
            q = [x for x in H if x[0] is r]
            if q and (
                abs(look.dh(np.median([x[2] for x in q]), lk['skin_hue'])) > 15
                or abs(np.median([x[1] for x in q]) - lk['skin_luma']) > 0.14
            ):
                print(
                    f"look at   {r['id']} {key(r)}: brightness {np.median([x[1] for x in q]):.2f}, hue {np.median([x[2] for x in q]):.0f}"
                )


def cmd_styles(a):  # three looks on the user's own clips. The user picks, before the first full render
    P = Proj(a.project)
    N = list(look.LOOKS)
    if a.pick or a.set:
        f = dict(P.flook)
        if a.pick:
            n = N[int(a.pick) - 1] if a.pick.isdigit() and 0 < int(a.pick) <= len(N) else a.pick.lower()
            if n not in N:
                die('pick 1, 2 or 3: ' + ', '.join(N))
            f = dict(name=n, **look.LOOKS[n])
        for s in a.set or []:
            k, _, v = s.partition('=')
            if k not in ('warmth', 'fade', 'shadows', 'color'):
                die('settings are warmth, fade, shadows and color, from -1 to 1. fade starts at 0')
            f[k] = float(np.clip(float(v), 0 if k == 'fade' else -1, 1))
            f['name'] = (f.get('name') or 'clean').replace(' adjusted', '') + ' adjusted'
        B = jload(P.p('brief.json'))
        B['film_look'] = f
        B['look_picked'] = True
        jsave(B, P.p('brief.json'))
        print('Film look picked by the user, for every clip:', f)
        return
    J = []
    for s in a.spans:
        k, _, u = s.partition('@')
        k = P.name(k)
        J.append((k, ts(u) if u else 0.0))
    if not J:  # the clearest face in three different clips, then a view without people
        W = []
        V = []
        for k, m in P.media.items():
            L = lg(P, k) if m['kind'] == 'video' and not m.get('bad') else None
            for w in (L or {}).get('windows', []):
                if w['seen'] > 0.6:
                    W.append((min(w['face'], 0.45) * w['seen'] - min(w['shake'], 90) / 400, k, w['t'] + 1))
                elif not w['seen']:
                    V.append((min(w['sharp'], 400) / 400 - min(w['shake'], 90) / 90, k, w['t'] + 1))
        for Q, n in ((sorted(W, reverse=True), 2), (sorted(V, reverse=True), 1), (sorted(W + V, reverse=True), 3)):
            for _, k, u in Q:
                if n and len(J) < 3 and k not in [x[0] for x in J]:
                    J.append((k, u))
                    n -= 1
    if not J:
        die('no clip to show yet. Run hl.py log first, or name moments: hl.py styles CLIP@3')
    C = []
    w = 480
    bad = []
    for i, (k, u) in enumerate(J):
        m = P.src(k)
        r = dict(id=str(i), source=k, m=m, tin=u, n=1, sp=1.0, z=1.0, tags='')
        if m['kind'] == 'video' and 'full' not in m:
            q = probe(P.path(m))
            m['full'] = q.get('full') if isinstance(q, dict) else None
        im = grab(P, r, 0)
        if im is None:
            die(f'cannot read {k} at {u:g}s')
        im = cv2.resize(
            im,
            None,
            fx=min(1, 900 / max(im.shape[:2])),
            fy=min(1, 900 / max(im.shape[:2])),
            interpolation=cv2.INTER_AREA,
        )
        s, l, o = skin_sure([im])
        p = look.params2(
            dict(
                skin=None if s is None else s.tolist(),
                lum=l.tolist(),
                own=o and s is not None,
                maybe=not o,
                people=s is not None,
                spread=spread([im]),
            ),
            1.05,
            P.look['skin_luma'],
            P.look['skin_hue'],
            P.look['skin_chroma'],
            P.look['skin_even'],
            bool(P.look['lighten_faces']),
        )
        C.append((im, f'as filmed: {k} {u:g}s', False))
        for j, n in enumerate(N):
            p['f'] = look.LOOKS[n]
            g = look.apply(im, p)
            C.append((g, f'{j+1} {n}', True))
            bad += lightened([(f'{k} in look {j+1}', im, g)])[1]
    H = max(int(w * min(1.0, c[0].shape[0] / c[0].shape[1])) for c in C)
    print('\n'.join(tile(C, len(N) + 1, w, H + 3, P.p('log', 'styles_%02d.jpg'))))
    for l, (d, f) in bad:
        print(f'look at   {l}: face lighter than filmed, {f:.2f} to {f+d:.2f}')
    print(
        'Show this sheet to the user. '
        + ', '.join(f'{j+1} is {n}' for j, n in enumerate(N))
        + '. After they choose: hl.py styles --pick NUMBER. Fine changes: hl.py styles --set warmth=.3 fade=.5 shadows=.2 color=-.1'
    )


def cmd_preview(a):
    P = Proj(a.project)
    t0 = time.time()
    R = timeline(P)
    g = grades(P, R)
    us = (0.03, 0.22, 0.41, 0.6, 0.79, 0.97)
    only = set(a.only.split(',')) if a.only else None
    R = [r for r in R if not only or r['id'] in only]
    U = [(r, u) for r in R for u in us]
    I = grabs(P, U, a)
    C = []
    op = opening(P)
    hid = set()
    for (r, u), im in zip(U, I):
        v = None if im is None else view(P, r, im, u, 320)
        if v is not None and g[r['id']]:
            v = look.apply(v, g[r['id']])
        t = r['t0'] + u * r['d']
        if v is not None and op and 0.4 < t < op[1]:
            v, over = with_title(v, op, t)
            over and hid.add(r['id'])
        C.append((v, f"{r['id']} {mmss(r['t0'])} {r['source']}" if u == us[0] else '', True))
    os.makedirs(P.p('review') + '/', exist_ok=True)
    H = int(213 * P.H / P.W) if P.W >= P.H else int(150 * P.H / P.W)
    half = 12 * 6
    N = []
    for i in range(0, len(C), half * 2):  # two columns of 12 shots
        L, Q = C[i : i + half], C[i + half : i + half * 2]
        Q += [(None, '', 0)] * (len(L) - len(Q))
        for j in range(0, len(L), 6):
            N += L[j : j + 6] + Q[j : j + 6]
    fs = tile(N, 12, 213 if P.W >= P.H else 150, H + 3, P.p('review', 'preview_%02d.jpg'), 144)
    print('\n'.join(fs))
    print(
        'Read across: start to end of each shot. Look for closed eyes, open mouths, cut faces, people blocking the lens, wrong colour.'
    )
    if op:
        print(f"Opening title: {op[1]:g}s, shown in the first {sum(r['t0'] < op[1] for r in R)} shots of the preview")
        for k in sorted(hid):
            print(f'look at   {k}: the opening title lies over a face. Change side or height in opening_title')
    moving(P, R, g, a)
    if not only:
        a.budget = max(10, a.budget - (time.time() - t0))
        repeats(P, timeline(P), a)


def with_title(
    v, op, t, al=None
):  # a small picture with a title on it, and whether it covers a face. al: how visible it is
    im = cv2.imread(op[0], -1)
    k = cv2.resize(im, (v.shape[1], v.shape[0]), interpolation=cv2.INTER_AREA).astype('f4')
    if al is None:
        f = min(0.7, op[1] / 4)
        al = float(np.clip(min((t - 0.4) / f, (op[1] - t) / f), 0, 1))
    al = k[:, :, 3:] / 255 * al
    h, w = v.shape[:2]
    ys, xs = np.where(k[:, :, 3] > 120)
    over = any(
        x * w < xs.max() and (x + a) * w > xs.min() and y * h < ys.max() and (y + b) * h > ys.min()
        for x, y, a, b, _ in (faces(cv2.resize(v, None, fx=3, fy=3), 40, True) if len(xs) else [])
    )
    return (v * (1 - al) + k[:, :, :3] * al).astype('u1'), over


def seen(r, w, h, A, u):  # the part of the source picture that is on screen at progress u, 0 to 1
    z = r['z'] * (1 + 0.05 * u) if r['m']['kind'] == 'still' else r['z']
    if r.get('fit') == 'blur':
        z = 1 + 0.05 * u if r['m']['kind'] == 'still' else 1
        k = min(A / w, 1 / h)  # the whole picture inside a frame of A x 1
        x, y = 0.5 - A / z / 2 / (w * k), 0.5 - 1 / z / 2 / (h * k)
        return max(0, x), max(0, y), min(1, 1 - x), min(1, 1 - y)
    x, y, bw, bh = window(r, w, h, A, u, z)
    return x / w, y / h, (x + bw) / w, (y + bh) / h


def cut_faces(r, im, u, A):  # clear faces that the edge of the frame cuts, or whose hair touches the top
    h, w = im.shape[:2]
    x0, y0, x1, y1 = seen(r, w, h, A, u)
    out = []
    for f in faces(im, 22, True):
        a, b, c, d = f[0], f[1], f[0] + f[2], f[1] + f[3]
        vis = max(0, min(c, x1) - max(a, x0)) * max(0, min(d, y1) - max(b, y0)) / (f[2] * f[3])
        if vis < 0.15:
            continue  # this person is not in the shot
        if vis < 0.93:
            out.append('a face is cut by the edge')
        elif b - 0.1 * f[3] < y0 and y0 > 0.005:  # measured on real photos: from 0.13 up the whole head is visible
            out.append('the top of a head is cut')
    return out


def moving(
    P, R, g, a, say=print
):  # every photo moves, at least by a slow zoom. Its first and last frame, as in the film. Returns the warnings
    S = [r for r in R if r['m']['kind'] == 'still']
    if not S:
        return []
    A = P.W / P.H
    I = grabs(P, [(r, u) for r in S for u in (0.0, 1.0)], a)
    C, W = [], []
    for i, r in enumerate(S):
        for u, im, n in ((0.0, I[2 * i], 'first'), (1.0, I[2 * i + 1], 'last')):
            v = None if im is None else view(P, r, im, u, 480 if A >= 1 else 270)
            q = [] if im is None else cut_faces(r, im, u, A)
            if v is not None and g[r['id']]:
                v = look.apply(v, g[r['id']])
            C.append((v, f"{r['id']} {mmss(r['t0'])} {r['source']} {n}" + (' LOOK' if q else ''), bool(q)))
            W += [f"{r['id']} {mmss(r['t0'])} {r['source']}: {x} in the {n} frame" for x in dict.fromkeys(q)]
    cw = 480 if A >= 1 else 270
    fs = tile(C, 4, cw, int(cw / A) + 3, P.p('review', 'photos_%02d.jpg'), 24)
    say(f'\nMoving photos: first and last frame of {len(S)} photos, side by side')
    say('\n'.join(fs))
    for w in W:
        say('look at  ', w + '. Change cx, cy or zoom, or use fit=blur')
    say('Only clear faces are checked. Look at small and turned heads, and at hats near the top, yourself.')
    return W


# ---------- repeats ----------
def print_of(f, c={}):  # what a small picture looks like: a tiny grey copy, its colours, and its corners
    if f not in c:
        im = cv2.imread(f)
        if im is None:
            c[f] = None
            return None
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        k = 480 / max(g.shape)
        n = cv2.calcHist([cv2.cvtColor(im, cv2.COLOR_BGR2HSV)], [0, 1, 2], None, [12, 4, 4], [0, 180, 0, 256, 0, 256])
        c[f] = (
            cv2.resize(g, (32, 32), interpolation=cv2.INTER_AREA).astype('f4'),
            np.sqrt(n.ravel() / n.sum()),
            *cv2.ORB_create(500).detectAndCompute(cv2.resize(g, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), None),
        )
    return c[f]


def alike(f, g):  # corners that line up between two pictures, and how alike the pictures are as a whole
    a, b = print_of(f), print_of(g)
    if a is None or b is None:
        return 0, 0.0, 0.0
    whole = float(cv2.matchTemplate(b[0], a[0][4:-4, 4:-4], cv2.TM_CCOEFF_NORMED).max())
    hue = float((a[1] * b[1]).sum())
    if a[3] is None or b[3] is None or min(len(a[3]), len(b[3])) < 20 or hue < 0.35:
        return 0, whole, hue
    M = [
        m[0]
        for m in cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(a[3], b[3], k=2)
        if len(m) > 1 and m[0].distance < 0.78 * m[1].distance
    ]
    if len({m.trainIdx for m in M}) < 8:
        return 0, whole, hue
    A, ok = cv2.estimateAffinePartial2D(
        np.float32([a[2][m.queryIdx].pt for m in M]),
        np.float32([b[2][m.trainIdx].pt for m in M]),
        ransacReprojThreshold=6,
    )
    size = 0 if A is None else np.hypot(A[0, 0], A[1, 0])
    # shrunk to a point, or turned by more than 40 degrees: that is chance, not the same scene
    if not 0.5 < size < 2 or A[0, 0] < 0.77 * size:
        return 0, whole, hue
    return len({m.trainIdx for m, k in zip(M, ok.ravel()) if k}), whole, hue


def small(P, k, a=0.0, b=0.0):  # up to three logged pictures of one moment
    d = tdir(P, k)
    J = [0] if P.media[k]['kind'] == 'still' else sorted({round((a + u * (b - a)) * 2) for u in (0.1, 0.5, 0.9)})
    return [f for f in (f'{d}/{j:05d}.jpg' for j in J) if os.path.exists(f)]


def same(x, y):  # why two moments are the same one, or ''. x and y: source, from, to, taken, pictures
    if x[0] == y[0] and (x[3] is None or min(x[2], y[2]) - max(x[1], y[1]) > 0.3 or x[1] == x[2]):
        return 'the same footage', None
    gap = max(0, max(x[3] + x[1], y[3] + y[1]) - min(x[3] + x[2], y[3] + y[2]))
    best, why = (0, 0.0, 0.0, None, None), ''
    for f in x[4]:
        for g in y[4]:
            best = max(best, (*alike(f, g), f, g), key=lambda q: q[:2])
    n, whole, hue = best[:3]
    if n >= 25:
        why = 'nearly the same picture'
    elif gap <= 60 and (n >= 12 or whole > 0.8 and hue > 0.85):
        why = f'the same moment, filmed {gap:.0f}s apart' if gap >= 1 else 'the same moment'
    return why, best[3:]


def repeats(P, R, a, say=print):  # warns, never blocks. Returns the warnings. Long, so it saves what it has compared
    t0 = time.time()
    if not all(small(P, r['source'], r['tin'], r['tin'] + r['d'] * r['sp']) for r in R):
        say('\nRepeats: NOT CHECKED, the log cache is gone. Run hl.py log again, then hl.py repeats')
        return ['repeated moments were not checked, the log cache is gone. Run hl.py log again']
    B = []
    for r in R:
        still_ = r['m']['kind'] == 'still'
        e = 0.0 if still_ else r['tin'] + r['d'] * r['sp']
        B.append((r['source'], r['tin'], e, r['m']['taken'], small(P, r['source'], r['tin'], e)))
    say('\nRepeats: every shot compared with every other')
    f = os.path.join(P.cache, 'compared.json')
    memo = jload(f, {})
    sig = [hashlib.md5(repr((b[:4], P.media[b[0]]['size'])).encode()).hexdigest()[:12] for b in B]

    def once(k, fn):  # every comparison is made once, and a call that runs out of time goes on from there
        if k not in memo:
            if time.time() - t0 > a.budget:
                jsave(memo, f)
                print('Comparing the shots for repeats is not finished. Run the same command again to continue.')
                sys.exit()
            memo[k] = fn()
        return memo[k]

    known = lambda r: 'callback' in (r['tags'] + ' ' + r['what']).lower()
    hit = {}
    C = []
    W = []
    for i, r in enumerate(R):
        if known(r):
            continue
        for j in range(i):
            if known(R[j]):
                continue
            why, pics = once(sig[i] + sig[j], lambda: same(B[i], B[j]))
            if why:
                hit.setdefault(i, []).append((j, why, pics or (B[i][4][0], B[j][4][0])))
    taken = []
    for i, L in hit.items():
        r = R[i]
        j, why, pics = min(L, key=lambda q: (q[1] != 'the same footage', q[1] != 'nearly the same picture', i - q[0]))
        also = [R[q[0]]['id'] for q in L if q[0] != j]
        W.append(
            f"{r['id']} {mmss(r['t0'])} {r['source']} and {R[j]['id']} {mmss(R[j]['t0'])} {R[j]['source']}: {why}"
            + (f". Also like {', '.join(also)}" if also else '')
        )
        say('look at  ', W[-1])
        k = hashlib.md5(
            repr((sorted(sig), sig[i], bool(r['tags']), wants(P), len(P.media), taken)).encode()
        ).hexdigest()
        w = [tuple(x) for x in once(k, lambda: swap(P, R, B, i, taken))]
        if w:
            taken += w
            say('          swap for: ' + ', '.join(k if t is None else f'{k}@{t:g}' for k, t, _ in w))
        else:
            say('          no unused moment near it was found. Shorten it, or take it out')
        C += [
            (cv2.imread(pics[0]), f"{r['id']} {r['source']}", True),
            (cv2.imread(pics[1]), f"{R[j]['id']} {R[j]['source']}", True),
        ]
        C += [(cv2.imread(f), 'swap: ' + (k if t is None else f'{k}@{t:g}'), False) for k, t, f in w]
        C += [(None, '', False)] * (-len(C) % 5)
    jsave(memo, f)
    if not hit:
        say('none found')
        return []
    os.makedirs(P.p('review') + '/', exist_ok=True)
    say('\n'.join(tile(C, 5, 320, 240, P.p('review', 'repeats_%02d.jpg'), 40)))
    say(
        'This is a warning. Keep a repeat that is meant, with "callback" in its tags. The swaps are chosen by time and faces, so look at them first.'
    )
    return W


def swap(P, R, B, i, taken, kind=None):  # up to three unused moments near this one that look like nothing in the film
    r, now = R[i], B[i][3] + B[i][1]
    people = bool(r['tags'])
    kind = kind or r['m']['kind']
    used = [(b[3] + b[1], b[3] + b[2]) for b in B]
    C = []
    for k, m in P.media.items():
        if m['kind'] != kind or m.get('bad') or abs(m['taken'] - now) > 6 * 3600:
            continue
        L = lg(P, k)
        if not L:
            continue
        if m['kind'] == 'still':
            C.append((abs(m['taken'] - now), k, None, m['taken'], len(L['frames'][0]['faces'])))
        else:
            C += [
                (abs(m['taken'] + w['t'] - now), k, w['t'], m['taken'] + w['t'], w['face'] > 0)
                for w in L['windows']
                if w['t'] + r['d'] * r['sp'] < m['dur']
            ]
    out = []
    n = 0
    for _, k, t, at, face in sorted(C, key=lambda q: q[0]):
        if (
            people
            and not face
            or any(a - 60 < at < b + 60 for a, b in used)
            or any(abs(at - q) < 60 for q in [z[3] for z in out])
        ):
            continue
        n += 1
        if n > 40:
            break
        f = small(P, k, t or 0, (t or 0) + r['d'])
        if not f or any(z[0] == k and z[1] == t for z in taken):
            continue
        near = [b for b in B if abs(b[3] + b[1] - at) < 7200]
        if any(alike(f[0], g)[0] >= 12 for b in near for g in b[4][:2]):
            continue
        out.append((k, t, f[len(f) // 2], at))
        if len(out) == 3:
            break
    if not out and kind == 'video' and wants(P) != 'no':
        return swap(P, R, B, i, taken, 'still')  # no clip is left near it, but a photo may be
    return [q[:3] for q in out]


def cmd_repeats(a):
    P = Proj(a.project)
    repeats(P, timeline(P), a)


# ---------- the plan as it is now ----------
def tidy(v):  # numbers that mean the same look the same, on every computer
    if isinstance(v, dict):
        return {k: tidy(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [tidy(x) for x in v]
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return round(float(v), 4) + 0.0
    return v


def title_info(T, base):
    T = {**base, **(T or {})}
    lines = [x for x in T.get('lines') or [] if x]
    if not lines or not T.get('on', True):
        return None
    o = {k: T.get(k) for k in ('side', 'height', 'size', 'seconds', 'color')}
    return dict(o, lines=lines, font=os.path.basename(T.get('font') or ''))


def song_info(P):
    f = P.song()
    if not f:
        return None
    S = jload(P.p('music', 'song.json'), {})
    mine = S if S.get('file') == P.brief['song'] else {}
    return dict(
        file=hashlib.md5(open(f, 'rb').read()).hexdigest() if os.path.exists(f) else '',
        lufs=S.get('lufs', -14.0),
        seconds=S.get('seconds'),
        name=mine.get('name') or os.path.basename(f),
        order=mine.get('order') or '',
    )


def plan_of(P, R, g):  # everything that changes the picture or the sound, and nothing else but names for the page
    num = lambda r, c: ts(r[c]) if r.get(c) else None
    shots = []
    for r in R:
        heard = bool(r.get('sound_db') and r['m'].get('audio'))
        shots.append(
            dict(
                source=r['source'],
                kind=r['m']['kind'],
                file=r['m']['size'],
                start=r['f0'],
                frames=r['n'],
                tin=r['tin'],
                speed=r['sp'],
                zoom=r['z'],
                cx=pair(r.get('cx'), 0.5),
                cy=pair(r.get('cy'), 0.5),
                fit=r.get('fit') or '',
                dissolve=r['xf'],
                sound_db=float(r['sound_db']) if heard else None,
                sound_lead=num(r, 'sound_lead') if heard else None,
                sound_tail=num(r, 'sound_tail') if heard else None,
                music_db=abs(float(r['music_db'])) if r.get('music_db') else None,
                colour={k: v for k, v in g[r['id']].items() if k != 'f'} if g[r['id']] else None,
            )
        )
    film = dict(
        size=[P.W, P.H],
        fps=str(P.fps),
        song=song_info(P),
        sound=dict(P.snd, own_ending=str(P.snd['own_ending']).lower(), loudness=P.brief['song_loudness']),
        look={k: P.flook[k] for k in ('warmth', 'fade', 'shadows', 'color')} if P.v2 else None,
        texture={k: P.look[k] for k in ('grain', 'glow')},
        opening=title_info(P.brief.get('opening_title'), BRIEF['opening_title']),
        closing=title_info(P.brief.get('title_card'), BRIEF['title_card']),
    )
    return tidy(dict(film=film, shots=shots))


def fingerprint(plan):  # no file times, no folders, nothing about the computer
    film = dict(plan['film'])
    if film['song']:
        film['song'] = {k: v for k, v in film['song'].items() if k not in ('name', 'order')}
    return hashlib.md5(json.dumps([film, plan['shots']], sort_keys=True).encode()).hexdigest()


def plan_now(P):
    R = timeline(P)
    g = grades(P, R)
    miss = [r['id'] for r in R if not g[r['id']]]
    if miss:
        die('no grade yet for shots ' + ', '.join(miss) + '. Run "hl.py grade".')
    plan = plan_of(P, R, g)
    return R, g, plan, fingerprint(plan)


def save_version(P, name, plan):  # the plan of a film that can be watched, a draft too
    d = P.p('versions', name) + '/'
    os.makedirs(d, exist_ok=True)
    for f in (('timeline.csv',), ('brief.json',), ('grade', 'measured.json'), ('grade', 'overrides.json')):
        if os.path.exists(P.p(*f)):
            shutil.copy(P.p(*f), d + f[-1])
        elif os.path.exists(d + f[-1]):
            os.remove(d + f[-1])  # left by the draft before this one
    jsave(dict(plan, made=time.time(), fingerprint=fingerprint(plan)), d + 'plan.json')


def version_plan(P, name):  # the plan of a finished version, also of one made before v2.8, or None
    d = P.p('versions', name)
    if os.path.exists(os.path.join(d, 'plan.json')):
        return jload(os.path.join(d, 'plan.json'))
    try:
        Q = copy.copy(P)
        Q.use(jload(os.path.join(d, 'brief.json'), {}))
        R = timeline(Q, os.path.join(d, 'timeline.csv'))
        return plan_of(Q, R, grades(Q, R, d))
    except (SystemExit, Exception):
        return None


def last_version(P):  # the newest film that could be watched, draft or full: its name and its plan
    d = os.path.join(P.d, 'versions')
    L = []
    for n in os.listdir(d) if os.path.isdir(d) else []:
        q, t, f = (os.path.join(d, n, 'plan.json'), os.path.join(d, n, 'timeline.csv'), P.p('renders', n + '.mp4'))
        if os.path.exists(q):
            L.append((jload(q)['made'], n))
        elif os.path.exists(t):
            L.append((os.path.getmtime(f if os.path.exists(f) else t), n))
    for _, n in sorted(L, reverse=True):
        q = version_plan(P, n)
        if q:
            return n, q
    return None, None


# ---------- what changed ----------
def match(old, new):  # new shot number -> old shot number, by source and by the part of the clip
    M = {}
    free = set(range(len(old)))
    end = lambda s: s['tin'] + s['frames'] * s['speed']

    def score(i, j, exact):
        a, b = new[i], old[j]
        if a['source'] != b['source'] or exact and abs(a['tin'] - b['tin']) > 0.02:
            return None
        both = min(end(a), end(b)) - max(a['tin'], b['tin'])
        return None if both <= 0 else (0 if exact else -both, abs(i - j))

    for exact in (True, False):
        for i in range(len(new)):
            C = [] if i in M else [(score(i, j, exact), j) for j in free if score(i, j, exact)]
            if C:
                M[i] = min(C)[1]
                free.discard(M[i])
    return M, sorted(free)


def in_order(Q):  # the longest run of numbers that only go up. Every other shot was moved
    best = []
    for i, x in enumerate(Q):
        best.append(max((b for b in best[:i] if b[-1] < x), key=len, default=[]) + [x])
    return set(max(best, key=len, default=[]))


def db_text(v):
    return 'off' if v is None else f'{v:g} dB'


def film_changes(a, b):  # changes for the whole film, in words
    out = []
    s, t = a['song'], b['song']
    if (s or {}).get('file') != (t or {}).get('file'):
        if s and t and s['name'] == t['name'] and s['order'] != t['order']:
            out.append(f"Song order: now {t['order'] or 'as recorded'}, was {s['order'] or 'as recorded'}")
        else:
            out.append(f"Song: now {t['name'] if t else 'none'}, was {s['name'] if s else 'none'}")
    elif s and t and (s['lufs'], s['seconds']) != (t['lufs'], t['seconds']):
        out.append('Song: measured again, so its level can differ a little')
    for k, n in (('look', 'Look'), ('texture', 'Grain and glow'), ('sound', 'Sound settings')):
        p, q = a[k] or {}, b[k] or {}
        w = lambda v: 'not set' if v is None else f'{v:g}' if isinstance(v, float) else v
        d = [f"{x.replace('_', ' ')} now {w(q.get(x))}, was {w(p.get(x))}" for x in {**p, **q} if p.get(x) != q.get(x)]
        if d:
            out.append(n + ': ' + '; '.join(d))
    for k, n in (('opening', 'Opening title'), ('closing', 'Closing title')):
        p, q = a[k], b[k]
        if p != q:
            if not p or not q:
                out.append(f"{n}: {'added' if q else 'taken out'}")
            else:
                d = [x for x in q if p.get(x) != q[x]]
                out.append(f"{n}: changed {', '.join('text' if x == 'lines' else x for x in d)}")
    if a['size'] != b['size']:
        out.append('Size: now {:g} x {:g}, was {:g} x {:g}'.format(*b['size'], *a['size']))
    if a['fps'] != b['fps']:
        out.append(f"Frame rate: now {float(Fraction(b['fps'])):.2f}, was {float(Fraction(a['fps'])):.2f}")
    return out


def shot_changes(a, b, fa, fb):  # (changes, quiet notes) between two versions of one shot
    C, N = [], []
    slip = abs(a['tin'] - b['tin']) > 0.02
    part = lambda s, f: f"{s['tin']:.1f}s to {s['tin'] + s['frames'] / f * s['speed']:.1f}s"
    d = b['frames'] / fb - a['frames'] / fa
    longer = f"{abs(d):.1f}s {'longer' if d > 0 else 'shorter'}"
    if slip or abs(d) * fb > 1.5:
        w = [longer] if abs(d) >= 0.05 else []
        w += [f'uses {part(b, fb)} of the clip, was {part(a, fa)}'] if b['kind'] != 'still' else []
        C.append(('Trimmed', ', '.join(w)))
    elif abs(d) * fb > 0.5:
        N.append('one frame ' + ('longer' if d > 0 else 'shorter'))
    if a['speed'] != b['speed']:
        C.append(('Speed', f"now {b['speed']:g}, was {a['speed']:g}"))
    if any(a[k] != b[k] for k in ('zoom', 'cx', 'cy', 'fit')):
        q = lambda s: 'whole picture with blurred sides' if s['fit'] == 'blur' else f"zoom {s['zoom']:g}"
        C.append(('Reframed', q(b) + (f', was {q(a)}' if q(a) != q(b) else ', new position')))
    if any(a[k] != b[k] for k in ('sound_db', 'sound_lead', 'sound_tail', 'music_db')):
        w = []
        if a['sound_db'] != b['sound_db']:
            w.append(f"clip sound {db_text(b['sound_db'])}, was {db_text(a['sound_db'])}")
        elif a['sound_lead'] != b['sound_lead'] or a['sound_tail'] != b['sound_tail']:
            w.append('starts or fades at another moment')
        if a['music_db'] != b['music_db']:
            q = lambda v: 'automatic' if v is None else f'down {v:g} dB' if v else 'kept up'
            w.append(f"music {q(b['music_db'])}, was {q(a['music_db'])}")
        C.append(('Sound', '; '.join(w)))
    if a['colour'] and b['colour'] and a['colour'] != b['colour']:
        if slip:
            N.append('colour measured again for the new moment')
        else:
            C.append(('Colour', 'graded differently'))
    if a['dissolve'] != b['dissolve']:
        q = lambda s, f: f"{s['dissolve'] / f:.1f}s" if s['dissolve'] else 'a straight cut'
        C.append(('Dissolve', f'now {q(b, fb)}, was {q(a, fa)}'))
    if a['file'] != b['file']:
        C.append(('Other file', 'the clip behind this name is not the same file as before'))
    return C, N


def compare(old, new):  # film changes, {shot number: (changes, quiet notes)}, removed shots
    A, B = old['shots'], new['shots']
    fa, fb = float(Fraction(old['film']['fps'])), float(Fraction(new['film']['fps']))
    M, gone = match(A, B)
    stay = in_order([M[i] for i in sorted(M)])
    out = {}
    for i, b in enumerate(B):
        if i not in M:
            out[i] = ([('New', '')], [])
            continue
        a = A[M[i]]
        C, N = shot_changes(a, b, fa, fb)
        d = b['start'] / fb - a['start'] / fa
        if M[i] not in stay:
            C.insert(0, ('Moved', f"was shot {M[i] + 1:02d} at {mmss(a['start'] / fa)}"))
        elif abs(d) >= 0.05:
            N.append(f"starts {abs(d):.1f}s {'later' if d > 0 else 'earlier'}")
        out[i] = (C, N)
    return film_changes(old['film'], new['film']), out, [(j, A[j], A[j]['start'] / fa, fa) for j in gone]


# ---------- approvals ----------
def approvals(P):
    return jload(P.p('approvals.json'), {})


def pages(P):  # timeline pages, newest first
    d = os.path.join(P.d, 'review')
    F = [f for f in (os.listdir(d) if os.path.isdir(d) else []) if re.fullmatch(r'plan_\d+\.html', f)]
    return sorted(F, key=lambda f: -int(f[5:-5]))


def page_of(P, fp):  # the newest timeline page made for this plan, or ''
    for f in pages(P):
        with open(P.p('review', f), encoding='utf-8') as o:
            if f'content="{fp}"' in o.read(600):
                return f
    return ''


def draft_of(P, fp):  # was the draft made from this plan?
    q = jload(os.path.join(P.d, 'versions', 'draft', 'plan.json')) or {}
    return q.get('fingerprint') == fp and os.path.exists(os.path.join(P.d, 'renders', 'draft.mp4'))


def missing(P, fp, draft=False):  # one plain sentence: which yes is missing, and which command comes next. '' when none
    A = approvals(P)
    has = lambda k: (A.get(k) or {}).get('fingerprint') == fp
    if not has('plan'):
        why = (
            'the plan has changed since the user said yes to the timeline page'
            if A.get('plan')
            else 'the user has not said yes to the timeline page yet'
        )
        f = page_of(P, fp)
        return why + (
            f', so show them review/{f} and run hl.py approve plan after a clear yes.'
            if f
            else ', so make the page with hl.py plan and show it to them.'
        )
    if draft or has('draft'):
        return ''
    if draft_of(P, fp):
        return 'the user has not said yes to the draft yet, so run hl.py approve draft after they watched all of it with sound.'
    return 'there is no draft of this plan yet, so make one with hl.py render --draft and let the user watch it.'


def film_name(f):
    f = os.path.basename(f)
    return f[:-4] if f.endswith('.mp4') else f


def cmd_approve(a):
    P = Proj(a.project)
    if a.skip and a.step != 'draft':
        die('--skip works only with approve draft.')
    if bool(a.film) != (a.step == 'final'):
        die('name the finished film, for example hl.py approve final v3. The other steps take no name.')
    A = approvals(P)
    now = dict(when=time.strftime('%Y-%m-%d %H:%M:%S'))
    if a.step == 'final':
        n = film_name(a.film)
        f = P.p('renders', n + '.mp4')
        if n == 'draft':
            die('a draft cannot be final, so make the full film first with hl.py render --out NAME.')
        if not os.path.exists(f):
            die(f'there is no full film called {n}, so check the name with hl.py status.')
        if not os.path.isdir(os.path.join(P.d, 'versions', n)) and re.search(r'_\d+p_[\d.]+mb$', n):
            die(f'{n} is a smaller copy, so name the full film it was made from.')
        q = version_plan(P, n)
        now.update(fingerprint=fingerprint(q) if q else '', bytes=os.path.getsize(f))
        A.setdefault('final', {})[n] = now
        jsave(A, P.p('approvals.json'))
        print(f'Final, approved by the user: {n}. For a copy for Apple Photos: hl.py apple {n}')
        return
    _, _, _, fp = plan_now(P)
    now['fingerprint'] = fp
    if a.step == 'plan':
        f = page_of(P, fp)
        if not f:
            die(
                'there is no timeline page for the plan as it is now, so make it with hl.py plan and show it to the user.'
            )
        now['page'] = f
    elif a.skip:
        now['skipped'] = True
    elif not draft_of(P, fp):
        die('there is no draft of the plan as it is now, so make one with hl.py render --draft.')
    A[a.step] = now
    jsave(A, P.p('approvals.json'))
    w = missing(P, fp)
    print(
        ('The user chose to skip the draft. ' if a.skip else f'Approved by the user: {a.step}. ')
        + ('Next: ' + w if w else 'Next: hl.py render --out NAME')
    )


# ---------- timeline page ----------
CSS = """
*{box-sizing:border-box}body{margin:0;background:#f4f3f0;color:#22201d;font:16px/1.45 -apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1240px;margin:0 auto;padding:24px 20px 60px}h1{font-size:26px;line-height:1.2;margin:0 0 4px}h2{font-size:18px;margin:28px 0 8px}
p{margin:0 0 8px}.quiet{color:#6a655d}.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px 24px;margin:20px 0}
.facts div{border-top:1px solid #d5d1c8;padding-top:6px;overflow-wrap:anywhere}.facts b{display:block;font-size:13px;font-weight:600;color:#6a655d}
ul{margin:0;padding-left:20px}li{margin:3px 0;overflow-wrap:anywhere}
#only{width:20px;height:20px;margin:0;accent-color:#a4491a}#only{vertical-align:middle;margin-right:8px}label[for=only]{display:inline-block;padding:10px 0;cursor:pointer}
table{width:100%;border-collapse:collapse;background:#fff;margin-top:8px}th{position:sticky;top:0;background:#22201d;color:#fff;text-align:left;font-size:14px;padding:8px 12px;z-index:1}
td{padding:12px;border-top:1px solid #e3e0d9;vertical-align:top;overflow-wrap:anywhere}td p{margin:0 0 3px}.time{white-space:nowrap;font-variant-numeric:tabular-nums}
.shot{width:324px}.shot img{display:block;width:300px;max-width:100%;height:auto;background:#22201d}.tall .shot img{width:170px}.none{width:300px;max-width:100%;padding:40px 12px;background:#e3e0d9;color:#6a655d}
tr.changed td{background:#fff5ea}tr.changed td:first-child{box-shadow:inset 5px 0 #a4491a}.changed .what b{color:#8a3a10}.section td{background:#e9e6df;font-weight:600;padding:6px 12px}
#only:checked~table tr.same,#only:checked~table tr.section{display:none}
@media(max-width:760px){main{padding:18px 12px 40px}h1{font-size:22px}.facts{grid-template-columns:1fr 1fr;gap:10px 16px}thead{display:none}table,tbody,tr,td{display:block}table{background:none}
tr{background:#fff;margin:0 0 14px}tr.changed{background:#fff5ea;box-shadow:inset 5px 0 #a4491a}tr.changed td{background:none}tr.changed td:first-child{box-shadow:none}td{border:0;padding:6px 14px}td:first-child{padding-top:10px}td:last-child{padding-bottom:12px}
td.shot{padding:4px 14px}.shot img,.none{width:100%}.tall .shot img{width:60%;margin:0 auto}td.empty{display:none}td[data-l]::before{content:attr(data-l);display:block;font-size:13px;font-weight:600;color:#6a655d}.time{white-space:normal}.shot{width:auto}}
"""


def moment(
    P, r, last, op
):  # where in the shot the picture is taken: the middle, or where a title can be read. And how visible the closing title is
    d = r['d']
    t = d / 2
    if op:
        f = 0.4 + min(0.7, op[1] / 4)
        a, b = max(r['t0'], f), min(r['t0'] + d, op[1] - min(0.7, op[1] / 4))
        if a < b:
            t = (a + b) / 2 - r['t0']
    al = 0.0
    if last:
        q = min(float(P.brief['title_card']['seconds']), d - 0.5)
        if q > 0:
            t = max(0.0, min(d - 1.3, max(d - q + 1.2, (2 * d - q - 0.1) / 2)))
            al = float(np.clip((t - (d - q)) / 1.2, 0, 1))
    return float(np.clip(t / d, 0, 1)), al


def sound_text(P, r, H):  # what is heard in this shot, in words
    e = H.get(r['id'])
    song = bool(P.song())
    out = []
    if e and e['clip']:
        out.append(
            f"Clip sound at {float(r['sound_db']):g} dB" + (f", raised {e['up']:.0f} dB" if e['up'] >= 0.5 else '')
        )
    else:
        out.append('')
    if e and song and e['down'] >= 0.5:
        why = {'voice': ' under a voice', 'play': ' under lively sound', 'by hand': ', set by hand'}.get(e['front'], '')
        out.append(
            f"Music goes down {e['down']:.0f} dB{why}" if e['front'] else f"Music is still low, by {e['down']:.0f} dB"
        )
    elif e and e['clip'] and song:
        out.append('Music stays up')
    if e and e['clip'] and e['lead'] > 0.05:
        out.append(f"Its sound starts {e['lead']:.1f}s before the cut")
    if e and e['clip'] and e['after'] > 0.05:
        out.append(f"Its sound carries on for {e['after']:.1f}s after the cut")
    for q in H.values():
        if q['clip'] and q['id'] != r['id']:
            both = min(r['t0'] + r['d'], q['to']) - max(r['t0'], q['from'])
            if both > 0.05:
                out.append(f"Sound of shot {q['id']} is also heard for {both:.1f}s")
    if not out[0]:  # its own sound is off. Another shot may still be heard under it
        other = any(x.startswith('Sound of shot') for x in out)
        out[0] = (
            ('Music, its own sound is off' if other else 'Music only')
            if song
            else 'Its own sound is off' if other else 'No sound'
        )
    return out


def cmd_plan(a):
    P = Proj(a.project)
    t0 = time.time()
    left = lambda: max(5.0, a.budget - (time.time() - t0))
    late = lambda: time.time() - t0 > a.budget * 0.6
    R, g, plan, fp = plan_now(P)
    bad, warn, _, tags = checks(P, R)
    if bad:
        die('fix this first: ' + '; '.join(bad))
    op, ti = opening(P), titlecard(P)
    at = {r['id']: moment(P, r, ti and r is R[-1], op if op and r['t0'] < op[1] else None) for r in R}
    S = [r for r in R if r['m']['kind'] == 'still']
    I = grabs(P, [(r, at[r['id']][0]) for r in R] + [(r, u) for r in S for u in (0.0, 1.0)], a)
    if late():
        print('All pictures are ready. Run the same command again to continue.')
        return
    b = argparse.Namespace(**{**vars(a), 'budget': left()})
    mute = lambda *x: None
    warn += [w + '. Change the crop' for w in moving(P, R, g, b, mute)]
    b.budget = left()
    warn += ['possible repeat: ' + w for w in repeats(P, R, b, mute)]
    if late():
        print('All pictures are compared. Run the same command again to continue.')
        return
    with contextlib.redirect_stdout(io.StringIO()):
        sound.report(P, R, 'plan', True)
    pics = []
    A = P.W / P.H
    for r, im in zip(R, I):
        u, al = at[r['id']]
        v = None if im is None else view(P, r, im, u, 480 if A >= 1 else 270)
        if v is not None:
            v = look.apply(v, g[r['id']])
            t = r['t0'] + u * r['d']
            if op and 0.4 < t < op[1]:
                v = with_title(v, op, t)[0]
            if al:
                v = with_title(v, (ti,), t, al)[0]
        pics.append(v)
    name, old = last_version(P)
    diff = compare(old, plan) if old else ([], {}, [])
    n = int((pages(P) or ['plan_0.html'])[0][5:-5]) + 1
    f = P.p('review', f'plan_{n:02d}.html')
    open(f + '.part', 'w', encoding='utf-8').write(page(P, R, plan, fp, n, pics, warn, tags, name, diff))
    os.replace(f + '.part', f)
    k = len(diff[0]) + len(diff[2]) + sum(bool(c) for c, _ in diff[1].values())
    print(f"{f}\n{len(R)} shots, {f'{k} changes since {name}' if name else 'first version'}, {len(warn)} open warnings")
    print('Next: show this page to the user. After a clear yes: hl.py approve plan')


def page(P, R, plan, fp, n, pics, warn, tags, name, diff):
    E = lambda s: html.escape(str(s))
    film, by, gone = diff
    T = R[-1]['t0'] + R[-1]['d']
    H = P.heard
    song = plan['film']['song']
    who = {p.get('tag'): p.get('who') for p in P.brief['people']}
    title = lambda t: E(' / '.join(t['lines'])) + f", {t['seconds']:g}s" if t else 'none'
    lk = P.flook['name'] or 'set by hand' if P.brief.get('look_picked') else 'not picked yet'
    lk = lk if P.v2 else 'colour from before v2.4'
    people = [f"{E(k)}{E(' (' + who[k] + ')') if who.get(k) else ''}: {s:.0f}s" for k, (s, _) in tags.items()]
    ch = sum(bool(c) for c, _ in by.values())
    total = len(film) + ch + len(gone)
    facts = [
        ('Length', mmss(T)),
        ('Shots', len(R)),
        (
            'Song',
            (E(song['name']) + (f", in the order {E(song['order'])}" if song['order'] else '')) if song else 'none',
        ),
        ('Look', E(lk)),
        ('Opening title', title(plan['film']['opening'])),
        ('Closing title', title(plan['film']['closing'])),
        ('Seconds per person', '<br>'.join(people) or 'nobody is tagged'),
        ('Changes', f'{total} since {E(name)}' if name else 'First version'),
    ]
    o = [
        f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><meta name="memontage-plan" content="{fp}">'
        + '<meta name="viewport" content="width=device-width,initial-scale=1">'
        + f"<title>Plan {n:02d}, {E(P.brief.get('title') or 'Memontage')}</title><style>{CSS}</style></head>"
        + f"<body{'' if P.W >= P.H else chr(32) + 'class=' + chr(34) + 'tall' + chr(34)}><main>",
        f"<h1>{E(P.brief.get('title') or 'Timeline')}, plan {n:02d}</h1>",
        f"<p>{E(P.brief['story_in_one_line'])}</p>" if P.brief['story_in_one_line'] else '',
        '<div class="facts">' + ''.join(f'<div><b>{k}</b>{v}</div>' for k, v in facts) + '</div>',
    ]
    if film:
        o.append('<h2>Changed for the whole film</h2><ul>' + ''.join(f'<li>{E(x)}</li>' for x in film) + '</ul>')
    o.append(f'<h2>Open warnings: {len(warn) or "none"}</h2>')
    if warn:
        # these lines were written for Claude, and here the user reads them
        for x, y in (
            ('the user was', 'you were'),
            ('the user has', 'you have'),
            ('the user', 'you'),
            ('you wants', 'you want'),
        ):
            warn = [w.replace(x, y) for w in warn]
        big = lambda w: w if w.startswith('brief.json') else w[:1].upper() + w[1:]
        o.append('<ul>' + ''.join(f'<li>{E(big(w))}</li>' for w in warn) + '</ul>')
    o.append('<h2>Shots</h2>')
    if name:
        o.append(f'<input type="checkbox" id="only"><label for="only">Show only the {ch} changed shots</label>')
    o.append(
        '<table><thead><tr><th>Time</th><th>Clip</th><th>Screenshot</th><th>Sound</th>'
        + ('<th>What changed</th>' if name else '')
        + '</tr></thead><tbody>'
    )
    sec = ''
    for i, (r, v) in enumerate(zip(R, pics)):
        if r.get('section') and r['section'] != sec:
            sec = r['section']
            o.append(f'<tr class="section"><td colspan="5">{E(sec)}</td></tr>')
        C, N = by.get(i, ([], []))
        clip = [f"<b>{E(r['source'])}</b>"]
        if r['m']['kind'] == 'still':
            clip.append('Photo')
        else:
            clip.append(f"{r['tin']:.1f}s to {r['tin'] + r['d'] * r['sp']:.1f}s of the clip")
        if r['sp'] != 1:
            clip.append(f"Speed {r['sp']:g}")
        if r['xf']:
            clip.append(f"Dissolves in over {r['xf'] / float(P.fps):.1f}s")
        if r.get('what'):
            clip.append(f"<span class=\"quiet\">{E(r['what'])}</span>")
        if v is None:
            pic = '<div class="none">No picture could be read</div>'
        else:
            b = base64.b64encode(cv2.imencode('.jpg', v, [1, 80])[1].tobytes()).decode()
            pic = f"<img alt=\"Shot {r['id']}\" width=\"{v.shape[1]}\" height=\"{v.shape[0]}\" src=\"data:image/jpeg;base64,{b}\">"
        p = lambda L: ''.join(f'<p>{x}</p>' for x in L)
        what = p([f'<b>{k}</b>' + (f': {E(x)}' if x else '') for k, x in C]) + p(
            [f'<span class="quiet">{E(x[:1].upper() + x[1:])}</span>' for x in N]
        )
        o.append(
            f"<tr class=\"{'changed' if C else 'same'}\"><td class=\"time\"><b>{r['id']}</b> &nbsp;{mmss(r['t0'])} to {mmss(r['t0'] + r['d'])}</td>"
            + f'<td>{p(clip)}</td><td class="shot">{pic}</td><td data-l="Sound">{p(E(x) for x in sound_text(P, r, H))}</td>'
            + (f"<td class=\"what{'' if what else ' empty'}\" data-l=\"What changed\">{what}</td>" if name else '')
            + '</tr>'
        )
    o.append('</tbody></table>')
    if gone:
        o.append('<h2>Removed shots</h2><ul>')
        for j, s, t, fa in gone:
            w = (
                'a photo'
                if s['kind'] == 'still'
                else f"{s['tin']:.1f}s to {s['tin'] + s['frames'] / fa * s['speed']:.1f}s of the clip"
            )
            o.append(f"<li><b>{E(s['source'])}</b>, {w}. It was shot {j + 1:02d} at {mmss(t)}</li>")
        o.append('</ul>')
    return '\n'.join(x for x in o if x) + '</main></body></html>\n'


# ---------- render ----------
def shot(j):
    P, r, p, title, draft, op = j
    W, H = (P.W, P.H) if not draft else (P.W // 2 // 2 * 2, P.H // 2 // 2 * 2)
    m = r['m']
    n = r['n'] + r['tail']
    cv2.setNumThreads(1)
    lk = P.look
    fps = P.brief['fps']
    A = P.W / P.H
    sig = json.dumps(
        [
            r['source'],
            m['size'],
            r['tin'],
            r['sp'],
            n,
            p,
            r['z'],
            r.get('cx'),
            r.get('cy'),
            r.get('fit'),
            W,
            H,
            lk['grain'],
            lk['glow'],
            fps,
            title and [open(title, 'rb').read().hex()[:4000], P.brief['title_card']],
            'k4' if m.get('full') else 'k3' if m.get('hdr') else 'k2',
        ]
        + ([hashlib.md5(open(op[0], 'rb').read()).hexdigest(), op[1], r['t0']] if op else [])
    )
    out = os.path.join(
        P.cache,
        ('d_' if draft else 's_') + hashlib.md5((sig + open(look.__file__).read()).encode()).hexdigest()[:14] + '.mp4',
    )
    if os.path.exists(out):
        return r['id'], out, 0
    t0 = time.time()
    lut = out[:-4] + '.cube'
    look.cube(p, lut)
    st = m['kind'] == 'still'
    post = f"format=gbrp10le,lut3d=file='{lut}':interp=tetrahedral,split[a][b];[b]scale={W//4}:{H//4},format=gbrp10le,lutrgb=r='max(0,val-620)*2':g='max(0,val-640)*1.9':b='max(0,val-660)*1.7',gblur=sigma={W/175:.1f},scale={W}:{H}:flags=bilinear,format=gbrp10le[g];[a][g]blend=all_mode=screen:all_opacity={lk['glow']},format=yuv420p"
    if r['z'] > 1.12:
        post += ',unsharp=5:5:0.35:5:5:0'
    if lk['grain']:
        post += f",noise=c0s={lk['grain']}:c0f=t+u"
    if st:
        inp = ['-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', fps, '-i', '-']
        vf = '[0:v]' + post
    else:
        s, o = seek(P, m, r['tin'])
        inp = ['-threads', '2'] + s
        hv = [f for f in pre_vf(m) if f != 'yadif=1']
        c = (
            [f'trim=start={o:.4f}']
            + pre_vf(m, hdr=False)
            + [f"setpts=(PTS-STARTPTS)/{r['sp']}", f'fps={fps}:round=near', f'tpad=stop_mode=clone:stop_duration=1']
        )
        dn = ['hqdn3d=2.2:1.8:3:3'] if p['exp'] > 1.7 else []
        if not hv:
            c += dn
        elif r.get('fit') == 'blur':
            c += [f'scale={W}:{H}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos'] + hv + dn
        after = ''.join(x + ',' for x in hv + dn) if hv else ''
        if r.get('fit') == 'blur':
            vf = (
                '[0:v]'
                + ','.join(c)
                + f",split[x][y];[x]scale={W//8}:{H//8}:force_original_aspect_ratio=increase,crop={W//8}:{H//8},gblur=sigma=6,scale={W}:{H},eq=brightness=-0.12[bg];[y]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,"
                + post
            )
        else:
            x, y, bw, bh = window(r, m['w'], m['h'], A)
            e = lambda v: max(2, int(v) // 2 * 2)
            vf = (
                '[0:v]'
                + ','.join(c)
                + f",crop={e(bw)}:{e(bh)}:{int(x)//2*2}:{int(y)//2*2},scale={W}:{H}:flags=lanczos,setsar=1,{after}"
                + post
            )
    d = n / float(P.fps)
    if op:  # the opening title keeps its place in film time, also when it runs over a cut
        inp += ['-loop', '1', '-framerate', fps, '-t', f'{d+1:.2f}', '-i', op[0]]
        q = op[1]
        vf += f"[o0];[1:v]scale={W}:{H},format=rgba,setpts=PTS+{r['t0']:.4f}/TB,fade=t=in:st=0.4:d={min(.7, q/4):.2f}:alpha=1,fade=t=out:st={q-min(.7, q/4):.2f}:d={min(.7, q/4):.2f}:alpha=1,setpts=PTS-{r['t0']:.4f}/TB[ot];[o0][ot]overlay=0:0,format=yuv420p"
    if title:
        q = min(P.brief['title_card']['seconds'], d - 0.5)
        inp += ['-loop', '1', '-framerate', fps, '-t', f'{d+1:.2f}', '-i', title]
        vf += f"[v0];[{2 if op else 1}:v]scale={W}:{H},format=rgba,fade=t=in:st={d-q:.2f}:d=1.2:alpha=1[t];[v0][t]overlay=0:0,fade=t=out:st={d-1.3:.2f}:d=1.3[v]"
    else:
        vf += '[v]'
    cmd = (
        ['ffmpeg', '-v', 'error', '-y']
        + inp
        + [
            '-filter_complex',
            vf,
            '-map',
            '[v]',
            '-frames:v',
            str(n),
            '-c:v',
            'libx264',
            '-preset',
            'veryfast' if draft else 'fast',
            '-crf',
            '24' if draft else '17',
            '-pix_fmt',
            'yuv420p',
            '-color_range',
            'tv',
            '-colorspace',
            'bt709',
            '-color_primaries',
            'bt709',
            '-color_trc',
            'bt709',
            '-video_track_timescale',
            '120000',
            '-f',
            'mp4',
            out + '.part',
        ]
    )
    if st:
        im = still(P, m)
        if r.get('fit') == 'blur':
            im = blurfit(im, int(W * 1.25), int(H * 1.25))
            r = dict(r, cx='', cy='', z=1.0)
        h, w = im.shape[:2]
        k = min(1, W * 1.25 / (min(w, h * A) / r['z']))
        im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else im
        h, w = im.shape[:2]
        q = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for i in range(n):
            u = i / max(1, n - 1)
            x, y, bw, bh = window(r, w, h, A, u, r['z'] * (1 + 0.05 * u))
            z = W / bw
            q.stdin.write(
                cv2.warpAffine(
                    im,
                    np.float32([[z, 0, -z * x], [0, z, -z * y]]),
                    (W, H),
                    flags=cv2.INTER_CUBIC,
                    borderMode=cv2.BORDER_REPLICATE,
                ).tobytes()
            )
        q.stdin.close()
        ok = q.wait() == 0
        err = b''
    else:
        q = run(cmd)
        ok = q.returncode == 0
        err = q.stderr
    os.path.exists(lut) and os.remove(lut)
    if not ok:
        raise RuntimeError(f"shot {r['id']} {r['source']}: {err.decode()[-400:]}")
    os.replace(out + '.part', out)
    return r['id'], out, time.time() - t0


def opening(P):  # the opening title as a picture and its seconds, or None when it is off
    T = {**BRIEF['opening_title'], **(P.brief.get('opening_title') or {})}
    if not T['on'] or not any(T['lines'] or []):
        return None
    return titlecard(P, T, 'opening.png', 0), max(1.5, float(T['seconds'] or 5))


def titlecard(P, T=None, name='title.png', first=1):  # first: the line that is the big one
    T = T or P.brief['title_card']
    L = [x for x in T.get('lines', []) if x]
    if not L:
        return None
    from PIL import Image, ImageDraw, ImageFont, ImageFilter

    F = [T.get('font')] + [
        '/System/Library/Fonts/Supplemental/Georgia Italic.ttf',
        '/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf',
        '/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf',
        'C:/Windows/Fonts/georgiai.ttf',
    ]
    f = next((x for x in F if x and os.path.exists(x)), None)
    im = Image.new('RGBA', (P.W, P.H))
    d = ImageDraw.Draw(im)
    big = max(range(len(L)), key=lambda i: -abs(i - first)) if len(L) > 1 else 0
    S = [int(P.H * (0.075 if i == big else 0.036 if i < big else 0.03 if first else 0.044)) for i in range(len(L))]
    ft = [ImageFont.truetype(f, s) if f else ImageFont.load_default(s) for s in S]
    hgt = T.get('height') or (0.5 if P.W >= P.H else 0.82)
    y = P.H * hgt - sum(S) * 0.75
    side = T.get('side', 'left')
    z = float(np.clip(float(T.get('size') or 1), 0.4, 4))
    S = [max(8, int(s * z)) for s in S]
    ft = [ImageFont.truetype(f, s) if f else ImageFont.load_default(s) for s in S]
    wide = max(d.textlength(t, font=q) for t, q in zip(L, ft))
    hgt = T.get('height') or (0.5 if P.W >= P.H else 0.82)
    if wide > P.W * 0.85:
        k = P.W * 0.85 / wide
        S = [max(8, int(s * k)) for s in S]
        ft = [ImageFont.truetype(f, s) if f else ImageFont.load_default(s) for s in S]
        print(f'The title is too wide at size {z:g}. It was made to fit, at size {z*k:.1f}.')
    y = min(max(P.H * hgt - sum(S) * 0.75, P.H * 0.05), P.H * 0.95 - sum(S) * 1.5)
    dark = T.get('color') == 'dark'
    for t, s, q in zip(L, S, ft):
        w = d.textlength(t, font=q)
        x = {'left': P.W * 0.075, 'right': P.W * 0.925 - w, 'center': (P.W - w) / 2}[side]
        d.text((x, y), t, font=q, fill=(52, 40, 34, 255) if dark else (255, 250, 242, 255))
        y += s * 1.5
    sh = Image.new('RGBA', im.size, (255, 255, 255, 0) if dark else (0, 0, 0, 0))
    sh.putalpha(im.getchannel('A').filter(ImageFilter.GaussianBlur(P.H / 120)).point(lambda v: int(v * 0.7)))
    o = os.path.join(P.cache, name)
    Image.alpha_composite(sh, im).save(o)
    return o


def cmd_render(a):
    P = Proj(a.project)
    if not cmd_check(a):
        die('fix the timeline first.')
    R, g, plan, fp = plan_now(P)
    if not a.draft and not a.out:
        die('give the film a new name, for example --out v1. Versions are never overwritten.')
    if not a.draft and not P.song_ok():
        die(
            'the user has not approved this song. Play it to them first. After a clear yes, run hl.py song --approve. A draft is allowed: hl.py render --draft'
        )
    if not a.draft and P.v2 and not P.brief.get('look_picked'):
        die(
            'the user has not picked a film look. Run hl.py styles, show them the sheet, then hl.py styles --pick NUMBER. A draft is allowed: hl.py render --draft'
        )
    out = P.p('renders', ('draft.mp4' if a.draft else a.out if a.out.endswith('.mp4') else a.out + '.mp4'))
    if not a.draft and os.path.basename(out) == 'draft.mp4':
        die('the name draft is kept for drafts. Use another version name.')
    if os.path.exists(out) and not a.draft:
        die(out + ' exists. Use a new version name.')
    w = missing(P, fp, a.draft)
    if w:
        die(w)
    ti = titlecard(P)
    B = develop(P, [r['m'] for r in R])
    B and die('cannot read ' + str(B))
    t0 = time.time()
    op = opening(P)
    J = [(P, r, g[r['id']], ti if r is R[-1] else None, a.draft, op if op and r['t0'] < op[1] else None) for r in R]
    res = {k: (f, s) for k, f, s in pool(shot, J, a.budget, a.jobs)}
    print(
        f'{len(res)} of {len(R)} shots ready, {sum(1 for f,s in res.values() if s)} rendered now, {time.time()-t0:.0f}s'
    )
    if len(res) < len(R):
        print('Run the same command again to continue.')
        return
    if time.time() - t0 > a.budget * 0.6:
        print('All shots are ready. Run the same command again to continue with the sound and the joining.')
        return
    F = float(P.fps)
    L = []
    for i, r in enumerate(R):  # dissolve: the tail of the shot before fades out over this one
        f = res[r['id']][0]
        if r['xf'] or r['tail']:
            pv = res[R[i - 1]['id']][0] if r['xf'] else ''
            o = f[:-4] + '_' + hashlib.md5(f"{pv}{r['xf']}{r['n']}{R[i-1]['n']}".encode()).hexdigest()[:8] + '.mp4'
            if not os.path.exists(o):
                c = ['ffmpeg', '-v', 'error', '-y', '-i', f]
                fc = '[0:v]null[v]'
                if r['xf']:
                    c += ['-i', pv]
                    fc = f"[1:v]trim=start_frame={R[i-1]['n']},setpts=PTS-STARTPTS,format=yuva420p,fade=t=out:st=0:d={r['xf']/F:.4f}:alpha=1[p];[0:v][p]overlay=eof_action=pass,format=yuv420p[v]"
                q = run(
                    c
                    + [
                        '-filter_complex',
                        fc,
                        '-map',
                        '[v]',
                        '-frames:v',
                        str(r['n']),
                        '-c:v',
                        'libx264',
                        '-preset',
                        'fast',
                        '-crf',
                        '15',
                        '-pix_fmt',
                        'yuv420p',
                        '-color_range',
                        'tv',
                        '-colorspace',
                        'bt709',
                        '-color_primaries',
                        'bt709',
                        '-color_trc',
                        'bt709',
                        '-video_track_timescale',
                        '120000',
                        '-f',
                        'mp4',
                        o + '.part',
                    ]
                )
                if q.returncode:
                    die(q.stderr.decode()[-300:])
                os.replace(o + '.part', o)
            f = o
        L.append(f"file '{f}'\nduration {r['n']/F:.8f}\n")
    li = os.path.join(P.cache, 'list.txt')
    open(li, 'w').write(''.join(L))
    tot = sum(r['n'] for r in R) / F
    song = P.song()
    inp = ['-f', 'concat', '-safe', '0', '-i', li]
    if song and not os.path.exists(song):
        die('song not found: ' + song)
    au = os.path.join(P.cache, 'mix.wav')
    M = sound.report(P, R, os.path.basename(out)[:-4], True)
    q = subprocess.run(
        [
            'ffmpeg',
            '-v',
            'error',
            '-y',
            '-f',
            'f32le',
            '-ar',
            '48000',
            '-ac',
            '2',
            '-i',
            '-',
            '-af',
            # raised voices, laughs and claps have high peaks, and AAC adds a little more
            'alimiter=limit=0.7:attack=4:release=120:level=0' if P.raised else 'alimiter=limit=0.94:level=0',
            '-c:a',
            'pcm_s24le',
            au,
        ],
        input=M.tobytes(),
        stderr=subprocess.PIPE,
    )
    q.returncode and die(q.stderr.decode()[-300:])
    del M
    q = run(
        ['ffmpeg', '-v', 'error', '-y']
        + inp
        + [
            '-i',
            au,
            '-map',
            '0:v',
            '-map',
            '1:a',
            '-t',
            f'{tot:.3f}',
            '-c:v',
            'copy',
            '-video_track_timescale',
            '120000',
            '-c:a',
            'aac',
            '-b:a',
            '320k',
            '-movflags',
            '+faststart',
            '-f',
            'mp4',
            out + '.part',
        ]
    )
    os.remove(au)
    if q.returncode:
        die(q.stderr.decode()[-600:])
    os.replace(out + '.part', out)
    save_version(P, os.path.basename(out)[:-4], plan)
    print('Done:', out, mmss(tot))
    if a.draft:
        print('Next: let the user watch all of it with sound. After a clear yes: hl.py approve draft')


def cmd_sound(a):
    P = Proj(a.project)
    sound.report(P, timeline(P))


def film_arg(P, f):
    for q in (f, P.p('renders', f), P.p('renders', f + '.mp4')):
        if os.path.exists(q):
            return q
    die('film not found: ' + f)


SEG = 600  # frames. Whole-film steps work in pieces of about 20 seconds, each saved


def film_info(f):
    s = json.loads(
        run(
            [
                'ffprobe',
                '-v',
                'error',
                '-select_streams',
                'v:0',
                '-show_entries',
                'stream=nb_frames,avg_frame_rate,width,height',
                '-of',
                'json',
                f,
            ]
        ).stdout
    )['streams'][0]
    n = int(s['nb_frames'])
    return (
        n,
        Fraction(s['avg_frame_rate']),
        s['width'],
        s['height'],
        [(j, j * SEG, min(SEG, n - j * SEG)) for j in range(-(-n // SEG))],
    )


def film_sig(f, *x):
    st = os.stat(f)
    return hashlib.md5(repr((3, os.path.abspath(f), st.st_size, st.st_mtime, x)).encode()).hexdigest()[:12]


def cut(f, s, F):
    return (['-ss', f'{float((s-.5)/F):.5f}'] if s else []) + ['-i', f]


def look_part(q):
    f, F, w, h, s, n, o = q
    lead = 1 if s else 0
    p = subprocess.Popen(
        ['ffmpeg', '-v', 'quiet', '-threads', '2']
        + cut(f, s - lead, F)
        + [
            '-an',
            '-vf',
            f'setpts=PTS-STARTPTS,scale={w}:{h}:flags=area',
            '-frames:v',
            str(n + lead),
            '-f',
            'rawvideo',
            '-pix_fmt',
            'bgr24',
            '-',
        ],
        stdout=subprocess.PIPE,
        bufsize=w * h * 6,
    )
    prev = None
    held = black = got = 0
    T = []
    for i in range(s - lead, s + n):
        b = p.stdout.read(w * h * 3)
        if len(b) < w * h * 3:
            break
        x = np.frombuffer(b, np.uint8).reshape(h, w, 3)
        g = cv2.resize(x, (96, 54), interpolation=cv2.INTER_AREA).astype(np.int16)
        if prev is not None:
            held += bool(np.abs(g - prev).mean() < 0.02)
        prev = g
        if i < s:
            continue
        black += bool(g.mean() < 6)
        got += 1
        sec = int(np.floor(i / float(F) + 1e-6))  # rounding up here once left a single picture on every 29.97 fps sheet
        if i == int(np.ceil(sec * float(F) - 1e-6)):
            cv2.imwrite(f'{o}_{sec:05d}.jpg', x, [1, 92])
            T.append(sec)
    p.stdout.close()
    p.wait()
    jsave(dict(held=held, black=black, got=got, T=T), o + '.json')
    return o


def finished_faces(P, R, f, F, a):  # the same faces, as filmed and in the finished film
    def one(r):
        n = int(r['n'] * 0.5)
        im = grab(P, r, n / max(1, r['n'] - 1))
        q = run(
            ['ffmpeg', '-v', 'quiet']
            + cut(f, r['f0'] + n, F)
            + ['-frames:v', '1', '-vf', 'scale=960:-2', '-f', 'image2pipe', '-c:v', 'bmp', '-']
        ).stdout
        b = cv2.imdecode(np.frombuffer(q, np.uint8), 1) if q else None
        return r['id'], None if im is None else view(P, r, im, n / max(1, r['n'] - 1), 960), b

    with ThreadPoolExecutor(max(1, a.jobs // 2)) as ex:
        Q = list(ex.map(one, [r for r in R if r.get('fit') != 'blur']))
    g = grades(P, R)
    n, X = lightened(Q)
    X = [x for x in X if not (g[x[0]] or {}).get('lighten')]
    print(f"Faces in the finished film: {n} compared, lighter than filmed: {len(X) or 'none'}")
    for i, (d, q) in X:
        print(f"   look at  {i} {mmss(R[int(i)-1]['t0'])} {R[int(i)-1]['source']}: {q:.2f} to {q+d:.2f}")


def cmd_goldfish(a):
    P = Proj(a.project)
    t0 = time.time()
    f = film_arg(P, a.film)
    v = P.p('versions', os.path.splitext(os.path.basename(f))[0], 'timeline.csv')
    R = timeline(P, v if os.path.exists(v) else None)
    n, F, W, H, S = film_info(f)
    h = int(300 * H / W) // 2 * 2
    g = film_sig(f, 'look')
    o = lambda j: os.path.join(P.cache, f'g_{g}_{j:03d}')
    pool(
        look_part,
        [(f, F, 300, h, s, c, o(j)) for j, s, c in S if not os.path.exists(o(j) + '.json')],
        a.budget,
        max(1, a.jobs // 2),
        True,
    )
    left = sum(not os.path.exists(o(j) + '.json') for j, _, _ in S)
    if left:
        print(f'{len(S)-left} of {len(S)} parts reviewed. Run the same command again to continue.')
        return
    Q = [jload(o(j) + '.json') for j, _, _ in S]
    i = sum(q['got'] for q in Q)
    held = sum(q['held'] for q in Q)
    black = sum(q['black'] for q in Q)
    C = [(cv2.imread(f'{o(j)}_{s:05d}.jpg'), mmss(s)[:-2], s % 8 == 0) for (j, _, _), q in zip(S, Q) for s in q['T']]
    b = os.path.splitext(os.path.basename(f))[0]
    os.makedirs(P.p('review') + '/', exist_ok=True)
    fs = tile(C, 8, 300, int(300 * P.H / P.W) + 6, P.p('review', b + '_goldfish_%02d.jpg'), 64 if P.W >= P.H else 24)
    T = i / float(F)
    need = int(np.floor((i - 1) / float(F) + 1e-6)) + 1
    e = run(['ffmpeg', '-hide_banner', '-i', f, '-vn', '-af', 'ebur128=peak=true', '-f', 'null', '-']).stderr.decode()[
        -900:
    ]
    v = re.findall(r'(I|Peak):\s+(-?[\d.]+)', e)
    ex = sum(r['n'] for r in R)
    print('\n'.join(fs))
    print(
        f"{mmss(T)}, {i} frames (timeline asks for {ex}{'' if ex==i else ', MISMATCH'}), repeated frames {held}, black frames {black} (the final fade is normal), sound "
        + ', '.join(f'{k} {x}' for k, x in v[-2:])
    )
    print(
        f"Pictures on the sheets: {len(C)} of {need}"
        + ('' if len(C) == need else '. MISMATCH, do not trust these sheets')
    )
    finished_faces(P, R, f, F, a)
    print('\nOne row is 8 seconds. For each: hold, soft or drop?')
    for w in range(0, int(T) + 1, 8):
        print(
            f'  {mmss(w)[:-2]:>5}',
            ' / '.join(r['what'][:34] or r['source'] for r in R if r['t0'] < w + 8 and r['t0'] + r['d'] > w),
        )


def cmd_export(a):
    P = Proj(a.project)
    t0 = time.time()
    f = film_arg(P, a.film)
    n, F, W, H, S = film_info(f)
    d = n / float(F)
    ab = 96 if a.mb < 40 else 160
    vb = int(a.mb * 8e3 * 0.945 / d - ab)
    o = P.p('renders', f'{os.path.splitext(os.path.basename(f))[0]}_{a.height}p_{a.mb:g}mb.mp4')
    if os.path.exists(o):
        die(o + ' exists.')
    if vb < 350:
        print(f'Warning: only {vb} kbps for the picture. It will look rough. Use a bigger limit or a smaller height.')
    vb = max(80, min(vb, 8000))
    g = film_sig(f, a.mb, a.height)
    q_ = lambda j: os.path.join(P.cache, f'x_{g}_{j:03d}.mp4')
    s_ = f'setpts=PTS-STARTPTS,scale=-2:{a.height}:flags=lanczos,hqdn3d=1.5:1.2:3:3,format=yuv420p'
    for j, s, c in S:
        x = q_(j)
        if os.path.exists(x):
            continue
        if time.time() - t0 > a.budget:
            print(f'{j} of {len(S)} parts ready. Run the same command again to continue.')
            return
        enc = [
            '-an',
            '-vf',
            s_,
            '-frames:v',
            str(c),
            '-c:v',
            'libx264',
            '-preset',
            'medium',
            '-b:v',
            f'{vb}k',
            '-maxrate',
            f'{int(vb*2.6)}k',
            '-bufsize',
            f'{vb*5}k',
            '-profile:v',
            'high',
            '-g',
            '120',
            '-passlogfile',
            x,
        ]
        for k in (
            ['-pass', '1', '-f', 'null', '-'],
            ['-pass', '2', '-video_track_timescale', '120000', '-f', 'mp4', x + '.part'],
        ):
            r = run(['ffmpeg', '-v', 'error', '-y'] + cut(f, s, F) + enc + k)
            if r.returncode:
                die(r.stderr.decode()[-300:])
        os.replace(x + '.part', x)
    li = os.path.join(P.cache, 'export.txt')
    open(li, 'w').write(''.join(f"file '{q_(j)}'\nduration {c/float(F):.8f}\n" for j, _, c in S))
    r = run(
        [
            'ffmpeg',
            '-v',
            'error',
            '-y',
            '-f',
            'concat',
            '-safe',
            '0',
            '-i',
            li,
            '-i',
            f,
            '-map',
            '0:v',
            '-map',
            '1:a',
            '-c:v',
            'copy',
            '-c:a',
            'aac',
            '-b:a',
            f'{ab}k',
            '-t',
            f'{d:.3f}',
            '-movflags',
            '+faststart',
            '-f',
            'mp4',
            o + '.part',
        ]
    )
    if r.returncode:
        die(r.stderr.decode()[-300:])
    os.replace(o + '.part', o)
    z = os.path.getsize(o) / 1e6
    print(
        f'{o}: {z:.1f} MB at {vb} kbps'
        + ('' if z <= a.mb else f'. OVER the {a.mb:g} MB limit, export again with a smaller --mb')
    )


# ---------- Apple Photos ----------
def filmed_last(P, name):  # when the last filmed clip of this film was made: (time, clip) or None
    f = P.p('versions', name, 'timeline.csv')
    f = f if os.path.exists(f) else P.p('timeline.csv')
    C = []
    for r in rows(f) if os.path.exists(f) else []:
        k = P.name((r.get('source') or '').strip())
        m = P.media.get(k)
        if m:
            C.append((m['kind'] == 'video', m['taken'] + (ts(r['in']) if r.get('in') else 0), k))
    return max(C)[1:] if C else None  # a clip counts before a photo, because photos can lose their date


def when(d, z):  # the date the user confirmed, with its time zone
    import zoneinfo

    try:
        t = datetime.datetime.strptime(d.strip(), '%Y-%m-%d %H:%M')
    except ValueError:
        die(f'"{d}" is not a date and time. Example: --date "2026-01-10 18:30"')
    try:
        t = t.replace(tzinfo=zoneinfo.ZoneInfo(z))
    except Exception:
        die(f'"{z}" is not a time zone name. Example: America/New_York')
    u = t.astimezone(datetime.timezone.utc)
    if u.astimezone(t.tzinfo).replace(tzinfo=None) != t.replace(tzinfo=None):
        die(f'{d} does not exist in {z}, because the clocks went forward. Ask the user for the time again')
    if not 1970 < t.year < 2100:
        die(f'the year {t.year} cannot be right. Ask the user for the date again')
    return t, u


def apple_tags(f, T):  # ffmpeg can write these tags too, but in a place where Apple's own software does not find them
    box = lambda k, *b: struct.pack('>I', 8 + sum(map(len, b))) + k + b''.join(b)
    num = lambda *n: struct.pack(f'>{len(n)}I', *n)
    keys = [box(b'mdta', k.encode()) for k in T]
    vals = [box(num(i + 1), box(b'data', num(1, 0), str(v).encode())) for i, v in enumerate(T.values())]
    hdlr = box(b'hdlr', num(0, 0), b'mdta', num(0, 0, 0), b'\0\0')
    meta = box(b'meta', hdlr, box(b'keys', num(0, len(T)), *keys), box(b'ilst', *vals))
    with open(f, 'r+b') as o:
        end = o.seek(0, 2)
        at = n = 0
        k = b''
        while at < end:  # the index of the film, called moov, is the last part of the file, so it can grow
            o.seek(at)
            n, k = struct.unpack('>I4s', o.read(8))
            here = at
            at += struct.unpack('>Q', o.read(8))[0] if n == 1 else n or end - at
        if k != b'moov' or n < 8 or at != end:
            die('the dates could not be written, the file is not built as expected.')
        o.seek(end)
        o.write(meta)
        o.seek(here)
        o.write(num(n + len(meta)))


def cmd_apple(a):
    P = Proj(a.project)
    t0 = time.time()
    n = film_name(a.film)
    f = P.p('renders', n + '.mp4')
    ok = (approvals(P).get('final') or {}).get(n)
    if not ok:
        die(f'the user has not said that {n} is final, so run hl.py approve final {n} after a clear yes.')
    if not os.path.exists(f) or os.path.getsize(f) != ok['bytes']:
        die(f'{n} is not the film that was approved as final, so ask the user again and run hl.py approve final {n}.')
    o = P.p('renders', n + '_apple_photos.mov')
    if os.path.exists(o):
        die(o + ' exists. It is never overwritten.')
    if not a.date:
        q = filmed_last(P, n)
        z = P.cfg.get('tz')
        if q:
            d = time.strftime('%Y-%m-%d %H:%M', time.localtime(q[0]))
            print(
                f"Suggestion: {d}, time zone {z or 'NOT SET'}. That is when {q[1]}, the last filmed clip in this film, was made."
            )
        else:
            print('No suggestion: the clips of this film are not in the log.')
        print(
            'Nothing was made yet. Some cameras store local time as if it were UTC, so this can be hours off, and the time zone can be wrong.\n'
            + 'Ask the user to confirm the date, the time and the time zone. Then: '
            + f'hl.py apple {n} --date "YYYY-MM-DD HH:MM" --tz America/New_York'
        )
        return
    if not a.tz:
        die(
            'the time zone is missing, so ask the user where it was filmed and add --tz, for example --tz America/New_York.'
        )
    t, u = when(a.date, a.tz)
    N, F, _, _, _ = film_info(f)
    c = 240  # frames. Short parts, because one part must also finish in time on a slow computer
    S = [(j, j * c, min(c, N - j * c)) for j in range(-(-N // c))]
    g = film_sig(f, 'apple', 23, c)
    q_ = lambda j: os.path.join(P.cache, f'a_{g}_{j:03d}.mp4')
    tag = ['-color_range', 'tv', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709']
    for j, s, c in S:
        x = q_(j)
        if os.path.exists(x):
            continue
        if time.time() - t0 > a.budget:
            print(f'{j} of {len(S)} parts ready. Run the same command again to continue.')
            return
        enc = ['-an', '-vf', 'setpts=PTS-STARTPTS,format=yuv420p', '-frames:v', str(c), '-c:v', 'libx264']
        enc += ['-profile:v', 'high', '-preset', 'medium', '-crf', '23', *tag, '-video_track_timescale', '120000']
        r = run(['ffmpeg', '-v', 'error', '-y', *cut(f, s, F), *enc, '-f', 'mp4', x + '.part'])
        if r.returncode:
            die(r.stderr.decode()[-300:])
        os.replace(x + '.part', x)
    li = os.path.join(P.cache, 'apple.txt')
    open(li, 'w').write(''.join(f"file '{q_(j)}'\nduration {c/float(F):.8f}\n" for j, _, c in S))
    name = P.brief.get('title') or P.brief.get('event') or n
    utc, local = u.strftime('%Y-%m-%dT%H:%M:%S.000000Z'), t.strftime('%Y-%m-%dT%H:%M:%S%z')
    meta = ['-metadata', f'creation_time={utc}', '-metadata', f'title={name}']
    c = ['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', li, '-i', f, '-map', '0:v', '-map', '1:a?']
    c += ['-c', 'copy', '-map_metadata', '-1', *meta, '-video_track_timescale', '120000']
    # apple_tags needs the index last in the file, and some ffmpeg installs put it first unless told not to
    r = run(c + ['-movflags', '-faststart', '-f', 'mov', o + '.part'])
    if r.returncode:
        die(r.stderr.decode()[-300:])
    apple_tags(o + '.part', {'com.apple.quicktime.creationdate': local, 'com.apple.quicktime.title': name})
    A, B = facts_of(f), facts_of(o + '.part')
    bad = [k for k in ('frames', 'width', 'height', 'rate', 'sound') if A[k] != B[k]]
    bad += ['length'] if abs(A['seconds'] - B['seconds']) > 0.05 else []
    bad += ['UTC date'] if B['utc'][:19] != utc[:19] else []
    bad += ['date with time zone'] if B['local'] != local else []
    if bad:
        os.remove(o + '.part')
        for j, _, _ in S:
            os.remove(q_(j))
        die('the copy does not match the film: ' + ', '.join(bad) + '. Nothing was kept. Run the same command again.')
    os.replace(o + '.part', o)
    os.utime(o, (time.time(), u.timestamp()))
    for j, _, _ in S:
        os.remove(q_(j))  # only the working parts of this copy
    x, y = os.path.getsize(f) / 1e6, os.path.getsize(o) / 1e6
    print(
        f"{o}\nFrames: {B['frames']}, same as the film. Length: {B['seconds']:.2f}s, the film has {A['seconds']:.2f}s"
    )
    print(f"Date: {B['local']}, in UTC {B['utc'][:19]}. Title: {name}")
    print(
        f'Size: {y:.1f} MB, '
        + (
            f'{100 * (1 - y / x):.0f}% smaller than the film ({x:.1f} MB)'
            if y < x
            else f'NOT smaller than the film ({x:.1f} MB)'
        )
    )


def facts_of(f):  # what ffprobe says about a finished film. The sound is compared packet by packet
    j = json.loads(run(['ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json', f]).stdout)
    v = next(s for s in j['streams'] if s['codec_type'] == 'video')
    t = j['format'].get('tags', {})
    return dict(
        frames=int(v['nb_frames']),
        width=v['width'],
        height=v['height'],
        rate=Fraction(v['avg_frame_rate']),
        seconds=float(j['format']['duration']),
        sound=run(['ffmpeg', '-v', 'error', '-i', f, '-map', '0:a?', '-c', 'copy', '-f', 'md5', '-']).stdout,
        utc=t.get('creation_time', ''),
        local=t.get('com.apple.quicktime.creationdate', ''),
    )


def next_step(P):  # (the next command, what a render still waits for)
    try:
        _, _, _, fp = plan_now(P)
    except SystemExit:
        return 'hl.py check, crop, grade, preview, sound, then hl.py plan', ''
    w = missing(P, fp)
    if w:
        k = [x for x in ('approve plan', 'approve draft', 'render --draft', 'plan') if 'hl.py ' + x in w][0]
        return 'hl.py ' + k + (', after a clear yes' if 'approve' in k else ''), w
    for n in sorted(os.listdir(P.p('versions', ''))) if os.path.isdir(os.path.join(P.d, 'versions')) else []:
        q = jload(os.path.join(P.d, 'versions', n, 'plan.json')) or {}
        if n != 'draft' and q.get('fingerprint') == fp and os.path.exists(P.p('renders', n + '.mp4')):
            if n in (approvals(P).get('final') or {}):
                return f'nothing is open. For a copy for Apple Photos: hl.py apple {n}', ''
            return f'hl.py goldfish {n}, and hl.py approve final {n} when the user says it is final', ''
    return 'hl.py render --out NAME', ''


def cmd_status(a):  # where a project stands, for coming back later
    P = Proj(a.project)
    n = sum(m['kind'] != 'song' for m in P.media.values())
    ok = sum(m['kind'] != 'song' and not m.get('bad') and bool(lg(P, k)) for k, m in P.media.items())
    b = P.brief
    gone = [m['file'] for m in P.media.values() if not os.path.exists(P.path(m))]
    vs = (
        sorted(
            (f for f in os.listdir(P.p('renders', '')) if f.endswith('.mp4')),
            key=lambda f: os.path.getmtime(P.p('renders', f)),
        )
        if os.path.isdir(os.path.join(P.d, 'renders'))
        else []
    )
    t = os.path.exists(os.path.join(P.d, 'timeline.csv'))
    who = any(p.get('who') for p in b['people'])
    print(
        f"{P.d}\nStory: {b['story_in_one_line'] or '(not written)'}\nFiles: {n}, thumbnails ready for {ok}\nSong: {os.path.basename(P.song()) or '(none)'}{'' if P.song_ok() else ', NOT APPROVED by the user yet'}. Mood: {b.get('song_mood') or '(not asked)'}. Music dip under voices: {'%g dB' % P.snd['duck'] if P.snd['duck'] else 'off'}\nFilm look: {(P.flook['name'] or 'set by hand' if b.get('look_picked') else 'NOT PICKED by the user yet') if P.v2 else 'colour from before v2.4'}. More footage coming: {b.get('more_footage') or '(not asked)'}\nPeople: "
        + (', '.join(f"{p['tag']} = {p.get('who') or '?'} ({p.get('want','')})" for p in b['people']))
        + f"\nPhotos: {len(photos(P))} usable, wanted: {wants(P) or '(not asked)'}. Opening title: {'on' if (b.get('opening_title') or {}).get('on') else 'off'}"
        + f"\nTimeline: {'yes' if t else 'not yet'}\nFilms, oldest first: {', '.join(vs) or 'none'}"
    )
    step, w = next_step(P) if t and who and not gone else ('', '')
    A = approvals(P)
    said = lambda k: 'no' if not A.get(k) else ('skipped ' if A[k].get('skipped') else 'yes ') + A[k]['when'][:16]
    print(
        f"Approved by the user: timeline page {said('plan')}, draft {said('draft')}, final {', '.join(A.get('final') or {}) or 'none'}"
    )
    if w:
        print('Before a render:', w[0].upper() + w[1:])
    if gone:
        print(f'MISSING: {len(gone)} source files, for example {gone[0]}. Is the drive or folder connected?')
    bad = [m['file'] for m in P.media.values() if m.get('bad')]
    bad and print('Unreadable:', ', '.join(bad))
    for q in ('README.md', 'lessons.md'):
        if os.path.exists(os.path.join(P.d, q)):
            print('Read next:', q)
    print(
        'Next:',
        (
            'find the missing files'
            if gone
            else (
                'hl.py log'
                if ok < n - len(bad)
                else (
                    ('hl.py styles, ' if P.v2 else '') + 'ask who is who, fill brief.json'
                    if not who
                    else ('write timeline.csv' if not t else step)
                )
            )
        ),
    )


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    S = A.add_subparsers(dest='c', required=True)
    n = os.cpu_count() or 4

    def add(k, h=''):
        q = S.add_parser(k, help=h)
        q.add_argument('--project', default=None if k == 'new' else '.')
        q.add_argument('--budget', type=float, default=1e9)
        q.add_argument('--jobs', type=int, default=n)
        return q

    q = add('new')
    q.add_argument('drop', nargs='+')
    q.add_argument('--skip', nargs='*', default=[])
    q.add_argument('--include', nargs='*', default=[])
    q.add_argument('--tz')
    add('status')
    add('log')
    add('look').add_argument('spans', nargs='+')
    q = add('styles')
    q.add_argument('spans', nargs='*')
    q.add_argument('--pick')
    q.add_argument('--set', nargs='+')
    q = add('song')
    q.add_argument('file', nargs='?')
    q.add_argument('--approve', action='store_true')
    add('sound')
    q.add_argument('--order')
    add('check')
    add('crop').add_argument('--redo', action='store_true', help='also replaces crops you set by hand')
    q = add('grade')
    q.add_argument('--redo', action='store_true')
    q.add_argument('--set', nargs='+')
    add('preview').add_argument('--only')
    add('repeats')
    q = add('render')
    q.add_argument('--draft', action='store_true')
    q.add_argument('--out')
    add('plan')
    q = add('approve')
    q.add_argument('step', choices=['plan', 'draft', 'final'])
    q.add_argument('film', nargs='?')
    q.add_argument('--skip', action='store_true', help='the user does not want to watch a draft')
    q = add('apple')
    q.add_argument('film')
    q.add_argument('--date')
    q.add_argument('--tz')
    add('goldfish').add_argument('film')
    q = add('export')
    q.add_argument('film')
    q.add_argument('--mb', type=float, default=24)
    q.add_argument('--height', type=int, default=720)
    a = A.parse_args()
    for t in ('ffmpeg', 'ffprobe'):
        if not shutil.which(t):
            die(t + ' is missing. On a Mac: brew install ffmpeg')
    globals()['cmd_' + a.c](a)


if __name__ == '__main__':
    main()
