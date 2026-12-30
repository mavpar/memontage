# Third party notices

## Bundled in this repository

| File | What it is | Source | License |
|---|---|---|---|
| `memontage/scripts/face_model.onnx` | YuNet face detection, `face_detection_yunet_2023mar.onnx`, unchanged | [OpenCV Zoo](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) | MIT |
| `memontage/scripts/speech_model.onnx` | Silero VAD 6.3, `silero_vad_16k_op15.onnx`, unchanged | [silero-vad](https://github.com/snakers4/silero-vad) | MIT |

Everything else in this repository is part of Memontage, under Apache 2.0.

## Installed by you, not bundled

These are not in this repository. You install them yourself, and their own terms apply. Checked on 30 December 2026.
Versions and contents can change, so look at the package you install.

| Package | Its own license | What its ready-made download also carries |
|---|---|---|
| ffmpeg (a separate program) | LGPL 2.1 or later, or GPL if built with parts such as x264 | Depends on the build |
| numpy | BSD 3-Clause and others | OpenBLAS |
| opencv-python | Apache 2.0 | FFmpeg libraries. The Mac downloads we opened also carry x264 and x265, which are GPL. The Linux download carries Qt |
| pillow | MIT-CMU | Common image libraries |
| rawpy | MIT | LibRaw, LGPL 2.1 or CDDL |
| pi-heif | BSD 3-Clause | libheif and libde265, LGPL 3 |
| onnxruntime | MIT | See its own third party notices |

**If you only use Memontage,** none of this asks anything of you beyond the usual terms of each package.

**If you build an app or installer that packs these inside it,** you are the one distributing them. Then the GPL and
LGPL parts matter. Use builds without x264 and x265, or follow the GPL for the whole package. Get legal advice first.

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
