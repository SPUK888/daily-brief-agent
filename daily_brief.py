#!/usr/bin/env python3
"""
Daily Brief Agent

Mission: seek long-term, TRUE knowledge on your chosen topics:
  (1) the AI-agent economy  - are agents actually transacting/trading/doing
      commerce, and how; separate real documented action from hype/theatre
  (2) gold & silver         - macro moves AND the silver-as-industrial/
      AI-hardware-input angle
  (3) crypto                - only substantive/institutional signal, ignore pumps
  (4) emerging tech that will move wealth

007 OBSERVES AND REPORTS ONLY. It never trades, spends, or moves money.

v1 runs end-to-end on ONE machine (your laptop):
    fetch feeds -> dedupe (sqlite) -> summarise with LOCAL Ollama -> deliver
Later: move the fetch+dedupe 'collector' onto the VPS (cron) for 24/7, and keep
the Ollama 'brain' + delivery on the laptop (uses your GPU, keeps Ollama private).

No third-party packages. Standard library only.
"""
import os, sys, json, sqlite3, re, html, subprocess, urllib.request, urllib.parse
from datetime import datetime, timezone
import xml.etree.ElementTree as ET

# make emoji/unicode printing safe on the Windows console
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# ----------------------------- CONFIG ---------------------------------
OLLAMA_URL   = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "qwen2.5-coder:14b"
HERE         = os.path.dirname(os.path.abspath(__file__))
DB_PATH      = os.path.join(HERE, "agent_007.db")
MAX_TO_BRAIN = 40                                   # cap items sent to the LLM per run
# Set this env var to your n8n webhook URL to auto-post the brief to Telegram:
N8N_WEBHOOK  = os.environ.get("BART_N8N_WEBHOOK", "")

def gnews(q):
    return ("https://news.google.com/rss/search?q="
            + urllib.parse.quote(q) + "&hl=en-US&gl=US&ceid=US:en")

# 007's sources — targeted to the beat. Google News RSS lets us aim precisely.
SOURCES = {
    "AI agent economy":        gnews('"AI agents" (economy OR trading OR autonomous OR commerce OR payments)'),
    "Agent networks/Moltbook": gnews('Moltbook OR "AI agent" (network OR marketplace)'),
    "Silver x tech":           gnews('silver (demand OR shortage OR solar OR chips OR "artificial intelligence" OR electronics)'),
    "Gold macro":              gnews('gold price (central bank OR reserves OR record OR de-dollarization)'),
    "Crypto (signal)":         gnews('crypto (institutional OR regulation OR ETF OR stablecoin)'),
    "Tech frontier (HN)":      "https://hnrss.org/frontpage?points=150",
}
# ----------------------------------------------------------------------

def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": "agent-007-intel/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

def strip_html(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()

def parse_feed(raw):
    """Minimal RSS 2.0 + Atom parser -> [{title, link, summary, published}]."""
    out = []
    try:
        root = ET.fromstring(raw)
    except Exception:
        return out
    ns = {"a": "http://www.w3.org/2005/Atom"}
    items = root.findall(".//item")
    if items:                                        # RSS 2.0
        for it in items:
            out.append({
                "title":     strip_html(it.findtext("title")),
                "link":      (it.findtext("link") or "").strip(),
                "summary":   strip_html(it.findtext("description"))[:400],
                "published": (it.findtext("pubDate") or "").strip(),
            })
    else:                                            # Atom
        for it in root.findall(".//a:entry", ns):
            le = it.find("a:link", ns)
            out.append({
                "title":     strip_html(it.findtext("a:title", default="", namespaces=ns)),
                "link":      (le.get("href", "") if le is not None else ""),
                "summary":   strip_html(it.findtext("a:summary", default="", namespaces=ns))[:400],
                "published": (it.findtext("a:updated", default="", namespaces=ns) or "").strip(),
            })
    return out

def db():
    c = sqlite3.connect(DB_PATH)
    c.execute("create table if not exists seen("
              "link text primary key, title text, source text, first_seen text)")
    return c

def collect():
    """Fetch every source, keep only items we've never seen before."""
    c, new = db(), []
    for source, url in SOURCES.items():
        try:
            feed = parse_feed(fetch(url))
        except Exception as e:
            print(f"[warn] {source}: {e}", file=sys.stderr); continue
        for it in feed:
            if not it["link"] or not it["title"]:
                continue
            if c.execute("select 1 from seen where link=?", (it["link"],)).fetchone():
                continue
            c.execute("insert or ignore into seen(link,title,source,first_seen) values(?,?,?,?)",
                      (it["link"], it["title"], source, datetime.now(timezone.utc).isoformat()))
            it["source"] = source
            new.append(it)
    c.commit(); c.close()
    return new

def balance(items):
    """Round-robin across sources so every beat (AI, gold, silver, crypto) gets a slot."""
    from collections import OrderedDict
    by = OrderedDict()
    for it in items:
        by.setdefault(it["source"], []).append(it)
    out = []
    while len(out) < MAX_TO_BRAIN and any(by.values()):
        for src in list(by.keys()):
            if by[src]:
                out.append(by[src].pop(0))
                if len(out) >= MAX_TO_BRAIN:
                    break
    return out

def brain(items):
    """Ask the LOCAL Ollama model to act as 007 and write the brief."""
    material = "\n".join(
        f"{i}. [{it['source']}] {it['title']} - {it['summary'][:200]}"
        for i, it in enumerate(items[:MAX_TO_BRAIN], 1)
    )
    prompt = f"""You are 007, an intelligence officer who reads the day's news and reports ONLY what matters for long-term WEALTH and EMERGING-TECH knowledge. Your beat:
(1) the AI-agent economy - are agents actually transacting/trading/doing commerce, and how; separate real documented action from hype/theatre;
(2) gold & silver - macro moves AND the silver-as-industrial/AI-hardware-input angle;
(3) crypto - only substantive/institutional signal, ignore pumps;
(4) emerging tech that will move wealth.

From the RAW HEADLINES below, pick the 5-8 MOST important, TRUE, long-term-relevant items. Ignore clickbait, price-pump noise and fluff. For each, write ONE tight line: the fact + why it matters long-term. If an item is likely hype, say so plainly. Then finish with "007's read": two sentences - the single most important undercurrent, and one thing to watch.

RAW HEADLINES:
{material}

Write the brief in exactly this format:
🕶️ 007 INTEL BRIEF - {datetime.now().strftime('%a %d %b %Y')}
- <fact + why it matters long-term>
- <...>
🎯 007's read: <two sentences>"""
    payload = {"model": OLLAMA_MODEL, "prompt": prompt, "stream": False,
               "options": {"temperature": 0.4, "num_predict": 900}}
    req = urllib.request.Request(OLLAMA_URL, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)["response"].strip()

def deliver(brief):
    print("\n" + "=" * 64 + "\n" + brief + "\n" + "=" * 64)
    out = os.path.join(HERE, "last_brief.txt")
    open(out, "w", encoding="utf-8").write(brief)
    print(f"[saved] {out}")
    # Preferred: direct Telegram (free, permanent, NO n8n dependency).
    tok, chat = os.environ.get("TG_BOT_TOKEN"), os.environ.get("TG_CHAT_ID")
    if tok and chat:
        try:
            url = f"https://api.telegram.org/bot{tok}/sendMessage"
            data = urllib.parse.urlencode({"chat_id": chat, "text": brief[:4000],
                                           "disable_web_page_preview": "true"}).encode()
            urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=30)
            print("[delivered] direct to Telegram (no n8n needed)"); return
        except Exception as e:
            print(f"[warn] direct Telegram failed: {e}", file=sys.stderr)
    # Fallback: n8n webhook (fine while the trial lasts).
    if N8N_WEBHOOK:
        try:
            req = urllib.request.Request(
                N8N_WEBHOOK, data=json.dumps({"text": brief}).encode(),
                headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=30)
            print("[delivered] posted to n8n webhook -> Telegram")
        except Exception as e:
            print(f"[warn] n8n delivery failed: {e}", file=sys.stderr)
    else:
        print("[note] No delivery set - brief saved locally only. Set TG_BOT_TOKEN + "
              "TG_CHAT_ID (direct, permanent) or BART_N8N_WEBHOOK (n8n).")

def make_voice(text, out, voice="en-GB-RyanNeural"):
    """Turn the brief into speech with edge-tts (free, no key, British 007 voice)."""
    clean = re.sub(r"[^\x00-\x7F]+", " ", text)            # drop emoji / non-ascii
    clean = re.sub(r"[•\-\*#>`_=]+", " ", clean)      # drop markdown markers
    clean = re.sub(r"\s+", " ", clean).strip()[:2800]
    if not clean:
        raise ValueError("nothing to speak")
    subprocess.run([sys.executable, "-m", "edge_tts", "--voice", voice,
                    "--text", clean, "--write-media", out],
                   check=True, timeout=150,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def send_voice(out):
    tok, chat = os.environ.get("TG_BOT_TOKEN"), os.environ.get("TG_CHAT_ID")
    if not (tok and chat):
        print("[voice] no TG env - audio saved locally only"); return
    import requests
    with open(out, "rb") as f:
        requests.post(f"https://api.telegram.org/bot{tok}/sendAudio",
                      data={"chat_id": chat, "title": "007 Intel Brief"},
                      files={"audio": f}, timeout=120)

if __name__ == "__main__":
    print(f"007 waking up... {len(SOURCES)} sources on the beat")
    new = collect()
    print(f"[collect] {len(new)} new item(s)")
    if not new:
        print("Nothing new. 007 stands down."); sys.exit(0)
    new = balance(new)
    brief = brain(new)
    if brief:
        deliver(brief)
        try:
            vp = os.path.join(HERE, "brief.mp3")
            make_voice(brief, vp); send_voice(vp)
            print("[voice] 007 spoke the brief")
        except Exception as e:
            print("[voice] skipped:", e, file=sys.stderr)
