# Third party notices

## Bundled in this repository

| File | What it is | Source | License |
|---|---|---|---|
| `memontage/scripts/face_model.onnx` | YuNet face detection, `face_detection_yunet_2023mar.onnx`, unchanged | [OpenCV Zoo](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) | MIT |
| `memontage/scripts/speech_model.onnx` | Silero VAD 6.3, `silero_vad_16k_op15.onnx`, unchanged | [silero-vad](https://github.com/snakers4/silero-vad) | MIT |

Everything else in this repository is part of Memontage, under Apache 2.0.

Checked on 31 December 2026. The tests fail if one of these files changes.

| File | SHA-256 |
|---|---|
| `face_model.onnx` | `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` |
| `speech_model.onnx` | `59892301a48e373121ff29ef512598b4e5ff7ebba1a461e05d490fb3c21b354b` |

## What the models were trained on

**YuNet, the face model.** It was trained on WIDER FACE, 32,203 pictures found through search engines. Hugging Face lists that
set under CC BY-NC-ND 4.0, which does not allow commercial use. The model itself is published as MIT. Whether the terms of
the photos reach the model is not settled. The photos are not in this repository. If you want to sell something built on it,
get legal advice or replace the model.

**Silero VAD, the speech model.** Its makers do not name the recordings, their size or their terms. Their
[README](https://github.com/snakers4/silero-vad) says it was trained on "huge corpora that include over 6000 languages". Their
[FAQ](https://github.com/snakers4/silero-vad/wiki/FAQ) says that papers, datasets and training code are not published. The
model itself is published as MIT. The same advice holds if you want to sell something built on it.

## Installed by you, not bundled

These are not in this repository. You install them yourself, and their own terms apply. Checked on 31 December 2026.
Versions and contents can change, so look at the package you install.

| Package | Its own license | What its ready-made download also carries |
|---|---|---|
| ffmpeg (a separate program) | LGPL 2.1 or later, or GPL if built with parts such as x264 | Depends on the build |
| numpy | BSD 3-Clause, with parts under 0BSD, MIT and CC0 1.0 | OpenBLAS |
| opencv-python | Apache 2.0, its packaging scripts MIT | FFmpeg libraries, LGPL 2.1. Version 5.1.0.95 for Apple silicon carries no x264 or x265. Mac downloads we opened before did, and those are GPL. The Linux download carries Qt, LGPL 3 |
| pillow | MIT-CMU | Common image libraries |
| rawpy | MIT | LibRaw, LGPL 2.1 or CDDL |
| pi-heif | BSD 3-Clause | libheif and libde265, LGPL 3, so its makers put the whole download under LGPL 3 |
| onnxruntime | MIT | See its own third party notices |

**If you only use Memontage,** none of this asks anything of you beyond the usual terms of each package.

**If you build an app or installer that packs these inside it,** you are the one distributing them. Then the GPL and
LGPL parts matter. Look inside the exact version you pack. Use builds without x264 and x265, or follow the GPL for the whole package. Get legal advice first.

`pillow-heif` also works as a photo reader, but its download carries the x265 encoder, which is GPL. Memontage only reads
photos, so it uses `pi-heif`.

## License texts for the bundled files

### YuNet face detection

```
MIT License

Copyright (c) 2020 Shiqi Yu <shiqi.yu@gmail.com>

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### Silero VAD

```
MIT License

Copyright (c) 2020-present Silero Team

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
