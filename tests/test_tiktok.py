import json

import pytest

from tiktok_video_pipeline import tiktok


class Response:
    def __init__(self, status, payload):
        self.status = status
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def read(self):
        return self.payload


def test_official_upload_flow(monkeypatch, tmp_path):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"test-video")
    calls = []
    responses = iter([
        Response(200, json.dumps({"error": {"code": "ok"}, "data": {
            "privacy_level_options": ["SELF_ONLY"],
        }}).encode()),
        Response(200, json.dumps({"error": {"code": "ok"}, "data": {
            "publish_id": "pub-1", "upload_url": "https://open-upload.tiktokapis.com/video/?upload_id=1",
        }}).encode()),
        Response(201, b""),
        Response(200, json.dumps({"error": {"code": "ok"}, "data": {
            "status": "PUBLISH_COMPLETE",
        }}).encode()),
    ])

    def fake_urlopen(request, timeout):
        calls.append(request)
        return next(responses)

    monkeypatch.setattr(tiktok.urllib.request, "urlopen", fake_urlopen)
    result = tiktok.upload_video("secret", video, "Test", wait=True)

    assert result == {"status": "PUBLISH_COMPLETE", "publish_id": "pub-1"}
    assert [call.get_method() for call in calls] == ["POST", "POST", "PUT", "POST"]
    assert calls[2].data == b"test-video"
    assert calls[2].get_header("Content-range") == "bytes 0-9/10"
    init_body = json.loads(calls[1].data)
    assert init_body["source_info"] == {
        "source": "FILE_UPLOAD", "video_size": 10,
        "chunk_size": 10, "total_chunk_count": 1,
    }


def test_chunked_upload_ranges(monkeypatch, tmp_path):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"0123456789")
    monkeypatch.setattr(tiktok, "CHUNK_SIZE", 4)
    calls = []
    responses = iter([
        Response(200, json.dumps({"error": {"code": "ok"}, "data": {
            "privacy_level_options": ["SELF_ONLY"],
        }}).encode()),
        Response(200, json.dumps({"error": {"code": "ok"}, "data": {
            "publish_id": "pub-2", "upload_url": "https://open-upload.tiktokapis.com/video/?upload_id=2",
        }}).encode()),
        Response(206, b""), Response(201, b""),
    ])

    def fake_urlopen(request, timeout):
        calls.append(request)
        return next(responses)

    monkeypatch.setattr(tiktok.urllib.request, "urlopen", fake_urlopen)
    result = tiktok.upload_video("secret", video, "Test")

    assert result["publish_id"] == "pub-2"
    uploads = calls[2:]
    assert [call.data for call in uploads] == [b"0123", b"456789"]
    assert [call.get_header("Content-range") for call in uploads] == [
        "bytes 0-3/10", "bytes 4-9/10",
    ]
    init_body = json.loads(calls[1].data)
    assert init_body["source_info"]["total_chunk_count"] == 2
    assert [call.get_header("Content-length") for call in uploads] == ["4", "6"]


def test_status_rejects_missing_token():
    with pytest.raises(tiktok.TikTokError, match="TIKTOK_ACCESS_TOKEN"):
        tiktok.publish_status("", "pub-1")


@pytest.mark.parametrize("url", [
    "https://eviltiktokapis.com/upload",
    "http://upload.tiktokapis.com/upload",
    "https://user@upload.tiktokapis.com/upload",
])
def test_upload_rejects_invalid_host_before_sending_video(monkeypatch, tmp_path, url):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"video")
    responses = iter([
        {"privacy_level_options": ["SELF_ONLY"]},
        {"publish_id": "pub-1", "upload_url": url},
    ])
    monkeypatch.setattr(tiktok, "_post", lambda *args: next(responses))
    monkeypatch.setattr(tiktok, "_request", lambda *args: pytest.fail("Video must not be sent"))
    with pytest.raises(tiktok.TikTokError, match="invalid publish_id or upload URL"):
        tiktok.upload_video("secret", video, "Test")


def test_upload_respects_creator_interaction_restrictions(monkeypatch, tmp_path):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"video")
    bodies = []

    def fake_post(token, endpoint, body):
        bodies.append(body)
        if "creator_info" in endpoint:
            return {"privacy_level_options": ["SELF_ONLY"],
                    "comment_disabled": True, "duet_disabled": True,
                    "stitch_disabled": True}
        return {"publish_id": "pub-1",
                "upload_url": "https://upload.tiktokapis.com/upload"}

    monkeypatch.setattr(tiktok, "_post", fake_post)
    monkeypatch.setattr(tiktok, "_request", lambda *args: (201, b""))
    tiktok.upload_video("secret", video, "Test")
    assert bodies[1]["post_info"] == {
        "title": "Test", "privacy_level": "SELF_ONLY",
        "disable_comment": True, "disable_duet": True, "disable_stitch": True,
    }
