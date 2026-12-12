"""Command line interface for TurnPortrait."""
import argparse
from http.client import HTTPException
from pathlib import Path
import sys

from . import __version__
from .corpus import collect
from .output import guard, verify, write
from .readers import KINDS
from .reviewer import review
from .screen import profile
from .feedback import load


def source(spec):
    kind, separator, path = spec.partition("=")
    if not separator or kind not in KINDS or not path:
        raise argparse.ArgumentTypeError("Use FORMAT=PATH, format in " + ", ".join(KINDS))
    return kind, Path(path).expanduser()


def parser():
    app = argparse.ArgumentParser(prog="turnportrait", description="Analyze your own AI requests offline.")
    app.add_argument("--version", action="version", version=__version__)
    modes = app.add_subparsers(dest="action", required=True)
    for name in ("build", "verify"):
        cmd = modes.add_parser(name)
        cmd.add_argument("--source", type=source, required=True, action="append", metavar="FORMAT=PATH",
                         help="Repeat for multiple sources. Formats: " + ", ".join(KINDS))
        cmd.add_argument("--out", required=True, type=Path, metavar="PRIVATE_DIRECTORY")
        cmd.add_argument("--utc-offset", type=int, default=0, metavar="HOURS")
        cmd.add_argument("--until", help="Inclusive ISO time, UTC if no offset is given")
        cmd.add_argument("--encoder", type=Path, help="Local directory with pinned tokenizer and E5 ONNX files")
        cmd.add_argument("--train", type=Path, help="Labeled synthetic JSONL to use with --encoder")
        cmd.add_argument("--feedback", type=Path, help="Explicit local feedback JSON exported by a report")
        if name == "build":
            cmd.add_argument("--review-port", type=int, help="Optional local model at 127.0.0.1")
            cmd.add_argument("--model", default="local")
            cmd.add_argument("--allow-partial", action="store_true",
                             help="Allow input errors and record their counts")
    return app


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        out = args.out.expanduser()
        if (args.train is None) != (args.encoder is None):
            raise ValueError("Use --train and --encoder together")
        if args.action == "build":
            guard(out)
        events, audit = collect(args.source, args.utc_offset, args.until)
        count = audit["records"]
        if args.action == "verify":
            feedback = load(args.feedback or out / "feedback.json")
            n = verify(out, events, audit, profile(events, args.train, args.encoder, feedback))
            print(f"Verified {n} requests and all report files.")
            return 0
        errors = {k: count[k] for k in ("file_errors", "archive_errors", "invalid_json",
                  "invalid_records", "archive_limits", "unsupported_paths", "missing_conversations",
                  "bad_time", "linked_paths") if count.get(k)}
        if errors:
            print("Input warnings", errors, file=sys.stderr)
            if not args.allow_partial:
                raise ValueError("Resolve input errors or explicitly use --allow-partial")
        decisions = profile(events, args.train, args.encoder, load(args.feedback))
        votes = {}
        if args.review_port is not None:
            print("Sending candidate excerpts to your loopback server.", file=sys.stderr)
            votes = review(events, args.review_port, args.model, decisions)
        write(out, events, audit, votes, decisions)
        print(f"Kept {len(events)} of {count['input']} requests. Open report.html in the private directory.")
        return 0
    except (OSError, ValueError, HTTPException, TypeError, KeyError) as exc:
        print("TurnPortrait:", exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
