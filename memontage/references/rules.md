# Rules learned from real cuts

Each one cost a version. Check them before the user has to say them.

## Story
- Clothes, cake, candles and daylight must follow the day. Never serve the cake before the candles are out. `hl.py check` warns when a shot was filmed earlier than the one before it from the same camera.
- Open on a face, not on objects. End on the hero's best smile.
- Do not use the same dance or setup twice far apart. It feels like a repeat. Check every new pick against what is already in the film, by time and place.
- Six shots of guests in a row lose the hero. Come back to the hero at least every 8 to 10 seconds.
- Three close shots from one angle feel like a stutter. Put a wide between them.
- Ask who should appear more and less before cutting. Get a number of seconds or a share for each, and compare it with the plan.

## Moments to reject
- Tongue out, mouth full, fork in front of a face, half blink, pressed lips, a grimace at the end of a smile.
- Someone leaning away from a kiss or hug. A bored hero.
- A head, hand or back crossing the lens. A headless person in the middle.
- Someone talking with no voice, unless `sound_db` lets us hear them.
- Look at the first and last frame of every shot. Most awkward frames hide there.

## Rhythm
- Average 2.2 to 2.8 seconds. Best smiles 3 to 5. Quiet moments 2.5 or more.
- Pin only the big musical changes to the beat, about one cut in seven.
- Keep dissolves for tender passages and the ending, 0.4 to 0.6 seconds.
- A long stretch of one activity needs a new angle, a reaction or a detail every third shot.
- If the full song is longer than the good footage, say so, and let the user choose.

## Sound
- Nothing should stop at a cut. In one film every clip sound faded in half a second at its cut, and most transitions felt abrupt. The music had never dropped.
- Clip sound starts before its cut and fades slowly under the next shot. The music carries on under all of it.
- Leave 2.5 seconds of clip after the shot when its sound is on. When the clip runs out, the fade has to start early.
- Music at one level buries voices. In one film the clips sat 14 to 41 dB below it. The music dips under voices, and voices sit about 8 dB above it.
- Longer fades let more talk through. List it and let the user listen before anyone else sees the film.
- On half speed shots the sound still plays at normal speed. Fine for a crowd or water, wrong for someone talking.
- Ask for the mood before the song, and get a yes to the song before a full render. A new song moves every cut.

## Picture
- No stabilization that rotates, scales or warps.
- Slow motion only from 50 fps or more.
- Unless the user asked for more photos: no more than two in a row, and under 20 percent of the film. A photo beside video looks frozen, so give it a slow zoom.
- A photo that moves can look right in the middle and cut a head at its end. Check its first and last frame.
- Do not leave out a photo only because it is soft. The moment counts more. Say it once and let the user choose.
- When cropping one person out of a photo, check the edge for half a face.
- Zoom above 1.42 on 1080p video looks soft.
- A tall film (9:16) from wide clips keeps only a third of each frame, and it looks soft. Prefer single-person shots, set `cx` by hand when people move or stand apart, and use `fit=blur` for groups. For a vertical film, shoot vertical.
- A RAW photo is darker than its preview. Grade the developed file.

## Colour
- Never lighten a face. In one film the automatic grade lifted faces toward one brightness, and darker skin came out lighter than in life.
- Show the look on the user's own clips before the first full render. In one film the colour alone cost three versions.
- Food, leaves and wood can share a face's colour. Look at those shots after grading.

## Working
- Approve cropped and graded pictures, not raw ones. A plan approved before the crop is not the plan that gets rendered.
- Test with a second event before trusting a tool built on the first.
- Ask for phone footage at the start. Late clips move every cut.
- Change one version at a time, with a new name.
- Fix a setting in the project, not only in a scratch copy. A lost fix comes back as an old mistake.
- Check the finished film, not the plan. Look at the sheets after every render.
- Never delete anything without a clear yes that names it.
