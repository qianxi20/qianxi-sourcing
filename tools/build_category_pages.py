#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Build the 11 category landing pages (1688-<slug>.html) from tools/snapshots.json.

Each page is a real landing page for one 1688 category: live snapshot price,
what we check before quoting, category-specific FAQs, links to related
categories, breadcrumbs + Service / FAQPage / BreadcrumbList JSON-LD.
Also refreshes the category link chips inside index.html (between the
CATLINKS markers).

Run:  python tools/build_category_pages.py
Used by tools/refresh_1688.py after every snapshot rotation (so prices and
capture dates on the category pages stay in sync with the homepage).
"""
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
STATE = REPO / "tools" / "snapshots.json"
INDEX = REPO / "index.html"
SITE = "https://gift.qqc.me"


def esc(s):
    return html.escape(s, quote=True)


def pretty_date(iso):
    d = datetime.strptime(iso, "%Y-%m-%d")
    return f"{d.day} {d.strftime('%b %Y')}"


# ---------------------------------------------------------------------------
# Per-category copy. Keep claims conservative: we verify, we never pretend to
# test/certify, we refuse branded/replica goods.
# ---------------------------------------------------------------------------
CONTENT = {
    "pet-toys": {
        "kw": "pet toys",
        "intro": "Send a photo, screenshot or 1688 link. We match the exact SKU, check the supplier and send a written quote — usually within 48 hours. $9 for one item, refunded if we can't find it.",
        "checks": [
            ("Material and chew safety", "TPR, natural rubber, cotton rope, plush or nylon — the same toy shape comes in several materials at different prices. We confirm what the listing actually uses."),
            ("Size, colour and MOQ per SKU", "Pet toys are often priced per colour or per size. We check the tier that applies to the quantity you need instead of quoting the single-piece teaser price."),
            ("Packaging and freight weight", "OPP bag, hang tag or colour box changes both unit cost and carton size. We note packaging and an estimated carton weight so you can compare landed cost."),
        ],
        "faqs": [
            ("Can you source toys that look like a specific brand?",
             "No. We only work with unbranded, white-label and OEM designs. Anything copying a brand, logo, character or patented design is turned down."),
            ("Do you test pet toys for safety?",
             "No. Product testing is not part of the fee. We can ask the supplier whether they hold existing test reports (for example EN 71 or ASTM F963 where relevant) and tell you what they send — we can't certify a product ourselves."),
            ("What MOQ should I expect for pet toys?",
             "It depends on the supplier and the SKU — commonly a minimum per colour and per size, and some factories want a minimum per carton. We confirm the exact MOQ at your quantity in the quote, before you pay anything."),
        ],
    },
    "storage-boxes": {
        "kw": "storage boxes",
        "intro": "Send a photo, screenshot or 1688 link. We match the exact box, check the supplier and send a written quote — usually within 48 hours. $9 for one item, refunded if we can't find it.",
        "checks": [
            ("Material and wall thickness", "PP, PS or fabric — two listing photos that look the same can be a rigid bin or a thin folding box. We confirm material and dimensions."),
            ("Single unit or a set", "The headline price can be for an inner tray, a lid or a full set. We check exactly what the price includes before quoting."),
            ("Volume, not weight", "Storage boxes are bulky, and couriers bill on size. We note nested or folded packing and carton dimensions, because that often decides the landed cost."),
        ],
        "faqs": [
            ("Can I order a mix of colours or sizes?",
             "Often yes, but suppliers usually set an MOQ per colour or per SKU. We confirm the mix that is actually possible at your total quantity."),
            ("Can the supplier print my logo?",
             "Some do, usually with an extra MOQ or a setup charge. We ask and put the number in the quote — custom printing is confirmed before anything is paid."),
            ("Are these prices for one box or a set?",
             "The snapshot shows the lowest listed price on the 1688 search page. What that price covers for a specific item is confirmed in your quote."),
        ],
    },
    "phone-stands": {
        "kw": "phone stands",
        "intro": "Send a photo, screenshot or 1688 link. We match the exact stand, check the supplier and send a written quote — usually within 48 hours. $9 for one item, refunded if we can't find it.",
        "checks": [
            ("Which phones it fits", "Desk stand, air-vent clip or MagSafe-style ring — we confirm model compatibility and whether a case can stay on the phone."),
            ("Material and finish", "Aluminium, zinc alloy, ABS or silicone; anodised or painted colours can differ between batches. We check the colour you need is actually in stock."),
            ("Retail packaging", "Poly bag, blister or colour box. If you're reselling, we note how the supplier packs and whether a printed box is available."),
        ],
        "faqs": [
            ("What is the MOQ for phone stands?",
             "Usually low per SKU because the items are small, but it varies by supplier and colour. We confirm the exact MOQ in the quote."),
            ("Do you handle MagSafe-compatible stands?",
             "Yes — unbranded magnetic ring stands are fine. Anything carrying a brand logo or a patented design is refused."),
            ("How heavy are they to ship?",
             "Phone stands are light and small per unit, so they consolidate easily with other items. International freight is arranged by your forwarder; our quotes exclude it."),
        ],
    },
    "squishy-toys": {
        "kw": "squishy toys",
        "intro": "Send a photo, screenshot or 1688 link. We match the exact design, check the supplier and send a written quote — usually within 48 hours. $9 for one item, refunded if we can't find it.",
        "checks": [
            ("Material: TPR, PU or silicone", "The same shape comes in slow-rising PU foam and cheaper TPR. Listing photos rarely make it clear — we confirm the material and finish."),
            ("Design and character risk", "Original shapes are fine; anything copying a brand, film or game character is refused. We check that the listing isn't an obvious IP copy."),
            ("Sealing and batch consistency", "Squishies can leak or smell after a long trip. We ask whether each piece is sealed in its own bag and what the supplier's batch consistency is like."),
        ],
        "faqs": [
            ("Can you quote 10 different designs in one order?",
             "We can search and quote them, but most suppliers set an MOQ per design, so a mixed order may not meet it. We tell you each design's MOQ before you commit."),
            ("Are children's squishy toys tested?",
             "Testing is not included. We can ask the supplier for existing reports (for example EN 71, ASTM F963 or a CPC for the US) and pass on what they give us."),
            ("Why is the listed price so low?",
             "1688 search shows the lowest starting price, often for the smallest size or a single piece. The real price at your size, design and quantity is what we confirm in the quote."),
        ],
    },
    "kitchen-tools": {
        "kw": "kitchen gadgets",
        "intro": "Send a photo, screenshot or 1688 link. We match the exact tool or set, check the supplier and send a written quote — usually within 48 hours. $9 for one item, refunded if we can't find it.",
        "checks": [
            ("Food-contact material", "Silicone, food-grade PP, stainless steel or a cheaper filler material. We confirm what the listing is made of and whether the supplier has a report."),
            ("Set composition", "A “5-piece set” can mean five different tools or five of the same. We confirm what is actually in the box and the unit price for it."),
            ("Heat, dishwasher and labelling", "Temperature rating, dishwasher safety and packaging marks matter for resale. We ask the supplier and put the answers in the quote."),
        ],
        "faqs": [
            ("Is the silicone food-grade?",
             "We ask the supplier for their material spec and any existing test reports (for example FDA or LFGB) and pass along what they actually send — we don't issue certificates ourselves."),
            ("Can I mix gadgets from different suppliers?",
             "Yes. Each product is one item at $9. If you want to order mixed sets from several factories, we can coordinate that as a handled order at 5% of goods value (minimum $20)."),
            ("Can you put my brand on the tools?",
             "Unbranded and white-label items are fine. Logo printing or custom packaging is possible with most factories but usually raises the MOQ; we check it before quoting."),
        ],
    },
    "kids-toys": {
        "kw": "kids' educational toys",
        "intro": "Send a photo, screenshot or 1688 link. We match the exact toy, check the supplier and send a written quote — usually within 48 hours. $9 for one item, refunded if we can't find it.",
        "checks": [
            ("Age grade and small parts", "Many listings are not meant for under-3s. We check the stated age range and whether the SKU has small parts."),
            ("Reports the supplier already has", "We ask for existing EN 71 / ASTM F963 / CPC or CCC documents where they apply. Testing is not included and we don't certify products."),
            ("Moulds, batteries and packaging", "Custom shapes need a mould fee; battery-powered items affect freight; colour box versus polybag changes carton size. All three go into the quote."),
        ],
        "faqs": [
            ("Do you source toys for children under 3?",
             "We can search, but we will flag the risk. Small parts and material requirements are strict in the US and EU — the supplier has to show existing reports and you decide whether to test."),
            ("Can you copy a popular toy design?",
             "No. Branded characters, lookalike designs and patented mechanisms are refused — unbranded and OEM designs only."),
            ("Can I get a sample before a bulk order?",
             "Yes, most factories send samples (sample cost and courier are usually paid by you). If you'd rather not talk to the factory yourself, we can order the sample as part of a handled order."),
        ],
    },
    "cat-scratching-boards": {
        "kw": "cat scratching boards",
        "intro": "Send a photo, screenshot or 1688 link. We match the exact board, check the supplier and send a written quote — usually within 48 hours. $9 for one item, refunded if we can't find it.",
        "checks": [
            ("Paper density and thickness", "Cheap boards shed and collapse. We confirm corrugation, density and size from the supplier instead of trusting the photo."),
            ("Shape and refill", "Round, sofa-style, wave or replaceable-core bowl — each has its own carton size and MOQ. We confirm what is included."),
            ("Volume freight", "Scratching boards are big and light, so freight is billed on volume. We note nested packing and carton dimensions."),
        ],
        "faqs": [
            ("Why is cat furniture so expensive to ship?",
             "It's volumetric weight, not actual weight. We ask the supplier for carton dimensions so you can work out shipping before you order."),
            ("Can the supplier add my brand?",
             "Some can print a logo on the board or the packaging. That usually comes with an MOQ; we ask and put the requirement in the quote."),
            ("Is the price per board or per set?",
             "The snapshot shows the lowest listed price on the 1688 search page. What it covers — one board, a refill or a pack — is confirmed in your quote."),
        ],
    },
    "press-on-nails": {
        "kw": "press-on nails",
        "intro": "Send a photo, screenshot or 1688 link. We match the exact design, check the supplier and send a written quote — usually within 48 hours. $9 for one item, refunded if we can't find it.",
        "checks": [
            ("What's in a pack", "10, 20 or 24 tips, plus glue, tabs or a file. A low price often means fewer pieces or no accessories."),
            ("Designs and MOQ by design", "Hand-painted designs are priced per style and usually have an MOQ per design; printed or plain ones are cheaper."),
            ("Glue and air freight", "Glue is a liquid and is often restricted or separately handled for air freight. We note whether the price includes it."),
        ],
        "faqs": [
            ("Can I order many different designs?",
             "Yes, but each design usually has its own MOQ. We check the minimum per style and quote only the ones that work at your quantity."),
            ("Can the supplier copy a brand design?",
             "No. Original and unbranded designs only — we refuse lookalikes of branded collections."),
            ("Does the price include glue?",
             "Not always. We confirm what accessories are in the pack and whether glue is included before quoting."),
        ],
    },
    "phone-cases": {
        "kw": "phone cases",
        "intro": "Send a photo, screenshot or 1688 link. We match the exact model and finish, check the supplier and send a written quote — usually within 48 hours. $9 for one item, refunded if we can't find it.",
        "checks": [
            ("Exact model list", "One case per model — the model list decides whether a supplier can cover your line-up. We confirm the exact models and the MOQ each one needs."),
            ("Material and mould", "TPU, PC, silicone or leather-style. Printed patterns and custom shapes need a mould or print setup fee."),
            ("Samples and fitment", "Colour can differ from photos and fitment varies by model. For new models we recommend checking a sample before bulk."),
        ],
        "faqs": [
            ("Can I order mixed models?",
             "Often yes, with a minimum per model or per colour. We confirm the supplier's terms and quote a mixed order only if the numbers work."),
            ("Can you make custom designs?",
             "Custom printing is possible at most factories with a setup fee and a higher MOQ. We confirm both before you commit."),
            ("Are branded cases allowed?",
             "No. Cases with brand logos, characters or patented designs are refused. Plain and original designs only."),
        ],
    },
    "desk-fans": {
        "kw": "desk fans",
        "intro": "Send a photo, screenshot or 1688 link. We match the exact model, check the supplier and send a written quote — usually within 48 hours. $9 for one item, refunded if we can't find it.",
        "checks": [
            ("Battery or plug-in", "A rechargeable fan contains a lithium battery — that changes air freight rules and what documents the carrier asks for."),
            ("Certificates for electricals", "CE, FCC, RoHS, UN38.3 and similar reports are sometimes claimed but not always held. We ask for existing documents; testing isn't included."),
            ("Noise, wind speed and warranty", "Specs on the listing are often rough. We confirm the model, battery capacity and what the supplier guarantees."),
        ],
        "faqs": [
            ("Can you ship a rechargeable fan by air?",
             "It depends on the battery and the carrier, and documents such as UN38.3 are usually required. Your forwarder makes the call; we confirm what the supplier can provide."),
            ("What is the MOQ for desk fans?",
             "Usually set per model and colour; it varies by factory. We confirm at your quantity in the quote."),
            ("Do you test electronics?",
             "No. We ask the supplier for existing test reports and pass them to you; certification itself is outside the $9 fee."),
        ],
    },
    "christmas-decor": {
        "kw": "Christmas decorations",
        "intro": "Send a photo, screenshot or 1688 link. We match the exact item, check the supplier and send a written quote — usually within 48 hours. $9 for one item, refunded if we can't find it.",
        "checks": [
            ("Season timing", "Christmas stock has to leave China well before the season. We check production lead time first and tell you honestly if it won't make your window."),
            ("Fragile and battery items", "Glass or ceramic ornaments break in transit; LED items bring battery rules. We confirm packaging and power source."),
            ("Style mix and MOQ", "Suppliers price per style, not per assorted pack. We confirm the styles, the MOQ per style and whether a mixed carton is possible."),
        ],
        "faqs": [
            ("Can I still order for this Christmas?",
             "Depends on the item and how fast the factory ships. Decoration stock is usually planned months ahead. Send the item and your deadline and we'll say whether it can make it."),
            ("Can you source LED string lights?",
             "Yes, unbranded indoor/outdoor sets. Battery or plug type, voltage for your country and existing certificates are confirmed in the quote."),
            ("Do you handle branded or licensed ornaments?",
             "No. Anything with a brand, character or licensed design is refused."),
        ],
    },
}

NAV = """<header>
  <div class="wrap">
    <nav>
      <a class="logo" href="index.html">Qianxi<span>.</span>Sourcing</a>
      <div class="navlinks">
        <a href="index.html#snapshots">1688 now</a>
        <a href="how-it-works.html">How it works</a>
        <a href="pricing.html">Pricing</a>
        <a href="index.html#compare">Compare</a>
        <a href="faq.html">FAQ</a>
      </div>
      <a class="navcta" href="index.html#start">Send an item — $9</a>
    </nav>
  </div>
</header>"""

FOOTER = """<footer>
  <div class="wrap">
    <div class="foot-grid">
      <div style="max-width:320px">
        <div class="logo" style="margin-bottom:10px">Qianxi<span>.</span>Sourcing</div>
        <p style="font-size:13.5px">An independent 1688 sourcing agent based in Fujian, China. We help overseas buyers find the exact product on 1688, verify the supplier — and understand what it really costs before they commit.</p>
      </div>
      <div>
        <h4>Site</h4>
        <a href="index.html">Home</a>
        <a href="how-it-works.html">How it works</a>
        <a href="pricing.html">Pricing</a>
        <a href="index.html#snapshots">1688 prices now</a>
        <a href="faq.html">FAQ</a>
      </div>
      <div>
        <h4>Contact</h4>
        <a href="index.html#start">Send an item — $9</a>
        <a href="#" onclick="if(window.Tawk_API)Tawk_API.maximize();return false;">Chat with us</a>
        <a href="mailto:xdcu6910@agent.qq.com">xdcu6910@agent.qq.com</a>
        <a href="https://www.fiverr.com/qianxisourcing/source-any-product-from-1688-yiwu-or-any-china-factory" target="_blank" rel="noopener">Order on Fiverr — 1688 sourcing</a>
        <a href="https://www.fiverr.com/qianxisourcing/negotiate-and-buy-second-hand-items-for-you-on-xianyu-china" target="_blank" rel="noopener">Order on Fiverr — Xianyu buying</a>
      </div>
    </div>
    <div class="legal">
      Qianxi Sourcing is not affiliated with, endorsed by, or connected to 1688.com, Alibaba Group, or Taobao. All trademarked names belong to their respective owners. We do not source counterfeit or branded goods. Quotes exclude international shipping, customs duties and import taxes; supplier prices are live and may change with quantity, material costs, or stock. Quotes are estimates based on supplier information at the time of enquiry. © 2026 Qianxi Sourcing.
      <div class="legal-links">
        <a href="privacy.html">Privacy &amp; Terms</a>
        <a href="pricing.html#refunds">Refund policy</a>
      </div>
    </div>
  </div>
</footer>
<!--Start of Tawk.to Script-->
<script type="text/javascript">
var Tawk_API=Tawk_API||{}, Tawk_LoadStart=new Date();
(function(){
var s1=document.createElement("script"),s0=document.getElementsByTagName("script")[0];
s1.async=true;
s1.src='https://embed.tawk.to/6b280dfccdec3343c4b8dbd6/1kaa7d8sl';
s1.charset='UTF-8';
s1.setAttribute('crossorigin','*');
s0.parentNode.insertBefore(s1,s0);
})();
</script>
<!--End of Tawk.to Script-->
</body>
</html>"""


def ld_json(cat, content, canonical):
    kw = content["kw"]
    bc = {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "1688 categories", "item": SITE + "/#snapshots"},
            {"@type": "ListItem", "position": 3, "name": cat["name"], "item": canonical},
        ],
    }
    svc = {
        "@type": "Service",
        "name": f"1688 {kw} sourcing and supplier verification",
        "serviceType": "1688 sourcing agent",
        "provider": {"@id": SITE + "/#business"},
        "areaServed": "Worldwide",
        "url": canonical,
        "offers": {"@type": "Offer", "price": "9", "priceCurrency": "USD", "url": SITE + "/pricing.html"},
    }
    faq = {
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in content["faqs"]
        ],
    }
    return json.dumps({"@context": "https://schema.org", "@graph": [bc, svc, faq]}, ensure_ascii=False, indent=2)


def render_page(cat, cats, content, changed_links):
    slug = cat["slug"]
    name = cat["name"]
    kw = content["kw"]
    canonical = f"{SITE}/1688-{slug}.html"
    v = cat["captured"].replace("-", "")
    title = html.escape(f"1688 {name.title()} Sourcing Agent — Verified Suppliers & Real Quotes | Qianxi Sourcing", quote=False)
    desc_plain = (f"Sourcing {kw} from 1688? We find the exact item, verify the supplier, check MOQ and lead time, "
                  f"and send a real quote within 48 hours. $9 per item, refunded if we cannot find it.")
    desc = html.escape(desc_plain, quote=False)
    price_note = "Factory price only — freight, export handling and our fee are not included. Prices change with quantity, MOQ, material and supplier."
    checks = "\n".join(
        f"""      <div class="card">
        <div class="num">{i + 1}</div>
        <h3>{esc(t)}</h3>
        <p>{esc(p)}</p>
      </div>""" for i, (t, p) in enumerate(content["checks"])
    )
    faqs = "\n".join(
        f"""    <details{" open" if i == 0 else ""}>
      <summary>{esc(q)}</summary>
      <p>{esc(a)}</p>
    </details>""" for i, (q, a) in enumerate(content["faqs"])
    )
    related = [c for c in cats if c["slug"] != slug]
    rel_links = "\n".join(
        f'        <a href="1688-{c["slug"]}.html">{esc(c["name"])}</a>' for c in related
    )
    price_note = "Factory price only — freight, export handling and our fee are not included. Prices change with quantity, MOQ, material and supplier."
    tpl = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>@@title@@</title>
<meta name="description" content="@@desc@@">
<link rel="canonical" href="@@canonical@@">
<meta name="robots" content="index,follow">
<meta name="theme-color" content="#0f172a">
<link rel="icon" href="assets/favicon.ico" sizes="48x48">
<link rel="icon" href="assets/favicon.png" type="image/png" sizes="512x512">
<link rel="apple-touch-icon" href="assets/apple-touch-icon.png">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Qianxi Sourcing">
<meta property="og:url" content="@@canonical@@">
<meta property="og:title" content="@@title@@">
<meta property="og:description" content="@@desc@@">
<meta property="og:image" content="@@SITE@@/assets/og-cover.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Qianxi Sourcing — 1688 sourcing agent. Find any product on 1688.">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="@@title@@">
<meta name="twitter:description" content="@@desc@@">
<meta name="twitter:image" content="@@SITE@@/assets/og-cover.png">
<link rel="stylesheet" href="assets/site.css">
<script type="application/ld+json">
@@ld_json(cat, content, canonical)@@
</script>
</head>
<body>
@@NAV@@
<section class="subhero">
  <div class="wrap">
    <div class="crumb" aria-label="Breadcrumb"><a href="index.html">Home</a> <span class="sep">›</span> <a href="index.html#snapshots">1688 categories</a> <span class="sep">›</span> <span>@@esc(name)@@</span></div>
    <div class="eyebrow">1688 sourcing · @@esc(name)@@</div>
    <h1>1688 @@esc(kw)@@: the exact item, a verified supplier, a real quote.</h1>
    <p>@@esc(content["intro"])@@</p>
  </div>
</section>

<section>
  <div class="wrap">
    <div class="cat-hero">
      <figure class="figure">
        <a class="snap-shot" href="assets/1688/@@slug@@.jpg" target="_blank" rel="noopener" title="Open full-size screenshot"><img src="assets/1688/@@slug@@.jpg?v=@@v@@" width="960" height="600" loading="lazy" decoding="async" alt="@@esc(cat["alt"])@@"></a>
        <figcaption>Live 1688 search result for “@@esc(cat["keyword"])@@” (@@esc(kw)@@), captured @@pretty_date(cat["captured"])@@. Click the image for full size.</figcaption>
      </figure>
      <aside class="cat-panel">
        <div class="cat-kicker">Latest 1688 snapshot · @@pretty_date(cat["captured"])@@</div>
        <div class="cat-big">¥@@esc(str(cat["price"]))@@ <small>/ @@esc(cat["unit"])@@</small></div>
        <p class="cat-panel-note">Lowest ex-factory price listed on that 1688 search page in Chinese yuan (CNY). @@price_note@@</p>
        <ul class="cat-facts">
          <li>Quote for <b>one item: $9</b>, back in 48 hours</li>
          <li><b>Refunded</b> if we can't find a match</li>
          <li>Order handling &amp; inspection: <b>5%</b> of goods value (min $20)</li>
        </ul>
        <a class="btn" href="index.html#start">Send an item — $9</a>
      </aside>
    </div>
    <p class="cmp-fine">Screenshot prices are top listings on the capture date, not offers from us — the price that counts is the quote we confirm for your exact item, quantity and packaging. Quotes exclude international freight, duties and taxes.</p>
  </div>
</section>

<section style="background:#f8fafc;border-top:1px solid #e5e7eb;border-bottom:1px solid #e5e7eb">
  <div class="wrap">
    <h2>What we check before quoting @@esc(kw)@@</h2>
    <p class="sub">Anyone can copy a number off a listing. The work is confirming the supplier, the SKU and the price at your quantity.</p>
    <div class="cols3">
@@checks@@
    </div>
    <p class="inline-cta">How the whole process runs: <a href="how-it-works.html">see the four steps and what we won't source</a>. Fees for every package: <a href="pricing.html">pricing</a>.</p>
  </div>
</section>

<section>
  <div class="wrap" style="max-width:820px">
    <h2>@@esc(name)@@ — questions buyers ask</h2>
    <p class="sub">Short answers. If yours isn't here, use the live chat in the corner.</p>
@@faqs@@
    <p class="inline-cta">More general questions — payment, timing, refunds — on the <a href="faq.html">full FAQ page</a>.</p>
  </div>
</section>

<section class="cta-band">
  <div class="wrap">
    <h2>Send one item. Get a real number back.</h2>
    <p>Screenshot, photo or link — tell us quantity and destination country. Most quotes are back within 48 hours.</p>
    <a class="btn" href="index.html#start">Send an item — $9</a>
    <a class="btn-chat" href="#" onclick="if(window.Tawk_API&&Tawk_API.maximize){Tawk_API.maximize();return false;}return true;">Chat with us</a>
  </div>
</section>

<section style="padding:40px 0 56px">
  <div class="wrap">
    <h2 style="font-size:20px;margin-bottom:14px">Other 1688 categories</h2>
    <div class="chips">
@@rel_links@@
    </div>
  </div>
</section>
@@FOOTER@@
"""
    for key, val in (
        ("@@SITE@@", SITE),
        ("@@price_note@@", price_note),
        ("@@title@@", title),
        ("@@desc@@", desc),
        ("@@esc(desc)@@", esc(desc)),
        ("@@canonical@@", canonical),
        ("@@ld_json(cat, content, canonical)@@", ld_json(cat, content, canonical)),
        ("@@NAV@@", NAV),
        ("@@FOOTER@@", FOOTER),
        ("@@esc(name)@@", esc(name)),
        ("@@esc(kw)@@", esc(kw)),
        ('@@esc(content["intro"])@@', esc(content["intro"])),
        ("@@slug@@", slug),
        ("@@v@@", v),
        ('@@esc(cat["keyword"])@@', esc(cat["keyword"])),
        ('@@pretty_date(cat["captured"])@@', pretty_date(cat["captured"])),
        ('@@esc(str(cat["price"]))@@', esc(str(cat["price"]))),
        ('@@esc(cat["unit"])@@', esc(cat["unit"])),
        ('@@esc(cat["alt"])@@', esc(cat["alt"])),
        ("@@checks@@", checks),
        ("@@faqs@@", faqs),
        ("@@rel_links@@", rel_links),
    ):
        tpl = tpl.replace(key, str(val))
    return tpl


def render_chips(cats):
    links = "\n".join(
        f'      <a href="1688-{c["slug"]}.html">{esc(c["name"])}</a>' for c in cats
    )
    return (
        '      <div class="cat-links">\n'
        '        <span>Category sourcing pages:</span>\n'
        f"{links}\n"
        '      </div>'
    )


def update_index(cats):
    s = INDEX.read_text(encoding="utf-8")
    a = s.index("<!-- CATLINKS:START -->") + len("<!-- CATLINKS:START -->")
    b = s.index("<!-- CATLINKS:END -->")
    new = "\n" + render_chips(cats) + "\n"
    out = s[:a] + new + s[b:]
    if out != s:
        INDEX.write_text(out, encoding="utf-8")
        return True
    return False


def build():
    state = json.loads(STATE.read_text(encoding="utf-8"))
    cats = state["categories"]
    changed = []
    for cat in cats:
        content = CONTENT.get(cat["slug"])
        if not content:
            raise SystemExit(f"no content for category {cat['slug']}")
        page = REPO / f"1688-{cat['slug']}.html"
        html_text = render_page(cat, cats, content, changed)
        old = page.read_text(encoding="utf-8") if page.exists() else ""
        if html_text != old:
            page.write_text(html_text, encoding="utf-8")
            changed.append(page.name)
    idx_changed = update_index(cats)
    return changed, idx_changed


def main():
    changed, idx_changed = build()
    print("category pages updated:", ", ".join(changed) if changed else "none")
    print("index chips updated:", idx_changed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
