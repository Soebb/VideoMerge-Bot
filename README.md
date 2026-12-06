# VideoMerge-Bot
This is very simple Telegram Videos Merge Bot by [@AbirHasan2005](https://t.me/AbirHasan2005). Using FFmpeg for Merging Videos.

## Features:
- Merge Multiple Videos.
- Permanent Custom Thumbnail Support.
- Broadcast To All Started Users.
- 2GB+ Files will Upload to Streamtape.
- Others check by your own feeling lazy to describe.

## Demo Bot:
<a href="https://t.me/AH_VideoMergeBot"><img src="https://img.shields.io/badge/Demo-Telegram%20Bot-blue.svg?logo=telegram"></a>

### Deploy to Heroku:
Just Press Below Button to Deploy!

[![Deploy](https://www.herokucdn.com/deploy/button.svg)](https://heroku.com/deploy?template=https://github.com/AbirHasan2005/VideoMerge-Bot/tree/beta)
### Support Group:
<a href="https://t.me/linux_repo"><img src="https://img.shields.io/badge/Telegram-Join%20Telegram%20Group-blue.svg?logo=telegram"></a>

### Video Tutorial:
[![YouTube](https://img.shields.io/badge/YouTube-Video%20Tutorial-red?logo=youtube)](https://www.youtube.com/watch?v=m4r_SHySGYo)

### Follow on:
<p align="left">
<a href="https://github.com/AbirHasan2005"><img src="https://img.shields.io/badge/GitHub-Follow%20on%20GitHub-inactive.svg?logo=github"></a>
</p>
<p align="left">
<a href="https://twitter.com/AbirHasan2005"><img src="https://img.shields.io/badge/Twitter-Follow%20on%20Twitter-informational.svg?logo=twitter"></a>
</p>
<p align="left">
<a href="https://facebook.com/AbirHasan2005"><img src="https://img.shields.io/badge/Facebook-Follow%20on%20Facebook-blue.svg?logo=facebook"></a>
</p>
<p align="left">
<a href="https://instagram.com/AbirHasan2005"><img src="https://img.shields.io/badge/Instagram-Follow%20on%20Instagram-important.svg?logo=instagram"></a>
</p>

## Modern merge engine

The `modern-concat-engine` development branch uses an adaptive FFmpeg pipeline:

1. FFprobe inspects each original video before merging.
2. If every input has a matching stream layout, codec configuration, timing base,
   frame-rate metadata, and color metadata, FFmpeg tries concat-demuxer stream copy.
   This avoids a generation loss and is substantially faster.
3. If the inputs are not compatible, the engine uses the concat filter and
   re-encodes a normalized output. It preserves the first clip's dimensions and
   frame rate, keeps the source aspect ratio with padding, normalizes audio to
   stereo 48 kHz, and inserts silence for clips without audio.
4. The resulting file is probed and fully decoded before it is accepted.

Supported output containers remain MP4, MKV, and WebM. Normalized MP4/MKV output
uses H.264 + AAC; normalized WebM output uses VP9 + Opus. The fast path is
selected only when FFmpeg can safely copy the streams into the requested
container; otherwise the normalization path is used.

### Run merge-engine tests

The integration tests require FFmpeg and FFprobe to be installed:

```bash
python -m unittest discover -s tests -v
```

GitHub Actions runs the same tests on pushes to this development branch.

