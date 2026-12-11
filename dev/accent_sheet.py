"""Foglio di confronto del colore di accento sulle copertine vere della cronologia d'ascolto.

Esegue cover_accent_info() di desk-player (la copia di lavoro e, con --base, la versione di un
commit o di un ramo) sulle copertine di history.json e disegna un PNG: copertina, poi un pallino
col colore di ogni versione. Serve a giudicare un ritocco all'algoritmo prima di rilasciarlo.

Gira sul PC (serve Pillow; per --base serve git), non sulla scheda:

    scp <utente>@<scheda>:.config/desk-player/history.json .
    python dev/accent_sheet.py history.json accent.png --base main

Le copertine (64 px per il calcolo, 300 px per il foglio) vengono scaricate dal CDN di Spotify in
una cartella di cache (--cache, predefinita: accent-covers nella cartella temporanea).
"""
import argparse
import ast
import json
import os
import subprocess
import sys
import tempfile
import urllib.request

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BG = (0x10, 0x11, 0x14)


class FakePixbuf:
    """Quel poco di GdkPixbuf che serve a cover_accent_info(), sopra un'immagine Pillow."""

    def __init__(self, im):
        self.im = im.convert("RGB")

    def scale_simple(self, w, h, _interp):
        return FakePixbuf(self.im.resize((w, h), Image.BILINEAR))

    def get_pixels(self):
        return self.im.tobytes()

    def get_n_channels(self):
        return 3

    def get_rowstride(self):
        return self.im.width * 3


class _Interp:
    BILINEAR = None


class _GdkPixbuf:
    InterpType = _Interp


def load_algorithm(source):
    """cover_accent_info() e tutto ciò che usa (funzioni e costanti di primo livello), presi dal
    sorgente dell'app senza importarlo: l'app richiede GTK, qui non serve."""
    tree = ast.parse(source)
    defs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    consts = {t.id: n for n in tree.body if isinstance(n, ast.Assign)
              for t in n.targets if isinstance(t, ast.Name)}
    keep, todo = {}, ["cover_accent_info"]
    while todo:
        name = todo.pop()
        node = defs.get(name) or consts.get(name)
        if node is None or name in keep:
            continue
        keep[name] = node
        todo += [x.id for x in ast.walk(node) if isinstance(x, ast.Name)]
    body = sorted(keep.values(), key=lambda n: n.lineno)
    ns = {"GdkPixbuf": _GdkPixbuf}
    exec(compile(ast.Module(body=body, type_ignores=[]), "desk-player", "exec"), ns)
    return ns["cover_accent_info"]


def git_source(ref):
    return subprocess.run(["git", "show", f"{ref}:desk-player"], cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8", check=True).stdout


def fetch(url, cache):
    path = os.path.join(cache, url.rsplit("/", 1)[-1] + ".jpg")
    if not os.path.exists(path):
        with urllib.request.urlopen(url, timeout=20) as r:
            data = r.read()
        with open(path, "wb") as f:
            f.write(data)
    return Image.open(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("history", help="history.json copiato dalla scheda")
    ap.add_argument("out", help="PNG da scrivere")
    ap.add_argument("--base", help="commit o ramo da confrontare con la copia di lavoro (es. main)")
    ap.add_argument("--limit", type=int, default=48, help="copertine, dalle più recenti (48)")
    ap.add_argument("--cache", default=os.path.join(tempfile.gettempdir(), "accent-covers"))
    a = ap.parse_args()
    os.makedirs(a.cache, exist_ok=True)

    with open(os.path.join(ROOT, "desk-player"), encoding="utf-8") as f:
        versions = [("copia di lavoro", load_algorithm(f.read()))]
    if a.base:
        versions.insert(0, (a.base, load_algorithm(git_source(a.base))))

    with open(a.history, encoding="utf-8") as f:
        items = (json.load(f).get("items") or {}).values()
    items = sorted((e for e in items if e.get("image")), key=lambda e: -e.get("last", 0))[:a.limit]

    cols, cw, ch = 4, 250, 60 + 56 * len(versions)
    ch = max(ch, 140)
    W, H = cols * cw, ((len(items) + cols - 1) // cols) * ch + 30
    sheet = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 11)
    except OSError:
        try:
            font = ImageFont.truetype("arial.ttf", 12)
        except OSError:
            font = ImageFont.load_default()
    d.text((10, 8), "  |  ".join(f"{i + 1}: {name}" for i, (name, _) in enumerate(versions)),
           fill=(220, 220, 220), font=font)
    changed = 0
    for j, e in enumerate(items):
        x, y = (j % cols) * cw + 8, (j // cols) * ch + 30
        try:
            small = fetch(e["image"], a.cache)
            big = fetch(e.get("medium") or e["image"], a.cache)
        except OSError as err:
            print("copertina non scaricata:", e.get("name"), err, file=sys.stderr)
            continue
        sheet.paste(big.convert("RGB").resize((110, 110)), (x, y))
        results = [fn(FakePixbuf(small)) for _, fn in versions]
        changed += len({r[0] for r in results}) > 1
        for k, (rgb, tier) in enumerate(results):
            yy = y + k * 56
            d.ellipse((x + 120, yy + 4, x + 160, yy + 44), fill=rgb)
            d.text((x + 166, yy + 10), f"{k + 1}", fill=(150, 150, 150), font=font)
            d.text((x + 166, yy + 24), "#%02x%02x%02x" % rgb, fill=rgb, font=font)
            d.text((x + 166, yy + 36), tier, fill=(150, 150, 150), font=font)
        d.text((x, y + 114), (e.get("name") or "")[:34], fill=(200, 200, 200), font=font)
    sheet.save(a.out)
    print(f"{a.out}: {len(items)} copertine" + (f", {changed} cambiano colore" if a.base else ""))


if __name__ == "__main__":
    main()
