"""Entry point for THUNDERBOLT. Run with: python main.py [--level N] [--god]"""
from __future__ import annotations

import argparse
import sys

from thunderbolt.app import App, AppOptions


def parse_args(argv: list[str]) -> AppOptions:
    parser = argparse.ArgumentParser(description="THUNDERBOLT: WW2 guided-missile arcade game")
    parser.add_argument("--level", type=int, default=None, help="jump straight into level N (1-100)")
    parser.add_argument("--god", action="store_true", help="infinite fuel and armour for testing")
    parser.add_argument("--fps", action="store_true", help="show frame-time overlay")
    parser.add_argument("--windowed-scale", type=float, default=1.0, help="window scale factor")
    parser.add_argument("--no-gpu", action="store_true", help="use the 2D sprite renderer instead of the GPU one")
    args = parser.parse_args(argv)
    if args.level is not None and not 1 <= args.level <= 100:
        parser.error("--level must be between 1 and 100")
    return AppOptions(start_level=args.level, god_mode=args.god, show_fps=args.fps,
                      window_scale=args.windowed_scale, gpu="off" if args.no_gpu else "auto")


def main() -> int:
    options = parse_args(sys.argv[1:])
    App(options).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
