# Memontage

**Memontage turns your event clips into a highlight film.**

It is a skill for Claude. You point Claude at a folder of clips and photos from a birthday, a wedding, a reunion or a
trip. Claude looks at still frames from every clip, asks you who matters, plans a story, shows you the plan, and makes the
film on your computer. Your original files are only read, never changed.

This is an early release. Older versions were used on two real films, which took nine and twelve versions to get right. This
version fixes what went wrong there. It was tested on made-up clips and on the second film's own footage, but no new film has
been made with it yet. Expect rough edges.

## Who it is for

- You filmed an event and the clips are still sitting in a folder.
- You use Claude, and you are fine with installing a few free tools.
- You want to choose the people, the song and the look, but not cut the film by hand.

It is not a video editor with buttons, and it does not make videos without footage.

## What it does

1. **Logs** every clip and photo: sharpness, light, faces, speech and the time it was filmed.
2. **Asks** who is who, who should get more time, the mood of the music, the look, and if you want photos and a title.
3. **Plans** the film as a simple table that you can open in a spreadsheet app.
4. **Crops and grades** each shot. It is built to never make a face lighter than it was filmed, and it checks every face
   it can find.
5. **Mixes** your song with real sound from the clips. The music goes down smoothly under voices, laughs and play.
6. **Shows you the plan** as a page with a picture of every shot and what changed since the last version. It warns about
   repeated moments and heads that are cut.
7. **Makes a small draft** after your yes to the page, so you can judge rhythm, movement and sound.
8. **Renders and reviews** the full film after your yes to the draft, then makes a smaller copy for sharing, or one for Apple
   Photos with the right date.

You bring the song. Memontage does not include or make music.

### What a session looks like

A shortened, made-up example:

> **You:** Use Memontage to make a highlight film from this folder.
>
> **Claude:** 42 clips, 6 photos and one song came in. Here is a picture of the main people. Who is in the green jacket,
> who is in the white shirt, and who should get more time? Here are also three film looks on your own clips. Which one?
>
> **You:** Green jacket is the graduate, about half of the film. Look 2. Happy music, use the song in the folder.
>
> **Claude:** Here is the timeline page, with every shot cropped and graded. My two weakest shots are at 0:48 and 1:32. Can I
> use this song, and is the plan fine?
>
> **You:** The song is fine. Drop 1:32.
>
> **Claude:** Done. The new page marks what changed. Is this one a yes?
>
> **You:** Yes.
>
> **Claude:** Here is a small draft. Please watch all of it with sound. It is not as sharp as the full film will be.
>
> **You:** Good, make the film.
>
> **Claude:** Version 1 is ready, 2 minutes 40. I can't hear it or see it move, so please play it in full. Listen at 0:21,
> where a voice may be cut short.

## Limits, please read

- **Claude reviews still frames. It cannot hear sound and it cannot see motion.** The sound checks are measurements, not
  listening. Shaky shots, a bad cut on a beat or a word cut short can get through. Play every version in full yourself.
- It is made for films of about one to five minutes.
- Claude has to stay open and your computer awake while it works.
- Face detection misses faces that are small, turned away or in the dark.
- Faces were tested on ten made-up skin tones, from very light to very dark, and on footage from two real trips. That is not
  every person in every light. Check the faces in your own film.
- Voices and play are found by measuring the sound. It can miss a quiet voice, or take wind for play.
- The repeat check can miss the same moment filmed from a very different side.
- It is slow. Logging takes roughly 10 seconds for each minute of footage, and longer for 4K. Rendering takes longer still.
  Allow about 1.5 GB of free space for a 3 minute film.
- Tested on Linux, and on a Mac through the Claude desktop app. Not tested on Windows.

## Install

You need Claude with code execution turned on. In the Claude desktop app, Claude works in its own space on your computer and
installs what is missing there. For Claude Code, or to try it yourself, you also need Python 3.10 or later and
[ffmpeg](https://ffmpeg.org/download.html) (on a Mac: `brew install ffmpeg`).

**1. Add the skill to Claude**

- Download `memontage.skill` from the [Releases page](../../releases), or build it from a copy of this repository with
  `python3 tools/build_skill.py`. It lands in `dist/`.
- In the Claude app, open **Plugins** in the sidebar, choose **Add**, then **Upload plugin**, and pick the file. If your
  sidebar says **Customize**, use Customize, Skills, the plus button, Create skill, Upload a skill.
- If the app only accepts a ZIP file, rename `memontage.skill` to `memontage.zip`. It is the same file.
- Steps in the app can change. [Claude's help page](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the latest.

In Claude Code, copy the **inner** `memontage` folder, the one that holds `SKILL.md`, to `~/.claude/skills/memontage`. Do not
copy the whole repository.

**2. Give Claude your footage**

In the Claude desktop app, start a chat and connect the folder that holds your clips. This keeps the clips on your
computer. Attaching them to a chat works for a few small clips, but that uploads them.

In Claude Code, start it inside that folder.

Only install skills you trust. Everything this one runs is in `memontage/scripts/`, and you can read it first.

## Quick start

Connect your folder and say:

> Use Memontage to make a highlight film from this folder.

Claude stops to ask you things, then for your yes to the timeline page, and again for your yes to the draft. After that, give notes in plain words, such as
"more of the host" or "the cake shot is too long". Every version gets a new name, so nothing is lost.

Memontage adds one folder to the root of your videos folder, and everything it makes stays in there:

| Folder | What is in it |
|---|---|
| `_memontage/tools/` | The Memontage scripts, installed for this film |
| `_memontage/renders/` | The finished films |
| `_memontage/log/`, `review/`, `grade/` | Contact sheets, the timeline pages, checks and colour |
| `_memontage/timeline.csv`, `brief.json`, `approvals.json` | The plan, your choices, and what you said yes to |

## Try it without Claude and without your own footage

This makes a 15 second film from test patterns, runs 82 checks on the way, and takes about five minutes. The film shows that
everything works on your computer. It is not pretty, and there are no real people in it.

```
git clone https://github.com/mavpar/memontage.git
cd memontage
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 tests/test_memontage.py --keep
```

To look at the steps one by one, make the sample event with `python3 examples/make_sample_event.py`, go into `sample_event`,
and run `python3 ../memontage/scripts/hl.py new . --tz America/New_York`. Then `hl.py status` always tells you the next step. The choosing and planning
between the steps is Claude's job, following `memontage/SKILL.md`.

## Privacy

**What stays on your computer,** when you connect a folder in the desktop app: your original clips, photos and song, the
project folder `_memontage/`, and every full size film. The
same holds for Claude Code when it runs on your computer. The Memontage scripts make no internet connections of their own.
Face and speech detection run on your computer. They find that there is a face or a voice, not whose it is.

**What Claude sees:**

- Still frames from your clips and photos, on contact sheets and in previews. These show the people in them.
- Measurements, file names, and the dates and times of filming.
- What you type, including the names you give people.
- **The smaller copy of the film, and the song when you are asked to approve it,** because Claude sends them to you in the
  chat. If you don't want that, say "leave the film and the song in my folder" at the start.
- Any clip, photo or song that you attach to the chat yourself.

What Claude sees is sent to Anthropic and handled under your own account's terms and privacy settings. If a frame must not
leave your computer, take that clip out of the folder before you start.

The project folder holds frames and names too. Do not upload `_memontage/` anywhere public.

## Before you share a film

- **Ask people first.** Get consent from the people in the film before you post it. Above all, get a clear yes from the
  parent or guardian of **every child** in it, not only your own. A private link to family is safer than a public post.
- **Check your music rights.** Buying or streaming a song does not give you the right to put it in a public video. It may
  be muted, blocked or taken down. Use music you made, licensed, or that clearly allows it, and keep the proof.

## License

Memontage is under the [Apache License 2.0](LICENSE). Copyright 2026 mavpar. You may use, change and share it, also
in paid work, if you keep the license and notices. It comes with no warranty.

Two small detection models made by others are included, both under the MIT License. The face model was trained on photos
whose own terms may not allow commercial use, so read [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) before you sell
something built on it. That file also covers the tools you install yourself.

## About this project

A personal project, written with a lot of help from Claude. It is not made, endorsed or supported by Anthropic. Support is
not promised. If you report a problem, please do not attach footage of real people. A test clip or the error text is enough.
