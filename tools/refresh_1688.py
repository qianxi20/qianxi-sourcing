#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Rotate 1688 snapshot cards on gift.qqc.me.

Picks the N oldest categories in tools/snapshots.json (default 3), opens the
1688 search page for each in the Tabbit browser (logged-in profile), grabs the
lowest listed price + a 1280x800 screenshot, converts it to a 960x600 JPEG in
assets/1688/<slug>.jpg, regenerates the card block between the SNAPSHOTS
markers in index.html, then publishes (GitHub via gh api + Tencent Cloud
mirror) and pings IndexNow.

Exit codes: 0 = ok, 2 = 1688 captcha (slider) blocked us, 1 = other error.
When blocked nothing on the site is changed.
"""
import argparse
import base64
import json
import random
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parent.parent
STATE = REPO / "tools" / "snapshots.json"
INDEX = REPO / "index.html"
TB = r"C:/Users/Administrator/AppData/Local/Tabbit/LocalAgent/bin/tabbit-cli.exe"
DEPLOY = r"C:/Users/Administrator/WorkBuddy/2026-12-18-19-38-48/deploy_to_server.sh"
REPO_SLUG = "qianxi20/qianxi-sourcing"
INDEXNOW_KEY = "4a68aeccee15485f97fe1c3504c797dd"
TZ = timezone(timedelta(hours=8))

JS_TEMPLATE = r'''
const np = await context.newPage();
try {
  await np.setViewportSize({width:1280, height:800});
  const KW = __KEYWORD__;
  const url = "https://s.1688.com/selloffer/offer_search.htm?keywords=" + __KEYWORD_GBK__;
  await np.goto(url, {waitUntil:"domcontentloaded", timeout:35000});
  await np.waitForTimeout(6500);
  const info = await np.evaluate((KW) => {
    const txt = (document.body.innerText || "");
    const cards = [...document.querySelectorAll('[class*="feedCard"]')].filter(e => e.offsetWidth);
    const blocked = /_____tmd_____\/punish/.test(location.href) || /拖动下方滑块|验证码拦截|滑块完成验证/.test(txt.slice(0, 600)) || (cards.length === 0 && /滑块|验证/.test(txt.slice(0, 300)));
    const kwInput = document.getElementById("alisearch-input") || document.querySelector('input[name="keywords"]');
    const shownKw = kwInput ? (kwInput.value || "").trim() : "";
    const kwOk = shownKw.includes(KW) || (document.title || "").includes(KW);
    const prices = [];
    for (const c of cards.slice(0, 20)) {
      const els = [...c.querySelectorAll('[class*="priceItem"]')];
      const src = els.length ? els.map(e => e.innerText || "").join(" ") : (c.innerText || "");
      const m = src.match(/[\u00a5\uffe5]\s*(\d+)(?:\s*\.\s*(\d+))?/);
      if (m) {
        const v = parseFloat(m[1] + (m[2] ? "." + m[2] : ""));
        if (v > 0 && v < 10000000) prices.push(v);
      }
    }
    return {blocked, kwOk, shownKw: shownKw.slice(0, 60), cards: cards.length, prices, finalUrl: location.href.slice(0, 140)};
  }, KW);
  if (info.blocked) return {blocked: true, finalUrl: info.finalUrl};
  if (!info.kwOk) return {blocked: false, error: "keyword echo mismatch: expected " + KW + ", page shows " + info.shownKw, cards: info.cards, finalUrl: info.finalUrl};
  if (!info.prices.length) return {blocked: false, error: "no price found on page", cards: info.cards, finalUrl: info.finalUrl};
  await np.evaluate(() => window.scrollTo(0, 430));
  await np.waitForTimeout(1200);
  const shot = await np.screenshot({type: "png"});
  return {blocked: false, minPrice: Math.min(...info.prices), cards: info.cards, shotPath: shot && shot.path, finalUrl: info.finalUrl};
} finally {
  await np.close().catch(() => {});
}
'''


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


def today():
    return datetime.now(TZ).strftime("%Y-%m-%d")


def pretty_date(iso):
    d = datetime.strptime(iso, "%Y-%m-%d")
    return f"{d.day} {d.strftime('%b %Y')}"


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def fmt_price(v):
    s = f"{float(v):.4f}".rstrip("0").rstrip(".")
    return s or "0"


def render_cards(cats):
    out = []
    for c in cats:
        slug = c["slug"]
        v = c["captured"].replace("-", "")
        out.append(
            '      <div class="snap-card">\n'
            f'        <a class="snap-shot" href="assets/1688/{slug}.jpg" target="_blank" rel="noopener" title="Open full-size screenshot">'
            f'<img src="assets/1688/{slug}.jpg?v={v}" width="960" height="600" loading="lazy" decoding="async" alt="{esc(c["alt"])}"></a>\n'
            '        <div class="snap-cap">\n'
            f'          <div class="snap-name"><a href="1688-{slug}.html" title="Open the {esc(c["name"])} sourcing page">{esc(c["name"])}</a></div>\n'
            f'          <div class="snap-price">From ¥{c["price"]} / {c["unit"]}</div>\n'
            f'          <div class="snap-meta">CNY · ex-factory price · captured {pretty_date(c["captured"])}</div>\n'
            '        </div>\n'
            '      </div>'
        )
    return "\n\n".join(out)


def write_html(cats):
    s = INDEX.read_text(encoding="utf-8")
    a = s.index("<!-- SNAPSHOTS:START -->") + len("<!-- SNAPSHOTS:START -->")
    b = s.index("<!-- SNAPSHOTS:END -->")
    new = "\n" + render_cards(cats) + "\n"
    INDEX.write_text(s[:a] + new + s[b:], encoding="utf-8")


def parse_tabbit(stdout):
    for line in stdout.splitlines():
        line = line.strip()
        if line.startswith("{") and '"status"' in line:
            try:
                return json.loads(line)
            except Exception:
                continue
    return None


def fetch_category(cat, task="snap1688"):
    kw = cat["keyword"]
    try:
        gbk = urllib.parse.quote(kw.encode("gbk"))
    except UnicodeEncodeError:
        gbk = urllib.parse.quote(kw.encode("gb18030"))
    js = JS_TEMPLATE.replace("__KEYWORD_GBK__", json.dumps(gbk)).replace("__KEYWORD__", json.dumps(kw, ensure_ascii=False))
    r = run([TB, "nodejs", "--task", task, "--timeout-ms", "120000"], input=js)
    try:
        run([TB, "finish", "--task", task], timeout=30)
    except Exception:
        pass
    data = parse_tabbit(r.stdout)
    if not data:
        return {"error": "unparseable tabbit output: " + (r.stdout or r.stderr)[-300:]}
    res = data.get("result") or {}
    if data.get("status") != "succeeded" or res.get("error"):
        return {"error": "tabbit nodejs failed: " + str(res.get("error") or data)[:300]}
    val = res.get("value")
    if not isinstance(val, dict):
        return {"error": "no value returned: " + str(val)[:200]}
    return val


def save_image(shot_path, dst):
    im = Image.open(shot_path).convert("RGB")
    w, h = im.size
    ratio = 960 / 600
    if w / h > ratio:
        nw = int(h * ratio)
        x0 = max(0, (w - nw) // 2)
        im = im.crop((x0, 0, x0 + nw, h))
    else:
        nh = int(w / ratio)
        im = im.crop((0, 0, w, nh))
    im = im.resize((960, 600), Image.LANCZOS)
    for q in (78, 72, 66):
        im.save(dst, "JPEG", quality=q, optimize=True, progressive=True)
        if dst.stat().st_size <= 180 * 1024:
            break
    return dst.stat().st_size


def gh(args, inp=None):
    r = run(["gh"] + args, input=inp)
    if r.returncode != 0:
        raise RuntimeError("gh failed: " + (r.stderr or r.stdout)[:400])
    return json.loads(r.stdout) if r.stdout.strip() else {}


def publish(message, files):
    remote = gh(["api", f"repos/{REPO_SLUG}/git/ref/heads/main"])["object"]["sha"]
    rtree = gh(["api", f"repos/{REPO_SLUG}/git/commits/{remote}"])["tree"]["sha"]
    entries = []
    for path in files:
        content = base64.b64encode((REPO / path).read_bytes()).decode()
        blob = gh(["api", f"repos/{REPO_SLUG}/git/blobs", "--input", "-"], json.dumps({"content": content, "encoding": "base64"}))
        entries.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})
    tree = gh(["api", f"repos/{REPO_SLUG}/git/trees", "--input", "-"], json.dumps({"base_tree": rtree, "tree": entries}))
    commit = gh(["api", f"repos/{REPO_SLUG}/git/commits", "--input", "-"], json.dumps({"message": message, "tree": tree["sha"], "parents": [remote]}))
    ref = gh(["api", f"repos/{REPO_SLUG}/git/refs/heads/main", "-X", "PATCH", "--input", "-"], json.dumps({"sha": commit["sha"]}))
    print(f"pushed {remote[:7]} -> {ref['object']['sha'][:7]} tree {tree['sha'][:7]}")
    return ref["object"]["sha"]


def wait_pages(sha, timeout=180):
    """Wait until GitHub Pages finished building this commit, then confirm the
    live page contains the freshly captured date on at least one card."""
    end = time.time() + timeout
    built = False
    while time.time() < end:
        try:
            b = gh(["api", f"repos/{REPO_SLUG}/pages/builds/latest"])
            if b.get("status") == "built" and b.get("commit") == sha:
                built = True
                break
        except Exception:
            pass
        time.sleep(10)
    if not built:
        print("pages build not confirmed within", timeout, "s ...")
        return False
    # Build is done; the extra live fetch is only a sanity check (can be reset
    # by the network, so retry a few times with curl and do not fail the run).
    for _ in range(3):
        time.sleep(4)
        r = run(["curl", "-s", "-m", "15", "https://gift.qqc.me/index.html?cb=" + str(int(time.time()))])
        body = r.stdout or ""
        if "SNAPSHOTS:START" in body and f"captured {pretty_date(today())}" in body:
            return True
    print("note: build finished but live fetch did not confirm the new date yet")
    return True


def deploy_mirror():
    r = run(["bash", DEPLOY])
    print("mirror:", (r.stdout.strip().splitlines() or [""])[-1] or r.stderr[-200:])
    return r.returncode == 0


def ping_indexnow(urls):
    payload = json.dumps({
        "host": "gift.qqc.me",
        "key": INDEXNOW_KEY,
        "keyLocation": f"https://gift.qqc.me/{INDEXNOW_KEY}.txt",
        "urlList": urls,
    }).encode()
    req = urllib.request.Request("https://api.indexnow.org/indexnow", data=payload, headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            print("indexnow:", r.status)
    except Exception as e:
        print("indexnow: error", e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=3)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--slug", help="force specific slug(s), comma-separated")
    ap.add_argument("--no-sleep", action="store_true")
    args = ap.parse_args()

    state = json.loads(STATE.read_text(encoding="utf-8"))
    cats = state["categories"]

    if args.dry_run:
        write_html(cats)
        print("dry-run: rendered", len(cats), "cards into index.html")
        return 0

    order = list(range(len(cats)))
    order.sort(key=lambda i: (cats[i]["captured"], i))
    if args.slug:
        wanted = [s.strip() for s in args.slug.split(",") if s.strip()]
        picks = [i for s in wanted for i, c in enumerate(cats) if c["slug"] == s]
        if len(picks) != len(wanted):
            print("unknown slug in", args.slug)
            return 1
    else:
        picks = order[: args.count]

    d = today()
    changed = []
    for n, i in enumerate(picks):
        c = cats[i]
        print(f"[{n + 1}/{len(picks)}] {c['slug']} keyword={c['keyword']} ...", flush=True)
        val = fetch_category(c)
        if val.get("blocked"):
            print("BLOCKED: 1688 captcha/slider page for", c["slug"], val.get("finalUrl", ""))
            print("Nothing was changed. Open s.1688.com in the Tabbit window and drag the slider, then rerun.")
            return 2
        if val.get("error"):
            print("ERROR:", val["error"])
            return 1
        price = fmt_price(val["minPrice"])
        shot = val.get("shotPath")
        if not shot or not Path(shot).exists():
            print("ERROR: screenshot file missing for", c["slug"], shot)
            return 1
        dst = REPO / "assets" / "1688" / f"{c['slug']}.jpg"
        size = save_image(shot, dst)
        print(f"    cards={val.get('cards')} minPrice={price} (was {c['price']}) img={size // 1024}KB")
        c["price"] = price
        c["captured"] = d
        changed.append(c["slug"])
        if n < len(picks) - 1 and not args.no_sleep:
            wait = random.uniform(40, 60)
            print(f"    sleeping {wait:.0f}s before next search ...", flush=True)
            time.sleep(wait)

    state["updated"] = d
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_html(cats)

    # keep the 11 category landing pages in sync with fresh prices / dates
    changed_pages = []
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("build_category_pages", REPO / "tools" / "build_category_pages.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        changed_pages, idx_changed = mod.build()
        print("category pages updated:", ", ".join(changed_pages) or "none", "| index chips:", idx_changed)
    except Exception as e:
        print("category pages rebuild failed:", e)

    files = ["index.html", "tools/snapshots.json"] + [f"assets/1688/{s}.jpg" for s in changed] + changed_pages
    msg = f"Refresh 1688 snapshots: {', '.join(changed)} (captured {d})"
    sha = publish(msg, files)
    ok = wait_pages(sha, timeout=180)
    print("live on GitHub Pages:", ok, sha[:7])
    deploy_mirror()
    ping_urls = ["https://gift.qqc.me/", "https://gift.qqc.me/how-it-works.html"]
    ping_urls += [f"https://gift.qqc.me/{p}" for p in changed_pages]
    ping_indexnow(ping_urls)
    print("OK refreshed:", ", ".join(f"{s}" for s in changed))
    for c in cats:
        if c["slug"] in changed:
            print(f"  - {c['name']}: From ¥{c['price']} / {c['unit']} (captured {c['captured']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
