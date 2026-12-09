import argparse
import json
import os
import sys

from .ffmpeg import PipelineError, patch_video, prepare_video, probe
from .tiktok import TikTokError, publish_status, upload_video


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tiktok-pipeline")
    commands = parser.add_subparsers(dest="command", required=True)

    prepare = commands.add_parser("prepare", help="Export a vertical H.264 master")
    prepare.add_argument("input")
    prepare.add_argument("output")
    prepare.add_argument("--fps", type=int, choices=(24, 25, 30, 50, 60), default=60)
    prepare.add_argument("--crf", type=int, default=16)

    patch = commands.add_parser("patch", help="Apply an experimental container patch")
    patch.add_argument("method", choices=("editing-news", "fps", "ghost"))
    patch.add_argument("input")
    patch.add_argument("output")
    patch.add_argument("--multiplier", type=int, default=10, help="Ghost frame multiplier")

    inspect = commands.add_parser("inspect", help="Print FFprobe metadata as JSON")
    inspect.add_argument("input")

    upload = commands.add_parser("upload", help="Publish through the official TikTok API")
    upload.add_argument("input")
    upload.add_argument("--title", default="")
    upload.add_argument("--privacy", default="SELF_ONLY", choices=(
        "SELF_ONLY", "MUTUAL_FOLLOW_FRIENDS", "FOLLOWER_OF_CREATOR", "PUBLIC_TO_EVERYONE",
    ))
    upload.add_argument("--wait", action="store_true")

    status = commands.add_parser("status", help="Check a TikTok publish ID")
    status.add_argument("publish_id")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "prepare":
            if not 0 <= args.crf <= 51:
                raise PipelineError("CRF must be between 0 and 51")
            prepare_video(args.input, args.output, args.fps, args.crf)
            print(f"Prepared: {args.output}")
        elif args.command == "patch":
            patch_video(args.method, args.input, args.output, args.multiplier)
            print(f"Patched: {args.output}")
            if args.method == "fps":
                print("Warning: local video and audio are slowed down 2x; no frames are added.", file=sys.stderr)
            elif args.method == "ghost":
                print("Warning: ghost samples are intentionally non-standard; keep the original master.", file=sys.stderr)
        elif args.command == "inspect":
            print(json.dumps(probe(args.input), indent=2, ensure_ascii=False))
        elif args.command == "upload":
            result = upload_video(
                os.environ.get("TIKTOK_ACCESS_TOKEN", ""), args.input,
                args.title, args.privacy, args.wait,
            )
            print(json.dumps(result, indent=2, ensure_ascii=False))
        elif args.command == "status":
            result = publish_status(os.environ.get("TIKTOK_ACCESS_TOKEN", ""), args.publish_id)
            print(json.dumps(result, indent=2, ensure_ascii=False))
    except (PipelineError, TikTokError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0
