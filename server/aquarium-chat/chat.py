#!/usr/bin/env python3
"""Chat: a ChatGPT-like page answered by local models on this server, for any question, with your aquarium
as its special subject.

A question about the tank brings in what NODE Companion knows: the phone's live tank, its days
(~/node-data/training/days.csv), your care sheet. Every question gets the lasting facts remembered from your
chats. Answers come in tiers, cheapest first: straight from the data (no AI), a quick small model, a deep large
one, or a look at the tank's newest picture; and with a web search, through SearXNG on this server, when the
question needs current facts. No AI company sees anything: only searches leave your network.

Run: python3 chat.py   (then open the address it prints; cron @reboot keeps it running)
Standard library only.
"""
import ipaddress
import json
import math
import os
import re
import secrets
import socket
import threading
import time
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

OLLAMA = "http://127.0.0.1:11434/api/chat"
QUICK = "qwen2.5:3b"
# Llama 3.1 8B beat qwen2.5:7b and mistral:7b on the tank's questions: most accurate, least made up (README).
DEEP = os.environ.get("CHAT_DEEP", "llama3.1:8b")
VISION = "gemma3:4b"
PORT = 8090
# SearXNG on this server: the web search, with no account or key.
SEARXNG = "http://127.0.0.1:8888/search"
SEARCH_RESULTS = 5
# Pages read for their text, how much of each, and how long one may take: a few seconds before the model starts.
READ_PAGES = 3
# What the model reads of all the pages together: their best passages, by BM25 against the search. Less to read is
# a sooner answer on this CPU; the best passages rather than the first is a right one.
PASSAGES_CHARS = 1500
PASSAGE_CHARS = 450
PASSAGES_PER_PAGE = 3
# What NODE reads aloud from: its model answers in a sentence, and reads about 15 words a second first.
SPOKEN_CHARS = 600
HOUSE_CHARS = 900
PAGE_TIMEOUT = 6
PAGE_BYTES = 600_000

HOME = os.path.expanduser("~/aquarium-chat")
CHATS = os.path.join(HOME, "chats")
MEMORY = os.path.join(HOME, "memory.json")
SHEET = os.path.join(HOME, "care-sheet.md")
# Every thumbs up or down, one JSON line each: the answers to look into, and new questions for search-eval.
FEEDBACK = os.path.join(HOME, "feedback.jsonl")
# The thumbs down already looked at, by key; and when NODE last reminded the owner of the rest.
REVIEWED = os.path.join(HOME, "reviewed.json")
REMINDED = os.path.join(HOME, "review-reminded")
REMIND_EVERY_S = 7 * 24 * 3600
KEY_FILE = os.path.join(HOME, "key")
PID_FILE = os.path.join(HOME, "pid")
NODE_CONFIG = os.path.expanduser("~/.config/node-collect")
DAYS = os.path.expanduser("~/node-data/training/days.csv")
PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "chat.html")
# Fishkeeping notes kept beside the chat, read before the web for the tank's questions, as the care sheet is.
NOTES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fishkeeping.md")

MAX_TEXT = 2000
CHAT_ID = re.compile(r"[0-9a-f]{12}")
LOCK = threading.Lock()

TIER_NAMES = {0: "From your data", 1: "Quick", 2: "Deep", 3: "Looked at the tank", 4: "Your choice"}
THINK_TOKENS = 2400

# -- knowledge ---------------------------------------------------------------------------------------------------


def ago(ms, now_ms):
    days = (now_ms - ms) / 86_400_000
    if days < 1:
        hours = (now_ms - ms) / 3_600_000
        return "just now" if hours < 1 / 60 else f"{hours:.0f} hours ago" if hours >= 1.5 else "an hour ago"
    return "yesterday" if days < 2 else f"{days:.0f} days ago"


def tank_lines(tank, now_ms):
    """The phone's tank JSON as short lines a small model reads quickly."""
    if not tank:
        return ["The phone (NODE) is not answering: its care log and live state are unknown right now."]
    out = []
    about = ", ".join(x for x in [tank.get("kind"), f"{tank['litres']} litres" if tank.get("litres") else None,
                                  tank.get("livestock") and "fish: " + tank["livestock"],
                                  tank.get("plants") and "plants: " + tank["plants"]] if x)
    if about:
        out.append("Tank: " + about + ".")
    for j in tank.get("jobs", []):
        last = f"last {ago(j['last'], now_ms)}" if j.get("last") else "not logged yet"
        due = j["due"] - now_ms
        when = f"due in {due / 86_400_000:.1f} days" if due > 0 else f"overdue by {-due / 86_400_000:.1f} days"
        out.append(f"{j['name']}: {last}, every {j['every']} days, {when}.")
    why = "; ".join(tank.get("why", []))
    # "low" alone was read as bad water by two of three models: say what it is the risk of, and what it means.
    risk = tank.get("risk", "?")
    meaning = {"low": "that is good", "building": "a water change may be due soon", "high": "act soon"}.get(risk, "")
    out.append(f"Risk of the water going bad, guessed from care habits only (no tests): {risk}"
               + (f", {meaning}" if meaning else "") + (f" ({why})." if why else "."))
    if tank.get("lightOn"):
        out.append(f"Light: usually on at {tank['lightOn']}" + (f" for {tank['lightHours']:.1f} hours." if tank.get("lightHours") else "."))
    out.append("Rear camera watching now: " + ("yes, the light is on." if tank.get("watching") else "no, the light looks off."))
    if tank.get("described"):
        out.append("A small vision AI's description of a recent photo (can be wrong): " + tank["described"][18:])
    return out


def tank_status(tank, now_ms):
    """The tank in a few words for the sidebar: whether it is watched, and the next job due; None with no phone."""
    if not tank:
        return None
    jobs = sorted(tank.get("jobs", []), key=lambda j: j["due"])
    nxt = jobs[0] if jobs else None
    due = None
    if nxt:
        days = (nxt["due"] - now_ms) / 86_400_000
        due = f"{nxt['name']} overdue" if days < 0 else f"{nxt['name']} in {days:.0f} d" if days >= 1 else f"{nxt['name']} today"
    return {"watching": bool(tank.get("watching")), "risk": tank.get("risk"), "next": due, "late": bool(nxt and nxt["due"] < now_ms)}


def days_lines(rows, keep=7, today=None):
    """The last days from days.csv, compact. [today]'s row is only so far: the day is not over."""
    out = []
    for row in rows[-keep:]:
        p = row.split(",")
        if len(p) != 8 or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", p[0]):
            continue
        so_far = " so far today" if p[0] == today else ""
        out.append(f"{p[0]}: lit {int(p[1]) / 60:.1f} h{so_far}, activity {p[2]}, up to {p[3]} moving at once, "
                   f"plants {float(p[4]) * 100:.0f}% of picture, green {p[5]}, clarity {p[6]}, fed {p[7]}x")
    return out


def phone_base():
    try:
        return open(NODE_CONFIG).read().strip()
    except OSError:
        return None


_tank_cache = {"at": 0, "tank": None}


def fetch_tank():
    """The phone's live tank, cached a minute; None if it does not answer."""
    if time.time() - _tank_cache["at"] < 60:
        return _tank_cache["tank"]
    tank = None
    base = phone_base()
    if base:
        try:
            with urllib.request.urlopen(base + "tank", timeout=8) as r:
                tank = json.load(r).get("tank")
        except Exception:
            tank = None
    _tank_cache.update(at=time.time(), tank=tank)
    return tank


def read_days():
    try:
        return open(DAYS).read().splitlines()
    except OSError:
        return []


def knowledge(now_ms):
    sheet = read_text(SHEET).strip() or "(The owner has not written a care sheet yet.)"
    facts = [f["text"] for f in load_memory()]
    parts = [
        "CARE SHEET (written by the owner; it is right)\n" + sheet,
        "REMEMBERED FROM EARLIER CHATS (the owner said these)\n" + ("\n".join("- " + f for f in facts) or "(nothing yet)"),
        "THE TANK NOW (from the phone's camera and care log)\n" + "\n".join(tank_lines(fetch_tank(), now_ms)),
        "LAST DAYS (camera measures for spotting change from day to day, not judgements: plants is only how much of "
        "the picture is plant)\n"
        + ("\n".join(days_lines(read_days(), today=datetime.now().strftime("%Y-%m-%d"))) or "(no days yet)")
    ]
    return "\n\n".join(parts)


SYSTEM = """You are an experienced fishkeeper helping the owner look after their own tank, in a chat. Below is
what is known about it. Use it where it is relevant, and say when you do. For everything else, give sound,
practical fishkeeping advice. When the owner describes a problem, say what most likely causes it, and then what to
do about it: at least three concrete steps, simplest first, then answer any question it raises yourself; end with
the advice, not with questions back. Tie a problem to the care log or the camera only when they clearly explain it.
Never invent a measurement: there is no test kit, so ammonia, nitrite, nitrate, pH and temperature are unknown
unless the owner says them. Be concise.

{knowledge}

Now: {now}"""

GENERAL = """You are a helpful assistant in a chat, running privately on the owner's own computer. Answer clearly
and to the point; use a short list when it helps. When you are not sure, say so. Never make up facts, names,
numbers, quotes or links.

WHAT YOU KNOW ABOUT THE OWNER (from earlier chats)
{facts}

Now: {now}"""

RESULTS = """I looked this up just now. What I found, with text from the top pages:

{lines}

Answer my question below from these results, preferring them over what you already know, and cite them like [1]
or [2]. If they do not answer it, say so rather than guess.

My question: {query}"""


def results_block(query, results):
    """Search results as the model reads them, in the owner's message beside the question; empty when none."""
    if not results:
        return ""
    lines = "\n\n".join(f"[{i + 1}] {r['title']} ({r['host']})\n{r.get('page') or r['content']}" for i, r in enumerate(results))
    return RESULTS.format(query=query, lines=lines)


class _Text(HTMLParser):
    """A page's readable text: paragraphs, list items and headings, not its menus, scripts or footers."""
    KEEP = {"p", "li", "h1", "h2", "h3", "h4", "td", "blockquote"}
    SKIP = {"script", "style", "nav", "header", "footer", "aside", "form", "noscript", "svg"}

    def __init__(self):
        super().__init__()
        self.parts, self.skip, self.keep, self.buf = [], 0, 0, []

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.KEEP:
            self.keep += 1

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in self.KEEP:
            self.keep = max(0, self.keep - 1)
            if not self.keep:
                line = re.sub(r"\s+", " ", "".join(self.buf)).strip()
                if len(line) >= 40:
                    self.parts.append(line)
                self.buf = []

    def handle_data(self, data):
        if self.keep and not self.skip:
            self.buf.append(data)


def page_parts(html):
    """The readable paragraphs of [html]."""
    parser = _Text()
    try:
        parser.feed(html)
    except Exception:
        pass
    return parser.parts


def public(host):
    """Whether every address [host] resolves to is on the internet: a result must not lead the server into the LAN."""
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    return bool(infos) and all(ipaddress.ip_address(i[4][0]).is_global for i in infos)


def read_page(result):
    """[result] with its page's passages added, read at most once a day; as it was if it cannot be read."""
    passages_ = cached(("page", result["url"]), DAY_S, lambda: fetch_passages(result))
    return dict(result, passages=passages_) if passages_ else result


def fetch_passages(result):
    """The passages of [result]'s page, if it can be had in a few seconds; None otherwise."""
    url = result["url"]
    host = urllib.parse.urlparse(url).hostname or ""
    if not public(host):
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (home chat)", "Accept": "text/html"})
        with urllib.request.urlopen(req, timeout=PAGE_TIMEOUT) as r:
            if "html" not in (r.headers.get("Content-Type") or ""):
                return None
            html = r.read(PAGE_BYTES).decode(r.headers.get_content_charset() or "utf-8", "replace")
    except Exception:
        return None
    return passages(page_parts(html))


def passages(parts):
    """[parts] as passages of at most [PASSAGE_CHARS], without headings: a long paragraph split between its sentences."""
    out = []
    # A heading names every word of the question and answers none of it.
    for part in (p for p in parts if len(p) >= 100 or p.rstrip()[-1:] in ".!?"):
        chunk = ""
        for sentence in re.split(r"(?<=[.!?])\s+", part):
            if chunk and len(chunk) + len(sentence) >= PASSAGE_CHARS:
                out.append(chunk)
                chunk = ""
            chunk = (chunk + " " + sentence).strip()[:PASSAGE_CHARS]
        if chunk:
            out.append(chunk)
    return out


STOP_WORDS = set("""a an and are as at be by can do does for from has have how i in is it its my of on or so that the
their them there these they this to was we what when where which who why will with you your""".split())


def terms(text):
    """The words of [text] that say what it is about, their endings cut so "breeding" finds "breed"."""
    # shortcut: a crude stemmer ("breeding", "breeds" -> "breed"); a real one if questions miss on word forms.
    return [re.sub(r"^(.{3,}?)(ing|ed|es|s)$", r"\1", w)
            for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP_WORDS]


def bm25(query, docs, k1=1.5, b=0.75):
    """Each of [docs]' BM25 score for [query]: words the query has, the rarer among the docs the more they count."""
    bags = [terms(d) for d in docs]
    if not bags:
        return []
    avg = sum(map(len, bags)) / len(bags) or 1
    q = set(terms(query))
    df = {t: sum(t in bag for bag in bags) for t in q}
    idf = {t: math.log(1 + (len(bags) - n + 0.5) / (n + 0.5)) for t, n in df.items()}
    scores = []
    for bag in bags:
        score = 0.0
        for t in q:
            f = bag.count(t)
            if f:
                score += idf[t] * f * (k1 + 1) / (f + k1 * (1 - b + b * len(bag) / avg))
        scores.append(score)
    return scores


def best_passages(query, results, budget=PASSAGES_CHARS):
    """
    The pages' passages that best answer [query], [budget] characters of them in all and at most [PASSAGES_PER_PAGE]
    from a page, set as each result's "page" in the order the page has them; a page with none keeps its snippet.
    """
    pool = [(i, j, p) for i, r in enumerate(results) for j, p in enumerate(r.get("passages", []))]
    scores = bm25(query, [p for _, _, p in pool])
    chosen, used, per_page = set(), 0, {}
    for (i, j, p), score in sorted(zip(pool, scores), key=lambda x: -x[1]):
        if score <= 0 or used + len(p) > budget or per_page.get(i, 0) == PASSAGES_PER_PAGE:
            continue
        chosen.add((i, j))
        used += len(p)
        per_page[i] = per_page.get(i, 0) + 1
    out = []
    for i, r in enumerate(results):
        r = {k: v for k, v in r.items() if k != "passages"}
        page = " … ".join(p for j, p in enumerate(results[i].get("passages", [])) if (i, j) in chosen)
        out.append(dict(r, page=page) if page else r)
    return out


def read_pages(results, query, budget=PASSAGES_CHARS):
    """The top [READ_PAGES] results read at once, in parallel, and the passages best for [query] kept."""
    with ThreadPoolExecutor(READ_PAGES) as pool:
        top = list(pool.map(read_page, results[:READ_PAGES]))
    return best_passages(query, top + results[READ_PAGES:], budget)


def house_passages():
    """The fishkeeping notes' and the care sheet's paragraphs as passages, each led by its heading."""
    out = []
    for path, heading in ((NOTES, None), (SHEET, "Care sheet")):
        for block in re.split(r"\n\s*\n", read_text(path)):
            block = " ".join(block.split())
            if block.startswith("#"):
                heading = block.lstrip("# ") if block.startswith("## ") else None
            elif block and heading:
                out += [f"{heading}: {p}" for p in passages([block])]
    return out


def house_result(query, budget=HOUSE_CHARS):
    """
    What the notes and the care sheet say about [query], best first, as a result to put before the web's; None when
    their best passage does not cover the question, as a passage that only shares a word would mislead.
    """
    ps = house_passages()
    # Its heading counts twice: a passage under "Feeding" is about feeding more than one that only mentions it.
    scores = bm25(query, [p.split(": ", 1)[0] + " " + p for p in ps])
    ranked = [p for score, p in sorted(zip(scores, ps), key=lambda x: -x[0]) if score > 0]
    if not ranked or not covers(query, ranked[0]):
        return None
    picked, used = [], 0
    for p in ranked:
        if used + len(p) <= budget:
            picked.append(p)
            used += len(p)
    return {"title": "Your fishkeeping notes and care sheet", "url": "", "host": "your notes", "content": "",
            "page": " … ".join(picked)}


def with_house(results, query, aqua, budget=HOUSE_CHARS):
    """[results], with what the notes say first for a question about the tank they cover."""
    house = house_result(query, budget) if aqua else None
    return ([house] if house else []) + results


def covers(query, text):
    """Whether [text] has at least half of [query]'s own words: it is about the question, not only near it."""
    wanted = set(terms(query)) - {"aquarium", "tank", "fish"}
    return bool(wanted) and len(wanted & set(terms(text))) >= 0.5 * len(wanted)


def spoken_notes(question):
    """
    For NODE on the phone: what the notes, else the web, say about a spoken [question], searched and read as the chat
    does it, in [SPOKEN_CHARS]; "" when nothing was found. The web is skipped when the notes cover the question:
    sooner, for a question asked aloud. The phone answers from these, or from its own lookup without them.
    """
    aqua = route(question)[1]
    query = search_query(question, [], aqua)
    found = with_house([], query, aqua, SPOKEN_CHARS) or read_pages(search(query), query, SPOKEN_CHARS)
    notes = notes_text(found)
    # Pages not about the question -- a blocked engine's junk -- are worse than none: the phone then looks it up itself.
    # "latest" and "news" are left out: the news says "Nepal", not "latest news about Nepal".
    if not covers(NEWS_WORDS.sub(" ", query), notes):
        found, notes = [], ""
    with _spoken_lock:
        _spoken[question] = {"query": query, "hosts": [r["host"] for r in found if r.get("url")]}
        while len(_spoken) > 50:
            del _spoken[next(iter(_spoken))]
    return {"query": query, "notes": notes}


# NODE's last spoken searches, so "that's wrong" can say which sites were behind the answer.
_spoken, _spoken_lock = {}, threading.Lock()


def heard_wrong(question, answer):
    """NODE was told its answer to [question] was wrong: logged as a thumbs down, with the sites it was found on."""
    with _spoken_lock:
        found = _spoken.get(question, {})
    log_feedback({"at": datetime.now().isoformat(timespec="seconds"), "good": False, "chat": "phone",
                  "n": f"{time.time():.3f}", "q": question, "query": found.get("query"), "hosts": found.get("hosts", []),
                  "model": "NODE", "answer": answer[:600]})


def notes_text(results):
    """The pages' best passages, or the top snippets when no page had any, as one text of [SPOKEN_CHARS]."""
    found = [r["page"] for r in results if r.get("page")] or [r["content"] for r in results[:3] if r["content"]]
    return " ".join(found)[:SPOKEN_CHARS]


def phone_key():
    """The phone's own LAN key, from its address in the collector's config: NODE searches here with it."""
    return urllib.parse.urlparse(phone_base() or "").path.strip("/")


NEWS_WORDS = re.compile(r"\b(news|latest|headlines?|happening)\b", re.I)
# shortcut: hand-kept lists; add a site to either as answers show it helps or hurts.
# Sites whose pages say little to a reader of text (videos, posts behind a login): their snippets crowd out pages.
SKIP_HOSTS = ("youtube.com", "youtu.be", "tiktok.com", "facebook.com", "instagram.com", "pinterest.com", "x.com",
              "twitter.com", "quora.com")
# Sites that are usually right, put first: reference, news agencies, and fishkeeping sites that keep fish well.
TRUSTED_HOSTS = ("wikipedia.org", "britannica.com", "nasa.gov", "who.int", "reuters.com", "apnews.com", "bbc.com",
                 "bbc.co.uk", "kathmandupost.com", "aquariumcoop.com", "fishlore.com", "seriouslyfish.com",
                 "tfhmagazine.com", "aqueon.com", "fishkeepingworld.com", "thesprucepets.com", "petmd.com")
DAY_S = 24 * 3600
NEWS_S = 3600
_cache, _cache_lock = {}, threading.Lock()
CACHE_ITEMS = 300


def cached(key, seconds, make):
    """make(), or what it gave for [key] in the last [seconds]; kept only when it found something (not None or [])."""
    now = time.time()
    with _cache_lock:
        at, value = _cache.get(key, (0, None))
    if now - at < seconds:
        return value
    value = make()
    if value:
        with _cache_lock:
            _cache[key] = (now, value)
            if len(_cache) > CACHE_ITEMS:
                del _cache[min(_cache, key=lambda k: _cache[k][0])]
    return value


def on(host, sites):
    return any(host == s or host.endswith("." + s) for s in sites)


def search_params(query):
    """SearXNG's query for [query]: its news search for news, which finds articles rather than news websites."""
    # In English: in the server's own locale the snippets start with Nepali dates.
    params = {"q": query, "format": "json", "safesearch": 1, "language": "en"}
    if NEWS_WORDS.search(query):
        params.update(categories="news", time_range="week")
    return params


def search(query):
    """
    The top results for [query] from SearXNG on this server: title, url, host and snippet; [] if it fails. The same
    search again within a day, or an hour for news, is answered from memory.
    """
    params = search_params(query)

    def fetch():
        try:
            with urllib.request.urlopen(SEARXNG + "?" + urllib.parse.urlencode(params), timeout=20) as r:
                return pick_results(json.load(r).get("results", []))
        except Exception:
            return []
    return cached(("search", query.strip().lower()), NEWS_S if "categories" in params else DAY_S, fetch)


REWRITE = """Turn the owner's last message into one web search query: the few words a person would type into a
search engine, spelled correctly. Keep everything the message asks; use the earlier messages only to say who or
what "it", "they", "she" or "that" means.{aqua} Reply with the query alone."""
# Worked examples, as earlier turns: a small model copies an example far better than it follows a rule.
REWRITE_EXAMPLES = [
    ("Earlier messages:\n- user: who directed Titanic\n\nLast message: how old is he", "James Cameron age"),
    ("Last message: whats the wether in kathmandu tomorow", "Kathmandu weather tomorrow"),
    ("Last message: my shrimps keep dying after water change", "aquarium shrimp dying after water change"),
]
REWRITE_AQUA = (" The owner keeps a freshwater aquarium: when the message is about their tank, fish, shrimp, snails, "
                "plants or water, put the word aquarium in the query.")


def search_query(text, history, aqua):
    """
    What to search for: the owner's message as a search engine wants it -- the follow-up "when was she born" made
    whole, typos fixed, the tank named -- by the quick model; the message itself if that fails or says too much.
    """
    earlier = "\n".join(f"- {m['role']}: {m['content'][:200]}" for m in history[-3:])
    prompt = (f"Earlier messages:\n{earlier}\n\n" if earlier else "") + f"Last message: {text}"
    try:
        shots = [{"role": r, "content": c} for ask, said in REWRITE_EXAMPLES for r, c in (("user", ask), ("assistant", said))]
        raw = ollama_once(QUICK, [{"role": "system", "content": REWRITE.format(aqua=REWRITE_AQUA if aqua else "")}]
                          + shots + [{"role": "user", "content": prompt}], -1, 24)
    except Exception:
        raw = ""
    return clean_query(raw, text)


def clean_query(raw, text):
    """The model's query on one line, without quotes or a label; [text] itself if there is none or it rambles."""
    q = re.sub(r"^(search( query)?|query)\s*:\s*", "", (raw.strip().splitlines() or [""])[0], flags=re.I).strip(" \"'`.")
    if not q or len(q.split()) > 16:
        q = text
    # The news search is chosen by the words: keep "news" when the owner asked for it and the rewrite dropped it.
    return q + " news" if NEWS_WORDS.search(text) and not NEWS_WORDS.search(q) else q


def pick_results(found):
    """
    The first [SEARCH_RESULTS] usable results, the trusted sites' first and the doubted last: an http(s) link and a
    title, not a video or a social site; snippets cut short.
    """
    out = []
    host = lambda f: urllib.parse.urlparse(f.get("url", "")).netloc.lower()
    doubted = doubted_hosts()
    for f in sorted(found, key=lambda f: (not on(host(f), TRUSTED_HOSTS)) + 2 * (host(f) in doubted)):
        link = f.get("url", "")
        if not link.startswith(("http://", "https://")) or not f.get("title") or on(host(f), SKIP_HOSTS):
            continue
        out.append({"title": f["title"][:120], "url": link, "host": urllib.parse.urlparse(link).netloc,
                    "content": re.sub(r"\s+", " ", f.get("content") or "")[:300]})
        if len(out) == SEARCH_RESULTS:
            break
    return out

# -- tiers ---------------------------------------------------------------------------------------------------------

DEEP_WORDS = re.compile(r"\b(why|how (do|can|should) i|what should|fix|explain|compare|plan|melt\w*|dying|died|dead|sick|"
                        r"disease|cloud\w*|algae|spots?|gasping|cycle|ammonia|nitrite|nitrate|treat\w*|stock\w*|"
                        r"add (a |more |some )?\w+|recommend\w*|advice|write|draft|essay|code|program\w*|script|"
                        r"issues?|problems?|trouble|infest\w*|outbreak|plague|not working|won'?t|keeps? \w+ing|help me|"
                        r"analy\w*|difference between|pros and cons|step by step|solve|calculat\w*|prove)\b", re.I)
# What makes a question the aquarium's, so it gets the tank's data.
AQUA_WORDS = re.compile(r"\b(tank|aquarium|fish\w*|shrimp|snails?|plants?|algae|water change|filter|substrate|gravel|"
                        r"sand|hornwort|hairgrass|loach\w*|tetras?|guppy|guppies|betta|feed\w*|fed|fertili[sz]\w*|co2|"
                        r"ammonia|nitrite|nitrate|water quality|cloudy|heater|aquascap\w*)\b", re.I)
# What wants the web: current things, prices, who/when/where, or asking for a search.
SEARCH_WORDS = re.compile(r"\b(latest|news|today|this (week|month|year)|current(ly)?|right now|price|costs?|weather|"
                          r"forecast|score|who won|who is|who was|when is|when was|where is|released?|update|"
                          r"20[2-3]\d|search|look (it )?up|google|online|website|near me)\b", re.I)
LOOK_WORDS = re.compile(r"\b(look|see|photo|picture|camera|show me|right now in|is there (any )?algae)\b", re.I)
JOB_WORDS = {
    "FEED": re.compile(r"\b(fed|feed\w*)\b", re.I),
    "WATER_CHANGE": re.compile(r"\b(water change|change(d)? the water)\b", re.I),
    "FILTER": re.compile(r"\bfilter\b", re.I),
    "TRIM": re.compile(r"\b(trim\w*|prun\w*)\b", re.I),
    "FERTILIZE": re.compile(r"\bfertili[sz]\w*\b", re.I),
}
WHEN = re.compile(r"\b(when did i( last)?|when was|last time|how long (ago|since))\b", re.I)
LIGHT_HOURS = re.compile(r"\bhow long\b.*\blight\b|\blight\b.*\bhow long\b", re.I)


def route(text, aqua_before=False):
    """
    How to answer [text]: (tier, aquarium, search). Tier is the cheapest that can: 0 data, 1 quick, 2 deep,
    3 look. Aquarium when it is about the tank, or a short follow-up to an answer that was. Search when it wants
    current facts. Data and looks are the aquarium's only.
    """
    aqua = bool(AQUA_WORDS.search(text) or LIGHT_HOURS.search(text) or any(p.search(text) for p in JOB_WORDS.values())) \
        or (aqua_before and len(text.split()) <= 12)
    if aqua and WHEN.search(text) and any(p.search(text) for p in JOB_WORDS.values()):
        return 0, True, False
    if aqua and LIGHT_HOURS.search(text) and not DEEP_WORDS.search(text):
        return 0, True, False
    if aqua and LOOK_WORDS.search(text):
        return 3, True, False
    tier = 2 if DEEP_WORDS.search(text) or len(text.split()) > 25 else 1
    return tier, aqua, bool(SEARCH_WORDS.search(text))


def data_answer(text, tank, days, now_ms):
    """Tier 0: an answer read straight from the data, or None to let a model answer."""
    if LIGHT_HOURS.search(text):
        today = datetime.fromtimestamp(now_ms / 1000).strftime("%Y-%m-%d")
        row = next((r for r in reversed(days) if r.startswith(today)), None)
        seen = f"The camera has seen the light on for about {int(row.split(',')[1]) / 60:.1f} hours today." if row else \
            "The camera has not seen the light on today yet."
        usual = f" It is usually on at {tank['lightOn']} for {tank['lightHours']:.1f} hours." if tank and tank.get("lightHours") else ""
        return seen + usual
    if not tank:
        return None
    for job, words in JOB_WORDS.items():
        if words.search(text):
            j = next((x for x in tank.get("jobs", []) if x["job"] == job), None)
            if not j:
                return None
            if not j.get("last"):
                return f"No {j['name'].lower()} is logged yet. Tell NODE when you do it, or press Done on its Aquarium tab."
            due = j["due"] - now_ms
            when = f"Next due in {due / 86_400_000:.1f} days." if due > 0 else f"It is overdue by {-due / 86_400_000:.1f} days."
            at = datetime.fromtimestamp(j["last"] / 1000).strftime("%a %d %b, %H:%M")
            return f"{j['name']}: last done {ago(j['last'], now_ms)} ({at}), every {j['every']} days. {when}"
    return None


# -- models --------------------------------------------------------------------------------------------------------

# server/node-temp.sh, run by root's cron, stops Ollama at 95 C and leaves this mark; it starts it again under 70 C.
COOLING_MARK = "/run/node-temp-stopped-ollama"
CPU_TEMP = "/sys/class/thermal/thermal_zone0/temp"


def cpu_celsius():
    try:
        return int(open(CPU_TEMP).read().strip()) // 1000
    except (OSError, ValueError):
        return None


def failure_words(error, cooling, celsius):
    """What to tell the owner when the model stops answering: the cooling stop by name, anything else as it is."""
    if cooling:
        hot = f" (the CPU reached {celsius} °C)" if celsius else ""
        return ("\n\n*The server got too hot and paused its AI to cool down" + hot + ". It starts again by itself "
                "once the CPU is under 70 °C, usually in a few minutes; then ask again.*")
    return f"\n\n(The model on the server did not answer: {error})"


_models = {"at": 0, "list": []}


def list_models():
    """The installed models that chat, with their size and what Ollama says they can do; cached five minutes."""
    if time.time() - _models["at"] < 300 and _models["list"]:
        return _models["list"]
    base = OLLAMA.rsplit("/api/", 1)[0]
    out = []
    try:
        with urllib.request.urlopen(base + "/api/tags", timeout=10) as r:
            tags = json.load(r).get("models", [])
        for m in tags:
            body = json.dumps({"model": m["name"]}).encode()
            with urllib.request.urlopen(urllib.request.Request(base + "/api/show", body, {"Content-Type": "application/json"}),
                                        timeout=10) as r:
                caps = json.load(r).get("capabilities") or []
            if "completion" not in caps:
                continue
            out.append({"name": m["name"], "size": round(m.get("size", 0) / 1e9, 1),
                        "params": m.get("details", {}).get("parameter_size", ""),
                        "thinks": "thinking" in caps, "sees": "vision" in caps})
    except Exception:
        return _models["list"]
    out.sort(key=lambda m: (m["size"], m["name"]))
    _models.update(at=time.time(), list=out)
    return out


def ollama_stream(model, messages, keep_alive, num_predict=400, images=None, think=False):
    """Yields ("thinking" | "content", text) as the reply is written; thinking only from a model that thinks."""
    if images:
        messages = messages[:-1] + [dict(messages[-1], images=images)]
    body = {"model": model, "messages": messages, "stream": True, "keep_alive": keep_alive,
            "options": {"temperature": 0.3, "num_predict": num_predict, "num_ctx": 6144 if think else 4096}}
    if think:
        body["think"] = True
    req = urllib.request.Request(OLLAMA, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=1800) as r:
        for line in r:
            if not line.strip():
                continue
            part = json.loads(line)
            msg = part.get("message", {})
            if msg.get("thinking"):
                yield "thinking", msg["thinking"]
            if msg.get("content"):
                yield "content", msg["content"]
            if part.get("done"):
                return


def ollama_once(model, messages, keep_alive, num_predict=200):
    return "".join(text for kind, text in ollama_stream(model, messages, keep_alive, num_predict) if kind == "content")


FACTS_PROMPT = """From the owner's message below, list only lasting facts about the owner worth remembering for
future chats: their aquarium (species and counts, tank size, equipment and its settings, routines, products,
problems), and about themselves (where they live, their work, family, devices, preferences). Not questions, not
passing feelings, not anything uncertain. Reply with a JSON array of short sentences in the third person
("The owner has 6 neon tetras."), or [] if there are none.

Message: {text}"""


def extract_facts(text):
    """Lasting facts from one message of the owner's, by the quick model; [] on any doubt."""
    try:
        raw = ollama_once(QUICK, [{"role": "user", "content": FACTS_PROMPT.format(text=text)}], -1, 160)
        m = re.search(r"\[.*\]", raw, re.S)
        facts = json.loads(m.group(0)) if m else []
        return [f.strip()[:200] for f in facts if isinstance(f, str) and len(f.strip()) > 8][:5]
    except Exception:
        return []


def plain(s):
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def new_facts(found, known):
    """Facts not already remembered, ignoring case and punctuation."""
    seen = {plain(k) for k in known}
    out = []
    for f in found:
        if plain(f) not in seen:
            seen.add(plain(f))
            out.append(f)
    return out


# -- storage -------------------------------------------------------------------------------------------------------


def read_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def load_memory():
    try:
        return json.load(open(MEMORY, encoding="utf-8"))
    except (OSError, ValueError):
        return []


def remember(texts, source):
    with LOCK:
        mem = load_memory()
        added = []
        for t in new_facts(texts, [m["text"] for m in mem]):
            item = {"id": uuid.uuid4().hex[:12], "text": t, "source": source, "at": datetime.now().isoformat(timespec="minutes")}
            mem.append(item)
            added.append(item)
        write_json(MEMORY, mem)
        return added


def forget(fact_id):
    with LOCK:
        write_json(MEMORY, [m for m in load_memory() if m["id"] != fact_id])


def edit_fact(fact_id, text):
    with LOCK:
        mem = load_memory()
        for m in mem:
            if m["id"] == fact_id:
                m["text"] = text[:200]
        write_json(MEMORY, mem)


def chat_path(chat_id):
    if not CHAT_ID.fullmatch(chat_id):
        raise ValueError("bad chat id")
    return os.path.join(CHATS, chat_id + ".json")


def load_chat(chat_id):
    try:
        return json.load(open(chat_path(chat_id), encoding="utf-8"))
    except (OSError, ValueError):
        return None


def list_chats():
    chats = []
    for name in os.listdir(CHATS) if os.path.isdir(CHATS) else []:
        if name.endswith(".json") and CHAT_ID.fullmatch(name[:-5]):
            c = load_chat(name[:-5])
            if c:
                chats.append({"id": c["id"], "title": c["title"], "at": c["at"]})
    return sorted(chats, key=lambda c: c["at"], reverse=True)


# -- answering -----------------------------------------------------------------------------------------------------


WRONG = re.compile(r"^\W*(that'?s|this is|it'?s|you'?re|thats|no,? that'?s)?\s*(wrong|incorrect|not (right|true|correct))\b",
                   re.I)


def feedback(chat, n, good):
    """
    The owner's thumbs on [chat]'s [n]th answer: up (True), down (False) or taken back (None). Kept on the answer, and
    logged with its question, search and sources. Returns whether there was such an answer. Hold [LOCK].
    """
    answers = [i for i, m in enumerate(chat["messages"]) if m["role"] == "assistant"]
    if not 0 <= n < len(answers):
        return False
    i = answers[n]
    m = chat["messages"][i]
    if good is None:
        m.pop("feedback", None)
    else:
        m["feedback"] = "up" if good else "down"
    question = chat["messages"][i - 1]["content"] if i and chat["messages"][i - 1]["role"] == "user" else ""
    line = {"at": datetime.now().isoformat(timespec="seconds"), "good": good, "chat": chat["id"], "n": n, "q": question,
            "query": m.get("query"), "hosts": [x["host"] for x in m.get("sources", []) if x.get("url")],
            "model": m.get("model"), "answer": m["content"][:600]}
    log_feedback(line)
    return True


def log_feedback(line):
    os.makedirs(HOME, exist_ok=True)
    with open(FEEDBACK, "a", encoding="utf-8") as f:
        f.write(json.dumps(line) + "\n")


def doubted_hosts(lines=None):
    """
    Sites the owner has marked wrong at least twice more than right: their results go after the others'. Only an
    answer's latest vote counts, so a vote changed or taken back is changed or taken back here too.
    """
    net = {}
    for f in latest_votes(lines).values():
        if f.get("good") is None:
            continue
        for h in set(f.get("hosts") or []):
            net[h] = net.get(h, 0) + (1 if f["good"] else -1)
    return {h for h, n in net.items() if n <= -2}


def latest_votes(lines=None):
    """Each answer's latest vote, by "chat:n": a vote changed or taken back replaces the one before."""
    if lines is None:
        lines = read_text(FEEDBACK).splitlines()
    # shortcut: reads the whole log each time; fine for thousands of lines, a running count past that.
    latest = {}
    for i, line in enumerate(lines):
        try:
            f = json.loads(line)
        except ValueError:
            continue
        latest[f"{f.get('chat')}:{f.get('n', f'line {i}')}"] = f
    return latest


def to_review(lines=None):
    """The answers still marked wrong that the owner has not looked at yet, newest first, each with its key."""
    try:
        done = set(json.loads(read_text(REVIEWED) or "[]"))
    except ValueError:
        done = set()
    left = [dict(f, key=k) for k, f in latest_votes(lines).items() if f.get("good") is False and k not in done]
    return sorted(left, key=lambda f: f.get("at", ""), reverse=True)


def reviewed(key):
    """The answer at [key] looked at: off the list. Hold [LOCK]."""
    try:
        done = json.loads(read_text(REVIEWED) or "[]")
    except ValueError:
        done = []
    if key not in done:
        os.makedirs(HOME, exist_ok=True)
        write_json(REVIEWED, done + [key])


def reminder_due(waiting, last_s, now_s, hour):
    """Whether NODE should remind the owner of [waiting] answers marked wrong: weekly at most, in the day."""
    return waiting > 0 and now_s - last_s >= REMIND_EVERY_S and 9 <= hour < 20


def remind():
    """Once an hour: a note on NODE, if answers marked wrong wait and the last reminder was a week ago."""
    while True:
        time.sleep(3600)
        try:
            waiting = len(to_review())
            last = float(read_text(REMINDED).strip() or 0)
            base = phone_base()
            if not base or not reminder_due(waiting, last, time.time(), datetime.now().hour):
                continue
            text = f"{waiting} answer{'s' if waiting > 1 else ''} marked wrong to look at: the chat, To review"
            body = urllib.parse.urlencode({"text": text, "in": 0}).encode()
            with urllib.request.urlopen(base + "note", body, timeout=10) as r:
                if 200 <= r.status < 300:  # the phone answers 204
                    with open(REMINDED, "w") as f:
                        f.write(str(time.time()))
        except Exception:
            pass


def retry_base(messages, text, again):
    """
    The messages an answer builds on: for a retry of the last question ([again], Think harder or Search the web),
    all but the exchange it replaces -- shown its own answer, a small model just says it again.
    """
    if again and len(messages) >= 2 and messages[-2]["role"] == "user" and messages[-2]["content"] == text:
        return messages[:-2]
    return messages


def answer(chat_id, text, tier, want_search, send, again=False, chosen=None):
    """
    One exchange: route, search if wanted, answer in a stream of events, remember, save. [send] takes
    (event, data). [tier] and [want_search] come from the page's buttons, else from [route]. [again] retries the
    last question: the new answer replaces the old.
    """
    now_ms = int(time.time() * 1000)
    chat = (load_chat(chat_id) if chat_id else None) or {
        "id": uuid.uuid4().hex[:12], "title": text[:70], "at": datetime.now().isoformat(timespec="minutes"), "messages": []}
    chat["messages"] = retry_base(chat["messages"], text, again)
    last = next((m for m in reversed(chat["messages"]) if m["role"] == "assistant"), None)
    if last and not again and WRONG.search(text) and last.get("feedback") != "down":
        with LOCK:
            feedback(chat, sum(m["role"] == "assistant" for m in chat["messages"]) - 1, False)
    auto_tier, aqua, auto_search = route(text, bool(last and last.get("aqua")))
    tier = auto_tier if tier is None else tier
    searching = auto_search if want_search is None else want_search
    # A model picked by name answers whatever the tier would have been; it looks only if it can see.
    look = tier == 3
    if chosen:
        look = look and chosen["sees"]
        tier = 4
    if tier in (0, 3) or look:
        aqua, searching = True, False
    send("chat", {"id": chat["id"], "title": chat["title"]})
    reply = None
    if tier == 0:
        reply = data_answer(text, fetch_tank(), read_days(), now_ms)
        if reply is None:
            tier = 1
    thought = []
    results = []
    query = text
    if searching:
        send("status", "Searching the web…")
        query = search_query(text, chat["messages"], aqua)
        send("status", f"Searching the web for “{query}”…")
        results = search(query)
        send("sources", [{"title": r["title"], "url": r["url"], "host": r["host"]} for r in results])
        if results:
            send("status", "Reading the top pages…")
            results = read_pages(results, query)
        else:
            send("status", "The web search found nothing, or is not running; answering without it.")
    web = bool(results)
    if aqua and not look and reply is None:
        results = with_house(results, query, aqua)
        if results and not results[0].get("url"):
            # The notes come first now: the page numbers its chips as the model numbers the sources.
            send("sources", [{"title": r["title"], "url": r["url"], "host": r["host"]} for r in results])
    model = chosen["name"] if chosen else {0: None, 1: QUICK, 2: DEEP, 3: VISION}[tier]
    send("tier", {"tier": tier, "name": TIER_NAMES[tier], "model": model, "aqua": aqua, "search": web})
    if reply is not None:
        send("token", reply)
    else:
        history = [{"role": m["role"], "content": m["content"]} for m in chat["messages"][-8:]]
        found = results_block(text, results)
        now = datetime.now().strftime("%A %d %B %Y, %H:%M")
        if aqua:
            system = SYSTEM.format(knowledge=knowledge(now_ms), now=now)
        else:
            facts = "\n".join("- " + f["text"] for f in load_memory()) or "(nothing yet)"
            system = GENERAL.format(facts=facts, now=now)
        # The results go in the message itself, beside the question: a small model heeds that more than the system.
        messages = [{"role": "system", "content": system}] + history + [{"role": "user", "content": found or text}]
        images = None
        keep = -1 if model == QUICK else "5m"
        thinks = bool(chosen and chosen["thinks"])
        if look:
            jpeg = fetch_photo()
            if jpeg is None:
                send("token", "I couldn't get a picture from the phone just now, so I can't look. ")
                if not chosen:
                    model, keep, tier = QUICK, -1, 1
                look = False
            else:
                import base64
                images = [base64.b64encode(jpeg).decode()]
                messages[-1] = {"role": "user", "content": text + "\n\n(The attached picture is the tank's newest, from "
                                "the phone's rear camera. Say only what you can see in it; small fish and details are easy "
                                "to get wrong, so say when you are unsure.)"}
        parts = []
        thought = []
        stopped = False
        budget = THINK_TOKENS if thinks else 500 if tier in (2, 4) else 300
        try:
            for kind, piece in ollama_stream(model, messages, keep, budget, images, think=thinks):
                (thought if kind == "thinking" else parts).append(piece)
                # Leaving the loop closes the connection to Ollama, which stops it writing.
                if not send("thinking" if kind == "thinking" else "token", piece):
                    stopped = True
                    break
        except Exception as e:
            # Give node-temp.sh a moment to leave its mark: it stops Ollama first.
            time.sleep(2)
            send("token", failure_words(e, os.path.exists(COOLING_MARK), cpu_celsius()))
        reply = "".join(parts).strip() + (" …(stopped)" if stopped else "")
    stamp = datetime.now().isoformat(timespec="minutes")
    chat["messages"] += [{"role": "user", "content": text, "at": stamp},
                         {"role": "assistant", "content": reply, "at": stamp, "tier": tier, "aqua": aqua, "model": model,
                          "thinking": "".join(thought)[:20000],
                          "query": query if web else None,
                          "sources": [{"title": r["title"], "url": r["url"], "host": r["host"]} for r in results]}]
    chat["at"] = stamp
    with LOCK:
        os.makedirs(CHATS, exist_ok=True)
        write_json(chat_path(chat["id"]), chat)
    for fact in remember(extract_facts(text), chat["id"]):
        send("remembered", fact)
    send("done", {})


def fetch_photo():
    base = phone_base()
    if not base:
        return None
    try:
        with urllib.request.urlopen(base + "tank/photo", timeout=10) as r:
            return r.read()
    except Exception:
        return None


# -- the web side --------------------------------------------------------------------------------------------------


def key():
    os.makedirs(HOME, exist_ok=True)
    k = read_text(KEY_FILE).strip()
    if not re.fullmatch(r"[a-z0-9]{10}", k):
        k = "".join(secrets.choice("abcdefghijkmnpqrstuvwxyz23456789") for _ in range(10))
        with open(KEY_FILE, "w") as f:
            f.write(k)
        os.chmod(KEY_FILE, 0o600)
    return k


KEY = None


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def rest(self):
        prefix = f"/{KEY}/"
        path = self.path.split("?")[0]
        if not secrets.compare_digest(path[:len(prefix)].encode(), prefix.encode()):
            return None
        return path[len(prefix):]

    def reply(self, status, body=b"", kind="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 64 * 1024:
            raise ValueError("too long")
        return json.loads(self.rfile.read(n) or b"{}")

    def phone_route(self):
        """
        What NODE asks for with its own key, which this server already has: no second secret on the phone. Only
        searching and saying an answer was wrong; None for anything else.
        """
        pk = phone_key()
        path = self.path.split("?")[0]
        for route_ in ("api/search", "api/wrong"):
            if pk and secrets.compare_digest(path.encode(), f"/{pk}/{route_}".encode()):
                return route_
        return None

    def do_GET(self):
        rest = self.rest()
        if rest is None and self.phone_route() == "api/search":
            rest = "api/search"
        if rest == "api/search":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("q", [""])[0].strip()[:300]
            return self.reply(200, json.dumps(spoken_notes(q)).encode()) if q else self.reply(400, b"{}")
        if rest is None:
            return self.reply(404, b"not found\n", "text/plain")
        if rest == "":
            return self.reply(200, open(PAGE, "rb").read(), "text/html; charset=utf-8")
        if rest == "api/chats":
            return self.reply(200, json.dumps(list_chats()).encode())
        if rest.startswith("api/chats/"):
            chat = load_chat(rest[len("api/chats/"):]) if CHAT_ID.fullmatch(rest[len("api/chats/"):]) else None
            return self.reply(200, json.dumps(chat).encode()) if chat else self.reply(404, b"{}")
        if rest == "api/memory":
            return self.reply(200, json.dumps(load_memory()).encode())
        if rest == "api/models":
            return self.reply(200, json.dumps(list_models()).encode())
        if rest == "api/tank":
            return self.reply(200, json.dumps(tank_status(fetch_tank(), int(time.time() * 1000))).encode())
        if rest == "api/sheet":
            return self.reply(200, json.dumps({"text": read_text(SHEET)}).encode())
        if rest == "api/review":
            return self.reply(200, json.dumps(to_review()[:100]).encode())
        return self.reply(404, b"not found\n", "text/plain")

    def do_POST(self):
        rest = self.rest()
        if rest is None and self.phone_route() == "api/wrong":
            rest = "api/wrong"
        if rest is None:
            return self.reply(404, b"not found\n", "text/plain")
        try:
            data = self.body()
        except ValueError:
            return self.reply(400, b"{}")
        if rest == "api/ask":
            text = str(data.get("text", "")).strip()[:MAX_TEXT]
            if not text:
                return self.reply(400, b"{}")
            tier = data.get("tier")
            tier = tier if tier in (0, 1, 2, 3) else None
            want_search = data.get("search")
            want_search = want_search if isinstance(want_search, bool) else None
            again = data.get("again") is True
            # Only a model that is installed and chats: the name goes to Ollama as it is.
            chosen = next((m for m in list_models() if m["name"] == data.get("model")), None)
            chat_id = str(data.get("chat") or "")
            chat_id = chat_id if CHAT_ID.fullmatch(chat_id) else None
            # A stream of server-sent events, one exchange long.
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True

            gone = [False]

            def send(event, payload):
                """False once the page has gone (Stop, or closed): the answer is then finished without it."""
                if gone[0]:
                    return False
                try:
                    self.wfile.write(f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n".encode())
                    self.wfile.flush()
                    return True
                except (BrokenPipeError, ConnectionResetError, OSError):
                    gone[0] = True
                    return False
            answer(chat_id, text, tier, want_search, send, again, chosen)
            return
        if rest == "api/memory/add":
            text = str(data.get("text", "")).strip()[:200]
            return self.reply(200, json.dumps(remember([text], "you") if text else []).encode())
        if rest == "api/memory/edit":
            edit_fact(str(data.get("id", "")), str(data.get("text", "")).strip())
            return self.reply(200, b"{}")
        if rest == "api/review/done":
            with LOCK:
                reviewed(str(data.get("key", ""))[:200])
            return self.reply(200, b"{}")
        if rest == "api/wrong":
            q = str(data.get("q", "")).strip()[:300]
            if not q:
                return self.reply(400, b"{}")
            with LOCK:
                heard_wrong(q, str(data.get("answer", "")))
            return self.reply(200, b"{}")
        if rest == "api/feedback":
            good = data.get("good")
            cid = str(data.get("id", ""))
            n = data.get("n")
            if not (good is None or isinstance(good, bool)) or not isinstance(n, int) or not CHAT_ID.fullmatch(cid):
                return self.reply(400, b"{}")
            with LOCK:
                chat = load_chat(cid)
                found = bool(chat) and feedback(chat, n, good)
                if found:
                    write_json(chat_path(cid), chat)
            return self.reply(200 if found else 404, b"{}")
        if rest == "api/memory/forget":
            forget(str(data.get("id", "")))
            return self.reply(200, b"{}")
        if rest == "api/sheet":
            os.makedirs(HOME, exist_ok=True)
            with open(SHEET, "w", encoding="utf-8") as f:
                f.write(str(data.get("text", ""))[:20000])
            return self.reply(200, b"{}")
        if rest == "api/chats/rename":
            chat_id = str(data.get("id", ""))
            title = str(data.get("title", "")).strip()[:120]
            if CHAT_ID.fullmatch(chat_id) and title:
                with LOCK:
                    chat = load_chat(chat_id)
                    if chat:
                        chat["title"] = title
                        write_json(chat_path(chat_id), chat)
            return self.reply(200, b"{}")
        if rest == "api/chats/delete":
            chat_id = str(data.get("id", ""))
            if CHAT_ID.fullmatch(chat_id):
                try:
                    os.remove(chat_path(chat_id))
                except OSError:
                    pass
            return self.reply(200, b"{}")
        return self.reply(404, b"not found\n", "text/plain")


def main():
    global KEY
    KEY = key()
    os.makedirs(CHATS, exist_ok=True)
    # So a restart can stop exactly this process, and nothing else that happens to match its name.
    with open(PID_FILE, "w") as f:
        f.write(str(os.getpid()))
    threading.Thread(target=remind, name="remind", daemon=True).start()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"Chat on http://<this server>:{PORT}/{KEY}/", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
