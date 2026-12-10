"""Video downloader API built on FastAPI + yt-dlp.

Endpoints:
  GET  /health            -> liveness check
  POST /info              -> metadata + available formats for a URL
  GET  /download          -> stream the media file through this server
"""
import asyncio
import re
import shutil
import tempfile
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import yt_dlp
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, HttpUrl
from starlette.background import BackgroundTask

app = FastAPI(title="Video Downloader API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten this in production
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_FILESIZE_MB = 500  # refuse to download anything larger than this
BLOCKED_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}


class InfoRequest(BaseModel):
    url: HttpUrl


def validate_url(url: str) -> None:
    """Basic SSRF protection: only allow public http(s) hosts."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or not host:
        raise HTTPException(400, "Invalid URL")
    if host in BLOCKED_HOSTS or host.endswith(".local") or re.match(
        r"^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|169\.254\.)", host
    ):
        raise HTTPException(400, "URL host is not allowed")


def extract_info(url: str) -> dict:
    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=False)


def simplify_formats(info: dict) -> list[dict]:
    formats = []
    for f in info.get("formats", []):
        if f.get("vcodec") == "none" and f.get("acodec") == "none":
            continue
        formats.append(
            {
                "format_id": f.get("format_id"),
                "ext": f.get("ext"),
                "resolution": f.get("resolution") or f.get("format_note"),
                "height": f.get("height"),
                "fps": f.get("fps"),
                "filesize": f.get("filesize") or f.get("filesize_approx"),
                "has_video": f.get("vcodec") not in (None, "none"),
                "has_audio": f.get("acodec") not in (None, "none"),
                "url": f.get("url"),
            }
        )
    return formats


@app.get("/health")
def health():
    return {"status": "ok", "yt_dlp_version": yt_dlp.version.__version__}


@app.post("/info")
async def info(req: InfoRequest):
    url = str(req.url)
    validate_url(url)
    try:
        data = await asyncio.to_thread(extract_info, url)
    except yt_dlp.utils.DownloadError as e:
        raise HTTPException(422, f"Could not extract media: {str(e)[:300]}")
    return {
        "id": data.get("id"),
        "title": data.get("title"),
        "uploader": data.get("uploader"),
        "duration": data.get("duration"),
        "thumbnail": data.get("thumbnail"),
        "platform": data.get("extractor_key"),
        "webpage_url": data.get("webpage_url"),
        "formats": simplify_formats(data),
    }


@app.get("/download")
async def download(
    url: str = Query(..., description="Media page URL"),
    quality: str = Query("best", description="best | 1080 | 720 | 480 | 360 | audio"),
    format_id: Optional[str] = Query(None, description="Specific format_id from /info"),
):
    validate_url(url)

    if format_id:
        fmt = format_id
    elif quality == "audio":
        fmt = "bestaudio/best"
    elif quality.isdigit():
        fmt = f"bestvideo[height<={quality}]+bestaudio/best[height<={quality}]"
    else:
        fmt = "bestvideo+bestaudio/best"

    tmpdir = tempfile.mkdtemp(prefix="dl_")
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "format": fmt,
        "outtmpl": str(Path(tmpdir) / "%(title).80s.%(ext)s"),
        "merge_output_format": "mp4",
        "max_filesize": MAX_FILESIZE_MB * 1024 * 1024,
        "restrictfilenames": True,
    }
    if quality == "audio":
        opts["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}
        ]

    def run():
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])

    try:
        await asyncio.to_thread(run)
    except yt_dlp.utils.DownloadError as e:
        shutil.rmtree(tmpdir, ignore_errors=True)
        raise HTTPException(422, f"Download failed: {str(e)[:300]}")

    files = list(Path(tmpdir).iterdir())
    if not files:
        shutil.rmtree(tmpdir, ignore_errors=True)
        raise HTTPException(413, f"File missing or larger than {MAX_FILESIZE_MB} MB")

    file = files[0]
    return FileResponse(
        file,
        filename=file.name,
        background=BackgroundTask(shutil.rmtree, tmpdir, ignore_errors=True),
    )
