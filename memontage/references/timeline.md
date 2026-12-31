# timeline.csv

One row per shot, in film order. The last row has source `END`, and its start is the film length. Edit it in Numbers or Excel and save as CSV.

| Column | Meaning |
|---|---|
| `section` | Free label, such as Entrance |
| `start` | Film time in seconds or m:ss. The shot runs until the next start |
| `source` | Name from `log/clips.csv` |
| `in` | Second in the clip where the shot begins. Blank for photos |
| `speed` | 1 is normal, .5 is half speed. Half needs 50 fps or more |
| `zoom` | 1 is full frame. Blank lets `hl.py crop` decide |
| `cx`, `cy` | Centre of the crop in the source, 0 to 1. For photos `0.3:0.6` moves slowly from one to the other |
| `fit` | `blur` shows the whole picture with blurred sides, for vertical clips in a wide film |
| `dissolve` | Seconds of soft blend from the shot before |
| `sound_db` | Adds the clip's own sound. -14 is clear under a song, -20 is a hint |
| `sound_lead` | Seconds this clip's sound starts before its cut. Blank uses the film's setting, 0.8 |
| `sound_tail` | Seconds it keeps fading after its cut. Blank uses the film's setting, 2.4. With 0 it fades inside its own shot |
| `music_db` | Music under this shot. Blank is automatic: it dips under voices and play when the clip's sound is on. 0 keeps it up, 10 lowers it by 10 dB |
| `tags` | People in the shot, separated by spaces. Add `callback` for a deliberate jump back in time, or a repeat that is meant |
| `what` | What happens, in a few words |

```
section,start,source,in,speed,zoom,cx,cy,fit,dissolve,sound_db,sound_lead,sound_tail,music_db,tags,what
Opening,0,CLIP_12,3.3,.5,,,,,,,,,,HERO,first look into the lens
Opening,4,CLIP_07,4.2,.5,,,,,,,,,,,hands fixing a collar
Joy,7.2,CLIP_31,1,1,,,,,,-14,,1.5,,HERO,big laugh
Heart,10.4,PHOTO_12,,,1.95,.755,.415,,.5,,,,,FRIEND,a friend laughs in the back row
,13,END,,,,,,,,,,,,,
```

Timelines made before v2.3 have no `sound_lead` and `sound_tail`, and before v2.7 no `music_db`. They still work.

Times accept seconds or m:ss. If a spreadsheet app turns `00020` into `20`, the kit still finds the clip. Names shown with a folder, such as `A/CLIP1.mp4`, mean two cards held a file with the same name. Use the name exactly as `log/clips.csv` shows it.

## What changes on the timeline page
`hl.py plan` compares the plan with the last film that could be watched, draft or full. It finds a shot again by its `source` and `in`, not by its number.

| Word | Meaning |
|---|---|
| New, Removed | The moment was not in that film, or is no longer in this one |
| Moved | Its order changed. A shot that only starts earlier or later is not moved, that is noted in grey |
| Trimmed | Longer, shorter, or another part of the same clip |
| Reframed, Speed, Sound, Colour, Dissolve | That setting changed |

# approvals.json
Written by `hl.py approve` after the user's yes. Do not type it by hand. For every step it holds the time and a fingerprint of the plan. When the plan changes in picture or sound, the fingerprint no longer fits, and the yes no longer counts. `what`, `section` and `tags` are not part of it.

# brief.json

| Field | Meaning |
|---|---|
| `story_in_one_line` | What the film is about |
| `length_seconds` | Wanted length. The song decides if there is one |
| `size` | [1920,1080], or [1080,1920] for a vertical film |
| `fps` | Set from the footage by `hl.py new`. Leave it alone |
| `people` | One entry per key person: `tag`, `who` (name and clothing), `want` (more, less, some), and `seconds` (40) or `share` ("30%"). `hl.py check` flags a gap of more than 25 percent and 3 seconds |
| `more_footage` | "no", or what is still to come |
| `must_have`, `leave_out` | Lists. `hl.py check` repeats them so you confirm them by eye |
| `song`, `song_loudness` | Song is set by `hl.py song`. Loudness -16 suits phones |
| `song_mood` | happy, calm or nostalgic, in the user's words |
| `song_approved` | Written by `hl.py song --approve` after the user's yes. Do not type it by hand |
| `sound.lead`, `sound.tail` | How long clip sound starts before a cut and fades after it. 0.8 and 2.4 seconds |
| `sound.duck` | How many dB the music goes down under voices and play. 8. With 0 it never dips. Projects made before v2.7 do not have it, so their music stays at one level |
| `sound.voice_over` | How many dB voices and play sit above the music under them. 8. The clip is raised for it, at most 12 dB over its own recording. With 0 only `sound_db` counts |
| `sound.music_end` | Seconds the music fades at the end. 5 |
| `sound.own_ending` | `auto` keeps the song's own ending when the film reaches it and it dies away, `keep` always keeps it if the film reaches it, `fade` always fades |
| `photos` | `use` (yes or no), `about` (how many), `kind` (posed, candid or both). `hl.py check` compares the film with it |
| `play_in_full` | Clips that must run from start to end, by their names in `log/clips.csv`. `[]` means none |
| `opening_title` | `on` (true or false), `lines` (the first is the big one), `seconds`, `side`, `height`, `size`, `color` (light or dark). It lies over the first shot, and carries on over the next cut if it is longer |
| `title_card` | The closing title, on the last shot. `lines` (the second is the big one), `side` (left, right, center), `height` (0 top to 1 bottom), `size` (1 is normal, 1.5 is half as big again), `seconds`. A title that is too wide is made to fit. Keep it off the face |
| `film_look` | One look for the whole film: `warmth`, `shadows` and `color` from -1 to 1, `fade` from 0 to 1. Zero leaves the clean look. Written by `hl.py styles --pick` or `--set` |
| `look_picked` | Written by `hl.py styles` after the user's choice. Do not type it by hand |
| `look.lighten_faces` | `false`: no face is made lighter than it was filmed. `true` only when the user asks |
| `look.skin_luma`, `look.skin_even` | Used only when `lighten_faces` is true, and in projects made before v2.4. Target brightness for faces, and how strongly to pull toward it |
| `look.grain`, `look.glow` | Film texture. 0 turns them off |
