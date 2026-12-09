import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

API = "https://open.tiktokapis.com/v2"
CHUNK_SIZE = 32 * 1024 * 1024


class TikTokError(RuntimeError):
    pass


def _request(request: urllib.request.Request) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:500]
        raise TikTokError(f"TikTok HTTP {exc.code}: {body}") from exc
    except urllib.error.URLError as exc:
        raise TikTokError(f"TikTok network error: {exc.reason}") from exc


def _post(token: str, path: str, body: dict) -> dict:
    if not token:
        raise TikTokError("Set TIKTOK_ACCESS_TOKEN; never pass the token as a CLI argument")
    request = urllib.request.Request(
        f"{API}{path}",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=UTF-8",
        },
        method="POST",
    )
    status, raw = _request(request)
    try:
        payload = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise TikTokError("TikTok returned invalid JSON") from exc
    error = payload.get("error") or {}
    if status != 200 or error.get("code") != "ok":
        raise TikTokError(f"TikTok API error: {error or payload}")
    return payload.get("data") or {}


def creator_info(token: str) -> dict:
    return _post(token, "/post/publish/creator_info/query/", {})


def publish_status(token: str, publish_id: str) -> dict:
    return _post(token, "/post/publish/status/fetch/", {"publish_id": publish_id})


def wait_for_status(token: str, publish_id: str, timeout: int = 300) -> dict:
    deadline = time.monotonic() + timeout
    while True:
        data = publish_status(token, publish_id)
        status = data.get("status")
        if status == "PUBLISH_COMPLETE":
            return data
        if status == "FAILED":
            raise TikTokError(f"TikTok publishing failed: {data.get('fail_reason') or data}")
        if time.monotonic() >= deadline:
            raise TikTokError(f"Publishing is still {status!r}; check publish_id {publish_id} later")
        time.sleep(5)


def upload_video(token: str, video_path: str | Path, title: str,
                 privacy: str = "SELF_ONLY", wait: bool = False) -> dict:
    if not token:
        raise TikTokError("Set TIKTOK_ACCESS_TOKEN; never pass the token as a CLI argument")
    path = Path(video_path)
    if not path.is_file() or path.stat().st_size == 0:
        raise TikTokError(f"Video not found or empty: {path}")
    if len(title.encode("utf-16-le")) // 2 > 2200:
        raise TikTokError("TikTok titles are limited to 2200 UTF-16 code units")

    creator = creator_info(token)
    options = creator.get("privacy_level_options") or []
    if privacy not in options:
        raise TikTokError(f"Privacy {privacy} is unavailable; creator options: {options}")

    size = path.stat().st_size
    chunk_size = min(CHUNK_SIZE, size)
    # TikTok requires floor division: trailing bytes join the last chunk.
    chunk_count = size // chunk_size
    if chunk_count > 1000:
        raise TikTokError("Video exceeds the supported number of upload chunks")
    data = _post(token, "/post/publish/video/init/", {
        "post_info": {
            "title": title,
            "privacy_level": privacy,
            "disable_comment": bool(creator.get("comment_disabled")),
            "disable_duet": bool(creator.get("duet_disabled")),
            "disable_stitch": bool(creator.get("stitch_disabled")),
        },
        "source_info": {
            "source": "FILE_UPLOAD",
            "video_size": size,
            "chunk_size": chunk_size,
            "total_chunk_count": chunk_count,
        },
    })
    publish_id = data.get("publish_id")
    upload_url = data.get("upload_url")
    parsed = urlparse(upload_url or "")
    host = parsed.hostname or ""
    if (not publish_id or parsed.scheme != "https"
            or not (host == "tiktokapis.com" or host.endswith(".tiktokapis.com"))
            or parsed.username is not None or parsed.password is not None):
        raise TikTokError("TikTok returned an invalid publish_id or upload URL")

    content_type = {
        ".mov": "video/quicktime",
        ".webm": "video/webm",
    }.get(path.suffix.lower(), "video/mp4")
    with path.open("rb") as video:
        for index in range(chunk_count):
            start = index * chunk_size
            read_size = size - start if index == chunk_count - 1 else chunk_size
            chunk = video.read(read_size)
            if len(chunk) != read_size:
                raise TikTokError("Video changed or became unreadable during upload")
            end = start + len(chunk) - 1
            request = urllib.request.Request(
                upload_url,
                data=chunk,
                headers={
                    "Content-Type": content_type,
                    "Content-Length": str(len(chunk)),
                    "Content-Range": f"bytes {start}-{end}/{size}",
                },
                method="PUT",
            )
            status, _ = _request(request)
            if status not in (200, 201, 206):
                raise TikTokError(f"Unexpected upload response: HTTP {status}")

    result = {"publish_id": publish_id, "status": "PROCESSING_UPLOAD"}
    if wait:
        result = wait_for_status(token, publish_id)
        result["publish_id"] = publish_id
    return result
