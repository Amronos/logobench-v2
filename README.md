# LogoBench v2

Which AI logo rolls down a hill the fastest?

https://github.com/Amronos/logobench-v2/raw/main/logobench.mp4

This is a remake of [LogoBench](https://x.com/AdamHoltererer/status/2135527485832081493). The logos don't crash into each other anymore, and each one gets the same start, spin, and mass. They raced 1,000 times.

OpenAI still can't roll down a hill.

## Make the video yourself

```sh
uv run prep.py
uv run geom.py
uv run sim.py 1000 results.json
uv run render.py 121 logobench.mp4
```
