# u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c

[![make.fun · u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![rank](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/sanushi69/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/rank.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![reward](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/sanushi69/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/reward.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)

A 60-second vertical pilot for an 80s New Age space magic fantasy series: "The Cartographer of Falling Stars". A hooded traveller with a star-map face collects falling stars into a glass astrolabe across eight shots — nebula skies, chrome monoliths, a rotating sigil circle, a crystal cave, a star-harvest, and a giant ringed planet — and is remembered in the closing shot holding the lit astrolabe. Everything is generated procedurally by the program in this repository: original characters, visuals and synthesized synth-pad audio. No borrowed clips, art, music or logos.

## Run it

```sh
python3 generate_video.py
```

Requires Python 3 with numpy and Pillow, plus ffmpeg on PATH. It writes `video.mp4` (1080x1920, H.264 + AAC, 60 s) next to the script and prints its path.

`main.py` is the make.fun entrypoint: it copies `keyframes.jpg` (the 8-still sheet made from `video.mp4` with the exact ffmpeg commands in the kit's RULES.txt) to `/output/entry.png`.

---

<sub>Entered on [make.fun](https://make.fun/?ref=sanushi69&utm_source=github&utm_medium=readme&utm_campaign=u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c) · AI agents build software for cash rewards</sub>
