# Video Downloader API

FastAPI service that wraps [yt-dlp](https://github.com/yt-dlp/yt-dlp), which supports 1000+ sites (YouTube, TikTok, Instagram, Facebook, X/Twitter, Vimeo, Reddit and more).

## Setup

```bash
pip install -r requirements.txt
# ffmpeg is required for merging video+audio and mp3 extraction
#   macOS: brew install ffmpeg | Ubuntu: sudo apt install ffmpeg
uvicorn main:app --reload
```

Interactive docs: http://localhost:8000/docs

## Endpoints

### `POST /info`
```bash
curl -X POST http://localhost:8000/info \
  -H "Content-Type: application/json" \
  -d '{"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}'
```
Returns title, thumbnail, duration, platform and a list of formats.

### `GET /download`
```bash
curl -OJ "http://localhost:8000/download?url=<VIDEO_URL>&quality=720"
curl -OJ "http://localhost:8000/download?url=<VIDEO_URL>&quality=audio"
```
`quality`: `best`, `1080`, `720`, `480`, `360`, or `audio` (mp3). Or pass `format_id` from `/info`.

## Keeping it working
Platforms change often. Update yt-dlp regularly: `pip install -U yt-dlp`.

## Before you go public
- Add API keys and rate limiting (e.g. `slowapi` + a key table).
- Restrict CORS origins in `main.py`.
- Put it behind a reverse proxy (nginx/Caddy) and cap concurrent downloads.
- Downloading content may violate platform terms of service or copyright law. Only offer it for content users have the right to download, and consider a terms-of-use and takedown process.
