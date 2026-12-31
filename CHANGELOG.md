# Changelog

## 2.8.1, 31 December 2026
- Fixed: `hl.py apple` stopped with "the dates could not be written" in Claude's cloud workspace, and with any ffmpeg that puts the index of the film first.
- Nothing else changed. Films and approvals from 2.8 stay valid.

## 2.8, 31 December 2026
- Timeline page: `hl.py plan` shows every shot with a picture, its sound, and what changed since the last film you could watch.
- Every render waits for your yes: first to the timeline page, then to a draft. Any change to picture or sound needs a new yes.
- `hl.py apple v3` makes a smaller copy for Apple Photos, with the date and time zone that you confirmed.
- The repeat check saves its progress, so it also finishes in a shell with a time limit.
- The notices say what the two detection models were trained on, as far as that is known.
- Films from older versions render the same. They need the approvals too.

## 2.7, 30 December 2026
- Photos: asks if you want them, how many, and posed or candid. Also asks if any clip must play in full.
- The music dips smoothly under voices, laughs and play, and voices are raised above it. One setting for the film, one for a shot.
- Warns when a photo or clip repeats a moment that is already in the film, and suggests swaps.
- Shows the exact first and last frame of every moving photo, and warns when a face or head is cut.
- Opening title: on or off, text and length. It is off by default.
- Films from older versions render the same. The dip and the opening title stay off in them until you turn them on.

## 2.6, 30 December 2026
- The project folder is now called `_memontage`. It is made in the root of the folder that holds your videos.
- The tools are installed in `_memontage/tools`. `hl.py new` does this by itself and never replaces tools that are already there.
- Older projects in a `_highlight` folder still open and render the same. They stay where they are.

## 2.5.1, 30 December 2026
First public release. Films come out the same as with 2.5.

- The code is laid out so that people can read it. Nothing it does has changed.
- Clear messages when a Python package or ffmpeg is missing.
- The guide covers Claude Code on your own computer.
- `python3 tests/test_memontage.py --keep` saves the sample film, so you can see one without your own footage.
- The README says more exactly what is sent to Claude.

## 2.5, 30 December 2026
New name: Memontage. Versions 1 to 2.5 were private.

- iPhone photos are read with `pi-heif`, which has no GPL encoder inside. `pillow-heif` still works.
- License files travel with both model files.
- A project made with 2.3 or 2.4 opens and renders the same.

## 2.4
- No face is made lighter than it was filmed. The kit checks this in the plan and in the finished film.
- Three film looks on your own clips before the first full render, and one look setting for every camera.
- Food, leaves and wood are no longer graded as skin when no clear face is in the shot.
- Phone clips in full colour range are converted while they are read.
- Title size, seconds or share per person, and a fixed review sheet.

## 2.3
- Clip sound starts before its cut and fades slowly after it. The music carries on under every cut.
- Three sound checks: abrupt endings, speech cut by a fade, and clip sound heard outside its own shot.
- The user approves the song before the first full render.

## 2.2
- Long clips and 4K HDR phone clips are logged in saved parts.
- Photos and phone clips are sorted in the time zone of the event.
