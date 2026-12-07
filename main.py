"""Astral Age Sprint entrypoint (standard library only).

Copies the entry's still sheet (keyframes.jpg, made from video.mp4 with the
exact ffmpeg commands in RULES.txt) to /output/entry.png and prints its path.
The video itself is made by generate_video.py on the entrant's own machine.
"""
import os
import shutil

out = os.path.join(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"), "entry.png")
shutil.copyfile(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "keyframes.jpg"),
    out,
)
print(out)
