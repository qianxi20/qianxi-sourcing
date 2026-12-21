import re
import html
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "resp.html"
if not os.path.exists(path):
    print("no response file")
    sys.exit(0)
s = open(path, encoding="utf-8", errors="ignore").read()
s = re.sub(r"<(script|style)[\s\S]*?</\1>", "", s)
t = html.unescape(re.sub(r"<[^>]+>", " ", s))
print(" ".join(t.split())[:500])
