"""YouTube link -> title/author metadata via oEmbed (no API key)."""
from __future__ import annotations

import re

import httpx

VIDEO_ID_RE = re.compile(
    r"(?:youtube\.com/(?:watch\?v=|shorts/|embed/|live/)|youtu\.be/)([A-Za-z0-9_-]{6,})"
)


class YouTubeError(ValueError):
    """Invalid link or metadata could not be fetched."""


def video_id(url: str) -> str:
    if not url or not str(url).strip():
        raise YouTubeError("YouTube linki bos.")
    match = VIDEO_ID_RE.search(str(url).strip())
    if not match:
        raise YouTubeError("Gecerli bir YouTube linki degil.")
    return match.group(1)


async def fetch_metadata(url: str) -> dict:
    """Return {id,url,title,author}; tries YouTube oEmbed then noembed."""
    vid = video_id(url)
    canonical = f"https://www.youtube.com/watch?v={vid}"
    headers = {"User-Agent": "mg101-tone-lab/1.0", "Accept": "application/json"}
    endpoints = [
        f"https://www.youtube.com/oembed?url={canonical}&format=json",
        f"https://noembed.com/embed?url={canonical}",
    ]
    last: Exception | None = None
    async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
        for endpoint in endpoints:
            try:
                response = await client.get(endpoint, headers=headers)
                response.raise_for_status()
                data = response.json()
                title = str(data.get("title") or "").strip()
                author = str(data.get("author_name") or "").strip()
                if not title:
                    raise YouTubeError("Video basligi alinamadi.")
                return {"id": vid, "url": canonical, "title": title, "author": author}
            except Exception as exc:  # noqa: BLE001
                last = exc
    raise YouTubeError(f"YouTube bilgisi alinamadi: {last}")
