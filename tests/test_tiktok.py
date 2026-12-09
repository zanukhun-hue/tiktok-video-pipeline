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
        Response(206, b""), Response(206, b""), Response(201, b""),
    ])

    def fake_urlopen(request, timeout):
        calls.append(request)
        return next(responses)

    monkeypatch.setattr(tiktok.urllib.request, "urlopen", fake_urlopen)
    result = tiktok.upload_video("secret", video, "Test")

    assert result["publish_id"] == "pub-2"
    uploads = calls[2:]
    assert [call.data for call in uploads] == [b"0123", b"4567", b"89"]
    assert [call.get_header("Content-range") for call in uploads] == [
        "bytes 0-3/10", "bytes 4-7/10", "bytes 8-9/10",
    ]
    init_body = json.loads(calls[1].data)
    assert init_body["source_info"]["total_chunk_count"] == 3


def test_status_rejects_missing_token():
    with pytest.raises(tiktok.TikTokError, match="TIKTOK_ACCESS_TOKEN"):
        tiktok.publish_status("", "pub-1")
