#!/usr/bin/env python3
"""Render .drawio XML diagrams to crisp high-DPI PNG (or SVG/PDF) images.

Uses the local draw.io desktop CLI so fonts, shapes, connectors, HTML labels,
and draw.io styling render identically to the Draw.io editor.

Usage:
    python3 scripts/render_drawio.py diagrams/software_factory_pipeline.drawio
    python3 scripts/render_drawio.py diagrams/ --scale 3 --theme dark
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def find_drawio_binary() -> str:
    """Locate the draw.io CLI executable on macOS/Linux."""
    candidates = [
        shutil.which("drawio"),
        "/opt/homebrew/bin/drawio",
        "/usr/local/bin/drawio",
        "/Applications/draw.io.app/Contents/MacOS/draw.io",
    ]
    for path in candidates:
        if path and os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    raise FileNotFoundError(
        "draw.io CLI not found. Install via `brew install --cask drawio`."
    )


def validate_drawio_xml(xml_path: Path) -> None:
    """Validate that the .drawio file is well-formed XML before invoking Electron."""
    try:
        tree = ET.parse(xml_path)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid XML in {xml_path}: {exc}") from exc

    root = tree.getroot()
    if root.tag not in {"mxfile", "mxGraphModel"}:
        raise ValueError(
            f"Unexpected root element <{root.tag}> in {xml_path}; "
            "expected <mxfile> or <mxGraphModel>."
        )


def get_png_dimensions(png_path: Path) -> tuple[int, int] | None:
    """Read PNG width/height using Pillow if available, else parse PNG IHDR."""
    try:
        from PIL import Image

        with Image.open(png_path) as img:
            return img.size
    except Exception:
        try:
            with png_path.open("rb") as f:
                header = f.read(24)
            if len(header) == 24 and header[:8] == b"\x89PNG\r\n\x1a\n":
                width = int.from_bytes(header[16:20], "big")
                height = int.from_bytes(header[20:24], "big")
                return width, height
        except Exception:
            return None
    return None


def render_diagram(
    input_path: Path,
    output_path: Path | None = None,
    *,
    fmt: str = "png",
    scale: float = 2.0,
    border: int = 24,
    theme: str = "light",
    transparent: bool = False,
    embed_diagram: bool = True,
    normalize: bool = True,
    timeout: int = 60,
) -> Path:
    """Render a single .drawio file to the target format."""
    input_path = input_path.resolve()
    validate_drawio_xml(input_path)

    if output_path is None:
        output_path = input_path.with_suffix(f".{fmt}")
    else:
        output_path = output_path.resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    drawio_bin = find_drawio_binary()
    cmd = [
        drawio_bin,
        "--export",
        "--format",
        fmt,
        "--scale",
        str(scale),
        "--border",
        str(border),
        "--theme",
        theme,
        "--output",
        str(output_path),
    ]
    if transparent:
        cmd.append("--transparent")
    if embed_diagram and fmt in {"png", "svg", "pdf"}:
        cmd.append("--embed-diagram")
    if normalize:
        cmd.append("--normalize")
    cmd.append(str(input_path))

    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
    )

    if proc.returncode != 0 or not output_path.exists():
        raise RuntimeError(
            f"draw.io export failed (exit {proc.returncode}).\n"
            f"stdout: {proc.stdout.strip()}\n"
            f"stderr: {proc.stderr.strip()}"
        )

    return output_path


def collect_inputs(paths: list[str]) -> list[Path]:
    files: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            files.extend(sorted(p.rglob("*.drawio")))
        elif p.is_file():
            files.append(p)
        else:
            raise FileNotFoundError(f"Path not found: {p}")
    return files


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Render .drawio diagrams to PNG/SVG/PDF via draw.io CLI."
    )
    parser.add_argument(
        "inputs",
        nargs="+",
        help="One or more .drawio files or directories containing .drawio files.",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="Output file path (only valid when rendering a single input file).",
    )
    parser.add_argument(
        "-f",
        "--format",
        default="png",
        choices=["png", "svg", "pdf", "jpg"],
        help="Output format (default: png).",
    )
    parser.add_argument(
        "-s",
        "--scale",
        type=float,
        default=2.0,
        help="Export scale multiplier for crisp high-DPI output (default: 2.0).",
    )
    parser.add_argument(
        "-b",
        "--border",
        type=int,
        default=24,
        help="Border padding in pixels around the diagram (default: 24).",
    )
    parser.add_argument(
        "--theme",
        default="light",
        choices=["light", "dark", "auto"],
        help="Render theme (default: light).",
    )
    parser.add_argument(
        "--transparent",
        action="store_true",
        help="Render with transparent background.",
    )
    parser.add_argument(
        "--no-embed",
        action="store_true",
        help="Do not embed editable draw.io XML metadata inside the output.",
    )
    parser.add_argument(
        "--no-normalize",
        action="store_true",
        help="Skip draw.io --normalize pass before export.",
    )
    args = parser.parse_args()

    files = collect_inputs(args.inputs)
    if not files:
        print("No .drawio files found.", file=sys.stderr)
        return 1
    if args.output and len(files) > 1:
        print("--output can only be used with a single input file.", file=sys.stderr)
        return 1

    for f in files:
        out = render_diagram(
            f,
            Path(args.output) if args.output else None,
            fmt=args.format,
            scale=args.scale,
            border=args.border,
            theme=args.theme,
            transparent=args.transparent,
            embed_diagram=not args.no_embed,
            normalize=not args.no_normalize,
        )
        size_kb = out.stat().st_size / 1024
        dims = get_png_dimensions(out) if args.format == "png" else None
        dim_str = f" ({dims[0]}x{dims[1]} px)" if dims else ""
        print(f"Rendered: {out}{dim_str} [{size_kb:.1f} KB]")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
