#!/usr/bin/env python3
"""Build the CV from _cv/cv.tex: the PDF and the data for the /cv/ page.

    python bin/build_cv.py            build once
    python bin/build_cv.py --watch    rebuild every time a file in _cv/ is saved

It compiles _cv/cv.pdf, copies it to assets/pdf/Kyriakos_CV.pdf (the file the
site links to) and regenerates _data/cv_tex.json with bin/cv_from_latex.py, so
a running `jekyll serve` or `docker compose up` shows the new PDF and page.

It compiles with the first of these it finds:

  - latexmk or pdflatex from an installed TeX Live or MiKTeX;
  - Docker, with the TeX Live project's own image (texlive/texlive, full
    scheme), which the deploy workflow uses too. The first run downloads it
    (about 2.7 GB, from Docker Hub). Docker Desktop must be running.

--engine picks one explicitly. The deploy workflow runs
`build_cv.py --engine docker --pdf-only`, so a local build is the same build.
Standard library only.
"""

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CV_DIR = ROOT / "_cv"
TEX = "cv.tex"
PDF = CV_DIR / "cv.pdf"
SITE_PDF = ROOT / "assets" / "pdf" / "Kyriakos_CV.pdf"
PAGE_DATA = ROOT / "_data" / "cv_tex.json"
PARSER = ROOT / "bin" / "cv_from_latex.py"

# The TeX Live project's official image, full scheme. Docker Hub serves it
# through a CDN; ghcr.io images can download very slowly outside GitHub.
IMAGE = "texlive/texlive:latest"
# Stop at the first error, and print it with its file and line.
FLAGS = ["-file-line-error", "-halt-on-error", "-interaction=nonstopmode"]
# -g: always compile. Without it, latexmk skips a document whose last build
# failed until its source changes, e.g. after a PDF viewer locked the output.
LATEXMK_FLAGS = ["-pdf", "-g"]
WATCHED = {".tex", ".bib", ".cls", ".sty"}


class BuildError(Exception):
    pass


def rel(path):
    return path.relative_to(ROOT).as_posix()


def pick_engine(requested):
    if requested != "auto":
        return requested
    # MiKTeX ships latexmk without the Perl it needs, so on Windows use it only
    # when Perl is there too. pdflatex alone builds this CV just as well.
    if shutil.which("latexmk") and (os.name != "nt" or shutil.which("perl")):
        return "latexmk"
    if shutil.which("pdflatex"):
        return "pdflatex"
    if shutil.which("docker"):
        return "docker"
    raise BuildError(
        "No way to compile LaTeX found. Either start Docker Desktop (the first\n"
        "build then downloads a TeX Live image, about 2.7 GB), or install\n"
        "TeX Live (https://tug.org/texlive/) or MiKTeX (https://miktex.org/)."
    )


def prepare_docker(image):
    if subprocess.run(["docker", "info"], capture_output=True).returncode != 0:
        raise BuildError("Docker is installed but not running: start Docker Desktop and retry.")
    if subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode != 0:
        print(f"Downloading {image} (about 2.7 GB, first build only)...", flush=True)
        if subprocess.run(["docker", "pull", image]).returncode != 0:
            raise BuildError(f"Could not download {image}.")


def docker_cmd(image):
    cmd = ["docker", "run", "--rm", "-v", f"{CV_DIR}:/work", "-w", "/work"]
    # Pass the date settings the deploy workflow uses to fix \today.
    for var in ("SOURCE_DATE_EPOCH", "FORCE_SOURCE_DATE"):
        if var in os.environ:
            cmd += ["-e", var]
    if hasattr(os, "getuid"):
        # Linux and macOS: write the output as the current user, not root.
        cmd += ["--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp"]
    return cmd + [image]


def run(cmd):
    proc = subprocess.run(cmd, cwd=CV_DIR, capture_output=True, text=True, errors="replace")
    return proc.returncode, proc.stdout + proc.stderr


def explain_failure(output):
    """The error lines LaTeX printed, with the context it gives after each."""
    lines = output.splitlines()
    found = []
    for i, line in enumerate(lines):
        if re.match(r"^\S+\.(tex|sty|cls|bib):\d+: ", line) or line.startswith("! "):
            found.extend(lines[i : i + 4])
            found.append("")
    return "\n".join(found).rstrip() or "\n".join(lines[-30:])


def compile_pdf(engine, image, verbose):
    if engine == "docker":
        prefix = docker_cmd(image)
        runs = [[*prefix, "latexmk", *LATEXMK_FLAGS, *FLAGS, TEX]]
    elif engine == "latexmk":
        runs = [[shutil.which("latexmk") or "latexmk", *LATEXMK_FLAGS, *FLAGS, TEX]]
    else:
        # pdflatex without latexmk: rerun while LaTeX asks for it, at most 3 times.
        runs = [[shutil.which("pdflatex") or "pdflatex", *FLAGS, TEX]] * 3

    started = time.monotonic()
    output = ""
    for i, cmd in enumerate(runs):
        code, output = run(cmd)
        if verbose:
            print(output)
        if code != 0:
            if "I can't write on file" in output:
                raise BuildError(
                    f"Could not write {rel(PDF)}: close it in the program that has it open.\n"
                    "Adobe Reader locks the PDFs it shows; SumatraPDF, a browser or VS Code don't."
                )
            raise BuildError(f"LaTeX failed:\n{explain_failure(output)}")
        if engine == "pdflatex" and not re.search(r"Rerun to get|Label\(s\) may have changed", output):
            break
    # latexmk prints nothing when the PDF is already up to date; the log has it.
    log = CV_DIR / "cv.log"
    log_text = log.read_text(errors="replace") if log.exists() else ""
    pages = re.search(r"Output written on \S+ \((\d+) pages?", output) or re.search(
        r"Output written on \S+ \((\d+) pages?", log_text
    )
    return time.monotonic() - started, pages.group(1) if pages else "?"


def publish_pdf():
    SITE_PDF.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copyfile(PDF, SITE_PDF)
    except PermissionError:
        raise BuildError(
            f"Could not overwrite {rel(SITE_PDF)}: close the program that has it open."
        )


def generate_page():
    version = hashlib.sha256(SITE_PDF.read_bytes()).hexdigest()[:12] if SITE_PDF.exists() else None
    cmd = [sys.executable, str(PARSER), str(CV_DIR / TEX), str(PAGE_DATA)]
    if version:
        cmd += ["--pdf-version", version]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise BuildError(f"The /cv/ page can't show this:\n{proc.stderr.strip()}")


def build(args, engine):
    """One build. Returns True if everything succeeded."""
    ok = True
    try:
        seconds, pages = compile_pdf(engine, args.image, args.verbose)
        publish_pdf()
        print(f"PDF: {rel(PDF)} ({pages} pages, {seconds:.1f} s), copied to {rel(SITE_PDF)}")
    except BuildError as e:
        print(e, file=sys.stderr)
        ok = False
    if not args.pdf_only:
        try:
            generate_page()
            print(f"Web page: {rel(PAGE_DATA)} regenerated")
        except BuildError as e:
            print(e, file=sys.stderr)
            ok = False
    return ok


def snapshot():
    times = {}
    for p in CV_DIR.iterdir():
        if p.suffix.lower() in WATCHED:
            try:
                times[p.name] = p.stat().st_mtime_ns
            except FileNotFoundError:  # an editor replacing the file as we look
                pass
    return times


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--watch", action="store_true", help="rebuild whenever a file in _cv/ changes")
    ap.add_argument("--engine", choices=["auto", "latexmk", "pdflatex", "docker"], default="auto")
    ap.add_argument("--image", default=IMAGE, help=f"Docker image for --engine docker (default {IMAGE})")
    ap.add_argument("--pdf-only", action="store_true", help="skip regenerating the /cv/ page data")
    ap.add_argument("--verbose", action="store_true", help="show LaTeX's full output")
    args = ap.parse_args()
    # Print each line as it happens, also into a pipe or a CI log.
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)

    try:
        engine = pick_engine(args.engine)
        print(f"Compiling with {engine}" + (f" ({args.image})." if engine == "docker" else "."))
        if engine == "docker":
            prepare_docker(args.image)
    except BuildError as e:
        sys.exit(str(e))

    ok = build(args, engine)
    if not args.watch:
        sys.exit(0 if ok else 1)

    print("Watching _cv/ for changes. Press Ctrl+C to stop.", flush=True)
    seen = snapshot()
    try:
        while True:
            time.sleep(0.5)
            now = snapshot()
            if now != seen:
                time.sleep(0.3)  # let the editor finish writing
                seen = snapshot()
                print(f"\n{time.strftime('%H:%M:%S')} change detected, rebuilding...", flush=True)
                build(args, engine)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
