#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///

import os
import sys
import glob
import re
import argparse
import subprocess
from pathlib import Path

parser = argparse.ArgumentParser(
    description="Compare image sizes: Original vs WebP sister vs JXL encodes."
)
parser.add_argument(
    "-d", "--distances",
    default="0.0,1.0,2.5,4.0",
    help="Comma-separated Butteraugli distances (0.0=lossless, 1.0=visually lossless, 2.5=high, 4.0=web lossy).",
)
parser.add_argument(
    "-e", "--effort",
    type=int,
    default=7,
    help="Encoding effort 1-9 (default: 7).",
)
parser.add_argument(
    "--out-dir",
    type=Path,
    default=Path("/tmp/jxl_experiments"),
    help="Directory to save generated JXL files (default: /tmp/jxl_experiments).",
)
parser.add_argument(
    "--base-dir",
    type=Path,
    default=Path("/home/aritra/Desktop/my_blogs"),
    help="Base repository directory.",
)

args = parser.parse_args()

distances = [float(x.strip()) for x in args.distances.split(",") if x.strip()]
args.out_dir.mkdir(parents=True, exist_ok=True)

images_dir = args.base_dir / "public" / "images"
posts_dir = args.base_dir / "src" / "pages" / "posts"
public_dir = args.base_dir / "public"

def format_bytes(n: int) -> str:
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.2f} MB"
    return f"{n / 1024:.1f} KB"

# 1. Collect active blog post contents
active_posts = []
for p in list(posts_dir.glob("*.md")) + list(posts_dir.glob("*.mdx")):
    txt = p.read_text(encoding="utf-8")
    if re.search(r"^show:\s*true\b", txt, re.M):
        active_posts.append(txt)

# 2. Identify target non-webp files with webp sister mentioned in active posts
targets = []
for root, _, files in os.walk(images_dir):
    for f in sorted(files):
        p = Path(root) / f
        if p.suffix.lower() == ".webp":
            continue
        sister = p.with_suffix(".webp")
        if not sister.exists():
            continue
        rel_to_public = "/" + str(sister.relative_to(public_dir))
        if any(rel_to_public in post for post in active_posts):
            targets.append((p, sister))

targets.sort(key=lambda item: str(item[0].relative_to(images_dir)))

if not targets:
    print("No matching files found.")
    sys.exit(0)

# Check ffmpeg availability
if not subprocess.run(["which", "ffmpeg"], capture_output=True).stdout:
    sys.stderr.write("Error: ffmpeg not found in PATH.\n")
    sys.exit(1)

# 3. Process conversions
is_single_distance = len(distances) == 1

if is_single_distance:
    d = distances[0]
    header = (
        f"| Filename Root | Original Size | WebP Size (% of Orig) | JXL (d={d}) Size (% of WebP) |\n"
        f"| :--- | :--- | :--- | :--- |"
    )
    print(header)
else:
    cols = " | ".join([f"JXL d={d} (% of WebP)" for d in distances])
    aligns = " | ".join([":---" for _ in distances])
    header = (
        f"| Filename Root | Original Size | WebP Size (% of Orig) | {cols} |\n"
        f"| :--- | :--- | :--- | {aligns} |"
    )
    print(header)

total_orig = 0
total_webp = 0
total_jxl_by_dist = {d: 0 for d in distances}

for orig_path, sister_path in targets:
    rel_root = orig_path.relative_to(images_dir)
    orig_sz = orig_path.stat().st_size
    webp_sz = sister_path.stat().st_size
    total_orig += orig_sz
    total_webp += webp_sz

    webp_pct = (webp_sz / orig_sz * 100) if orig_sz else 0
    orig_str = format_bytes(orig_sz)
    webp_str = f"{format_bytes(webp_sz)} ({webp_pct:.1f}%)"

    jxl_cols = []
    for d in distances:
        tag = f"d{d}".replace(".", "_")
        dest_sub = args.out_dir / rel_root.parent
        dest_sub.mkdir(parents=True, exist_ok=True)
        out_file = dest_sub / f"{orig_path.stem}_{tag}.jxl"

        cmd = [
            "ffmpeg", "-y", "-i", str(orig_path),
            "-c:v", "libjxl",
            "-distance", str(d),
            "-effort", str(args.effort),
            "-update", "1",
            str(out_file)
        ]
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if res.returncode == 0 and out_file.exists():
            jxl_sz = out_file.stat().st_size
            total_jxl_by_dist[d] += jxl_sz
            jxl_pct = (jxl_sz / webp_sz * 100) if webp_sz else 0
            jxl_cols.append(f"{format_bytes(jxl_sz)} ({jxl_pct:.1f}%)")
        else:
            jxl_cols.append("ERROR")

    if is_single_distance:
        print(f"| `{rel_root}` | {orig_str} | {webp_str} | {jxl_cols[0]} |")
    else:
        jxl_part = " | ".join(jxl_cols)
        print(f"| `{rel_root}` | {orig_str} | {webp_str} | {jxl_part} |")

# Print totals
total_webp_pct = (total_webp / total_orig * 100) if total_orig else 0
orig_tot_str = format_bytes(total_orig)
webp_tot_str = f"{format_bytes(total_webp)} ({total_webp_pct:.1f}%)"

if is_single_distance:
    d = distances[0]
    jxl_tot = total_jxl_by_dist[d]
    jxl_tot_pct = (jxl_tot / total_webp * 100) if total_webp else 0
    print(f"| **TOTALS ({len(targets)} files)** | **{orig_tot_str}** | **{webp_tot_str}** | **{format_bytes(jxl_tot)} ({jxl_tot_pct:.1f}%)** |")
else:
    tot_cols = []
    for d in distances:
        jxl_tot = total_jxl_by_dist[d]
        jxl_tot_pct = (jxl_tot / total_webp * 100) if total_webp else 0
        tot_cols.append(f"**{format_bytes(jxl_tot)} ({jxl_tot_pct:.1f}%)**")
    tot_part = " | ".join(tot_cols)
    print(f"| **TOTALS ({len(targets)} files)** | **{orig_tot_str}** | **{webp_tot_str}** | {tot_part} |")
