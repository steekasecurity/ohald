#!/usr/bin/env python3
"""Encode high-DPI UI storyboard frames into a crisp, compact looping GIF for README.md."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from PIL import Image


def encode_storyboard_gif(
    manifest_path: Path,
    output_gif: Path,
    target_width: int = 1120,
) -> Path:
    """Resize high-DPI PNG frames with Lanczos and encode an adaptive-palette looping GIF.

    Args:
        manifest_path: Path to JSON manifest containing ``{"frames": [{"image": "...", "duration_ms": 2000}]}``.
        output_gif: Destination path for the generated ``.gif`` file.
        target_width: Output pixel width (height scales proportionally).

    Returns:
        Path to the written GIF file.
    """
    payload: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    frame_specs: list[dict[str, Any]] = payload["frames"]
    if not frame_specs:
        raise ValueError("Manifest contains zero frames.")

    quantized_frames: list[Image.Image] = []
    durations_ms: list[int] = []

    for spec in frame_specs:
        img_path = Path(spec["image"])
        duration = int(spec["duration_ms"])
        with Image.open(img_path) as raw:
            rgb = raw.convert("RGB")
            aspect_height = round(rgb.height * (target_width / rgb.width))
            resized = rgb.resize((target_width, aspect_height), Image.Resampling.LANCZOS)
            # FASTOCTREE without dithering keeps dark/light UI surfaces & typography
            # razor-sharp while avoiding speckle bloat across GIF LZW compression.
            paletted = resized.quantize(
                colors=256,
                method=Image.Quantize.FASTOCTREE,
                dither=Image.Dither.NONE,
            )
            quantized_frames.append(paletted)
            durations_ms.append(duration)

    output_gif.parent.mkdir(parents=True, exist_ok=True)
    first_frame, remaining_frames = quantized_frames[0], quantized_frames[1:]
    first_frame.save(
        output_gif,
        save_all=True,
        append_images=remaining_frames,
        duration=durations_ms,
        loop=0,
        optimize=True,
        disposal=2,
    )
    return output_gif


def main() -> None:
    """CLI entry point for building the README walkthrough GIF."""
    parser = argparse.ArgumentParser(description="Encode README storyboard PNGs into an optimized GIF.")
    parser.add_argument("--manifest", type=Path, required=True, help="JSON manifest of frame paths and durations.")
    parser.add_argument("--output", type=Path, required=True, help="Output .gif path.")
    parser.add_argument("--width", type=int, default=1120, help="Target GIF width in pixels.")
    args = parser.parse_args()

    out = encode_storyboard_gif(args.manifest, args.output, target_width=args.width)
    size_mb = out.stat().st_size / (1024 * 1024)
    print(f"Encoded README demo GIF -> {out} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
