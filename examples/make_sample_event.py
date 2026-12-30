#!/usr/bin/env python3
# Memontage. Copyright 2026 mavparadeza. SPDX-License-Identifier: Apache-2.0
"""Makes a small made-up event to try Memontage with: four clips, one photo and a tune. No real people, places or music.
Usage: python3 examples/make_sample_event.py [FOLDER]"""

import os, shutil, subprocess, sys

if not shutil.which('ffmpeg'):
    sys.exit('STOP: ffmpeg is missing. On a Mac: brew install ffmpeg')

D = sys.argv[1] if len(sys.argv) > 1 else 'sample_event'
os.makedirs(D, exist_ok=True)


def ff(*a):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', *a], check=True)


for i, (name, src, tone) in enumerate(
    (
        ('CLIP_01', 'testsrc2', 330),
        ('CLIP_02', 'smptehdbars', 392),
        ('CLIP_03', 'testsrc2', 440),
        ('CLIP_04', 'rgbtestsrc', 494),
    )
):
    ff(
        '-f',
        'lavfi',
        '-i',
        f'{src}=s=1280x720:r=30000/1001:d=8',
        '-f',
        'lavfi',
        '-i',
        f"aevalsrc='0.15*sin(2*PI*{tone}*t)*(0.6+0.4*sin(2*PI*0.8*t))':d=8",
        '-vf',
        f'hue=h={i*60}',
        '-metadata',
        f'creation_time=2026-01-10T1{i}:00:00Z',
        '-c:v',
        'libx264',
        '-preset',
        'ultrafast',
        '-pix_fmt',
        'yuv420p',
        '-c:a',
        'aac',
        '-shortest',
        os.path.join(D, name + '.mp4'),
    )
ff(
    '-f',
    'lavfi',
    '-i',
    'gradients=s=1600x1200:d=1:c0=0x335577:c1=0xddaa66',
    '-frames:v',
    '1',
    os.path.join(D, 'PHOTO_01.jpg'),
)
os.utime(os.path.join(D, 'PHOTO_01.jpg'), (1768046400, 1768046400))  # 10 January 2026, 12:00 UTC, the day of the clips
ff(
    '-f',
    'lavfi',
    '-i',
    "aevalsrc='0.25*sin(2*PI*220*t)*exp(-3*mod(t,0.5))+0.15*sin(2*PI*277*t)*exp(-3*mod(t+0.25,0.5))':d=30",
    os.path.join(D, 'tune.mp3'),
)
print('Made a sample event in', os.path.abspath(D))
