"""shot.py [--open-details] PAGE_DIR OUT_DIR [FILE] [WIDTHS] [SCHEMES] [TILE] — screenshots of a local page.

Runs inside the research-browser container in a headless Chromium of its own, with a fresh temporary
profile: never the research browser and never its profile. For each width and colour scheme it opens
PAGE_DIR/FILE in a new context, waits for the page and its fonts, and saves a full-page
OUT_DIR/WIDTH-SCHEME.png, or with a TILE above 0 that page cut top to bottom into tiles TILE CSS
pixels high, OUT_DIR/WIDTH-SCHEME-01.png and on (the last one shorter). OUT_DIR/report.json holds per
shot the PNG or the tile names, the viewport width, the page's scrollWidth and clientWidth (unequal
means sideways overflow), document.compatMode (BackCompat means no doctype), its console errors and
failed requests, and its anchors: the first 300 elements with an id, in document order, each as tag, id
and top (its top edge in CSS pixels from the top of the page, so it starts in tile top // TILE + 1). FILE defaults to index.html; WIDTHS and SCHEMES are comma-separated, by default
390,1280 and light,dark; TILE is 0 (no tiles, the default) or 200 to 20000. --open-details (at any place)
opens every foldable block (<details>) before the shot, nested ones too; report.json then says how many
(detailsOpened, 0 without the flag).

Exit codes: 0 done · 1 bad usage · 6 the render failed
"""

import enum
import itertools
import json
import os
import pathlib
import sys

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

CHROMIUM = "/usr/bin/chromium"
SCHEMES = ("light", "dark")
MIN_WIDTH, MAX_WIDTH = 200, 3840
MIN_TILE, MAX_TILE = 200, 20000
PHONE_BELOW = 600  # narrower viewports render at scale 2, as a phone screen does
# the full-page size exactly as Playwright measures it, so the tile clips cover its full-page PNG
PAGE_SIZE_JS = """() => {
  const b = document.body, d = document.documentElement;
  return [Math.max(b.scrollWidth, d.scrollWidth, b.offsetWidth, d.offsetWidth, b.clientWidth, d.clientWidth),
          Math.max(b.scrollHeight, d.scrollHeight, b.offsetHeight, d.offsetHeight, b.clientHeight, d.clientHeight)];
}"""
MAX_ANCHORS = 300
# floor, so floor(top / TILE) + 1 is the tile holding the element's first pixel row
ANCHORS_JS = f"""() => Array.from(document.querySelectorAll("[id]")).filter(e => e.id).slice(0, {MAX_ANCHORS})
  .map(e => ({{tag: e.tagName.toLowerCase(), id: e.id, top: Math.floor(e.getBoundingClientRect().top + window.scrollY)}}))"""

OPEN_DETAILS = "--open-details"
# without its name a block of a group in which only one may be open stays open beside the others
OPEN_DETAILS_JS = """() => {
  const blocks = document.querySelectorAll("details");
  for (const block of blocks) { block.removeAttribute("name"); block.open = true; }
  return blocks.length;
}"""


class Outcome(enum.IntEnum):
    DONE = 0
    USAGE = 1
    RENDER_FAILED = 6


class Usage(Exception):
    pass


def parse(args):
    """Return (page file path, out dir, [(width, scheme), ...], tile height or 0, open the foldable blocks)."""
    open_details = OPEN_DETAILS in args
    args = [a for a in args if a != OPEN_DETAILS]
    if not 2 <= len(args) <= 6:
        raise Usage("expected [--open-details] PAGE_DIR OUT_DIR [FILE] [WIDTHS] [SCHEMES] [TILE]")
    page_dir, out_dir, *given = args
    file, widths, schemes, tile = given + ["index.html", "390,1280", "light,dark", "0"][len(given) :]
    root = os.path.realpath(page_dir)
    path = os.path.realpath(os.path.join(root, file))
    if not path.startswith(root + os.sep):
        raise Usage(f"FILE {file!r} is outside the page folder")
    try:
        width_list = [int(w) for w in widths.split(",")]
    except ValueError:
        raise Usage(f"WIDTHS {widths!r} is not a comma-separated list of numbers") from None
    if not all(MIN_WIDTH <= w <= MAX_WIDTH for w in width_list):
        raise Usage(f"WIDTHS {widths!r}: each width is {MIN_WIDTH} to {MAX_WIDTH}")
    scheme_list = schemes.split(",")
    if not all(s in SCHEMES for s in scheme_list):
        raise Usage(f"SCHEMES {schemes!r}: each scheme is light or dark")
    if not (tile.isdigit() and (int(tile) == 0 or MIN_TILE <= int(tile) <= MAX_TILE)):
        raise Usage(f"TILE {tile!r}: 0 for no tiles, or {MIN_TILE} to {MAX_TILE}")
    return path, out_dir, list(itertools.product(width_list, scheme_list)), int(tile), open_details


def shoot(browser, url, width, scheme, tile, out_dir, open_details):
    phone = width < PHONE_BELOW
    ctx = browser.new_context(
        viewport={"width": width, "height": 844 if phone else 800},
        device_scale_factor=2 if phone else 1,
        color_scheme=scheme,
    )
    page = ctx.new_page()
    errors, failed = [], []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("requestfailed", lambda r: failed.append(f"{r.url} {r.failure}"))
    page.on("response", lambda r: failed.append(f"{r.url} HTTP {r.status}") if r.status >= 400 else None)
    try:
        page.goto(url, wait_until="load", timeout=60000)
        details_opened = page.evaluate(OPEN_DETAILS_JS) if open_details else 0
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except PlaywrightError:
            pass
        page.evaluate("document.fonts.ready.then(() => null)")
        scroll_width, client_width, compat_mode = page.evaluate(
            "[document.documentElement.scrollWidth, document.documentElement.clientWidth, document.compatMode]"
        )
        anchors = page.evaluate(ANCHORS_JS)
        png, tiles = None, []
        if tile:
            page_width, page_height = page.evaluate(PAGE_SIZE_JS)
            tops = range(0, page_height, tile)
            digits = max(2, len(str(len(tops))))
            for n, top in enumerate(tops, 1):
                tiles.append(f"{width}-{scheme}-{n:0{digits}}.png")
                clip = {"x": 0, "y": top, "width": page_width, "height": min(tile, page_height - top)}
                page.screenshot(path=os.path.join(out_dir, tiles[-1]), full_page=True, clip=clip)
        else:
            png = f"{width}-{scheme}.png"
            page.screenshot(path=os.path.join(out_dir, png), full_page=True)
    finally:
        ctx.close()
    return {
        "png": png,
        "tiles": tiles,
        "anchors": anchors,
        "width": width,
        "scheme": scheme,
        "scrollWidth": scroll_width,
        "clientWidth": client_width,
        "compatMode": compat_mode,
        "detailsOpened": details_opened,
        "consoleErrors": errors,
        "failedRequests": failed,
    }


def main():
    try:
        path, out_dir, shots, tile, open_details = parse(sys.argv[1:])
    except Usage as e:
        print(f"shot: {e}\nusage: {__doc__.splitlines()[0]}", file=sys.stderr)
        return Outcome.USAGE
    if not os.path.isfile(path):
        print(f"shot: no such file in the page folder: {os.path.basename(path)}", file=sys.stderr)
        return Outcome.RENDER_FAILED
    os.makedirs(out_dir, exist_ok=True)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROMIUM, chromium_sandbox=True)
            report = [shoot(browser, pathlib.Path(path).as_uri(), w, s, tile, out_dir, open_details) for w, s in shots]
            browser.close()
    except Exception as e:  # any failure here is a failed render to the caller, never a usage error
        print(f"shot: render failed: {type(e).__name__}: {str(e).splitlines()[0][:200]}", file=sys.stderr)
        return Outcome.RENDER_FAILED
    with open(os.path.join(out_dir, "report.json"), "w") as f:
        json.dump(report, f, indent=1)
    overflow = [f"{r['width']}-{r['scheme']}" for r in report if r["scrollWidth"] > r["clientWidth"]]
    opened = f"; foldable blocks opened: {report[0]['detailsOpened']}" if open_details else ""
    print(f"shot: {len(report)} screenshots of {os.path.basename(path)}; sideways overflow: {', '.join(overflow) or 'none'}{opened}")
    return Outcome.DONE


if __name__ == "__main__":
    sys.exit(int(main()))
