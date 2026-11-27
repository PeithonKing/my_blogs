# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Export the files the CoreXY post's widgets need, from the toy's repo.

  uv run scripts/corexy_export.py              # clones the design repo from GitHub
  uv run scripts/corexy_export.py <checkout>   # or use a copy of it you already have

Run it by hand after the design changes and commit what it writes; the site build does not run it.

Writes public/corexy/:
  *.stl          the assembly cut into the pieces that move together (for the 3D viewer)
  params.json    the numbers the viewer's kinematics need (frame size, pulley positions, travel)
  corexy.scad    copy of the design (the in-browser STL generator renders this with OpenSCAD WASM)
  corexy_stls.zip  the print-ready STLs from the repo's stl/ folder (the zip download button)
Needs git and OpenSCAD on the PATH.
"""
import json, re, shutil, subprocess, sys, tempfile, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO_URL = "https://github.com/PeithonKing/corexy.git"
BLOG = Path(__file__).resolve().parent.parent
OUT = BLOG / "public/corexy"
OUT.mkdir(parents=True, exist_ok=True)
work = tempfile.TemporaryDirectory()          # removed when the script ends
tmp = Path(work.name)
if len(sys.argv) > 1:
    REPO = Path(sys.argv[1]).resolve()
else:
    REPO = tmp / "corexy"
    print("cloning", REPO_URL)
    subprocess.run(["git", "clone", "--quiet", "--depth", "1", REPO_URL, str(REPO)], check=True)

# viewer group -> predicate on the component name (see COMPONENTS in corexy.scad)
GROUPS = {
    "base": lambda n: n == "base",
    "rails": lambda n: n.startswith("rail_"),
    "pul_front": lambda n: n.startswith("pul_f"),
    "pins_static": lambda n: n.startswith("pin_") and not n.startswith(("pin_beam", "pin_x_j")),
    "sliders": lambda n: n.startswith("slider_"),
    "beam": lambda n: n == "beam",
    "pul_gantry": lambda n: n.startswith("pul_j"),
    "pins_gantry": lambda n: n.startswith(("pin_beam", "pin_x_j")),
    "carriage": lambda n: n == "carriage",
    "head": lambda n: n == "head",
    "knob_a": lambda n: n == "knob_a",
    "knob_b": lambda n: n == "knob_b",
}
VARS = ["KX", "Y0", "F", "FY", "JIN", "RP", "RM", "TURN", "TIE_X", "ZA", "ZB", "KA_Z", "KB_Z",
        "CX_MAX", "JY_MIN", "JY_MAX", "KNOB_MAX", "FRAME_X", "FRAME_Y", "BX", "BY0", "BY1"]
SCAD = REPO / "corexy.scad"


def scad(body):
    return f'include <{SCAD}>\n{body}\n'


def run(args, src):
    f = tmp / f"w{abs(hash(src))}.scad"
    f.write_text(src)
    r = subprocess.run(["openscad", *args, str(f)], capture_output=True, text=True)
    if r.returncode or "ERROR" in r.stderr:
        sys.exit(r.stderr[-1500:])
    return r.stderr


# component names, from the design itself
log = run(["-D", 'part="none"', "-o", str(tmp / "n.echo")], scad('echo("NAMES", COMPONENTS);'))
echo = (tmp / "n.echo").read_text()
names = re.findall(r'"([^"]+)"', next(l for l in echo.splitlines() if l.startswith('ECHO: "NAMES"')).split(", ", 1)[1])
print(len(names), "components")

# numbers
src = scad("echo(" + ", ".join(f'"{v}", {v}' for v in VARS) + ");")
run(["-D", 'part="none"', "-o", str(tmp / "p.echo")], src)
line = next(l for l in (tmp / "p.echo").read_text().splitlines() if l.startswith('ECHO: "KX"'))
vals = re.findall(r'"([A-Za-z_0-9]+)", (-?[0-9.e+-]+)', line)
params = {k: float(v) for k, v in vals}
(OUT / "params.json").write_text(json.dumps(params, indent=1))
print(params)


def export(group):
    pick = [n for n in names if GROUPS[group](n)]
    body = "for (n = " + json.dumps(pick) + ") color(\"white\") component(n);"
    run(["--export-format", "binstl", "-D", 'part="none"', "-o", str(OUT / f"{group}.stl")], scad(body))
    return group, len(pick), (OUT / f"{group}.stl").stat().st_size


with ThreadPoolExecutor(6) as ex:
    for g, n, size in ex.map(export, GROUPS):
        print(f"  {g:12s} {n:2d} components  {size / 1e3:7.0f} kB")

shutil.copyfile(SCAD, OUT / "corexy.scad")
with zipfile.ZipFile(OUT / "corexy_stls.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted((REPO / "stl").glob("*.stl")):
        # fixed timestamp: the same STLs always give the same zip, so git sees no false change
        info = zipfile.ZipInfo(f"corexy_stls/{f.name}", date_time=(2026, 1, 1, 0, 0, 0))
        z.writestr(info, f.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
print("zip:", len(list((REPO / 'stl').glob('*.stl'))), "STLs ->", round((OUT / 'corexy_stls.zip').stat().st_size / 1e3), "kB")
