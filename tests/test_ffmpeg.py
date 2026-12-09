import struct
import subprocess

import pytest

from tiktok_video_pipeline.ffmpeg import patch_video, prepare_video, probe


def _atom_names(path):
    data = path.read_bytes()
    names = []
    offset = 0
    while offset + 8 <= len(data):
        size = struct.unpack_from(">I", data, offset)[0]
        if size < 8:
            break
        names.append(data[offset + 4:offset + 8].decode("latin-1"))
        offset += size
    return names


def _packet_md5(path):
    result = subprocess.run([
        "ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0",
        "-c", "copy", "-f", "md5", "-",
    ], check=True, capture_output=True, text=True)
    return result.stdout.strip()


def test_prepare_makes_vertical_cfr_video(clip, tmp_path):
    output = tmp_path / "master.mp4"
    prepare_video(clip, output)
    video = next(s for s in probe(output)["streams"] if s["codec_type"] == "video")
    assert (video["width"], video["height"]) == (1080, 1920)
    assert video["r_frame_rate"] == "60/1"
    assert video["codec_name"] == "h264"


def test_editing_news_moves_moov_without_changing_video(clip, tmp_path):
    output = tmp_path / "editing-news.mp4"
    patch_video("editing-news", clip, output)
    assert _atom_names(clip).index("moov") < _atom_names(clip).index("mdat")
    assert _atom_names(output).index("mdat") < _atom_names(output).index("moov")
    assert _packet_md5(output) == _packet_md5(clip)


def test_fps_patch_doubles_duration_without_adding_frames(clip, tmp_path):
    output = tmp_path / "fps.mp4"
    patch_video("fps", clip, output)
    source_video = next(s for s in probe(clip)["streams"] if s["codec_type"] == "video")
    output_video = next(s for s in probe(output)["streams"] if s["codec_type"] == "video")
    source_info = probe(clip)
    output_info = probe(output)
    assert float(output_info["format"]["duration"]) == pytest.approx(
        2 * float(source_info["format"]["duration"]), abs=0.03,
    )
    assert output_video["nb_frames"] == source_video["nb_frames"]
    assert _packet_md5(output) == _packet_md5(clip)


def test_ghost_patch_inflates_only_declared_frame_count(clip, tmp_path):
    output = tmp_path / "ghost.mp4"
    patch_video("ghost", clip, output)
    source_video = next(s for s in probe(clip)["streams"] if s["codec_type"] == "video")
    output_video = next(s for s in probe(output)["streams"] if s["codec_type"] == "video")
    assert int(output_video["nb_frames"]) == 10 * int(source_video["nb_frames"])
    assert output_video["r_frame_rate"] == source_video["r_frame_rate"]
