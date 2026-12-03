#!/usr/bin/env python3
"""The search test set: each question through the chat's search and the phone's, then answered; scored and timed.

Run on the server, beside the chat (it imports chat.py for the chat's own search) and the collector's phone
address: python3 run.py [--plain] [--phone] [questions.jsonl] > results.txt. Answers come from the quick model, qwen2.5:3b, for both,
so the score is the search's, not the model's. Waits whenever the CPU is hot, so a cooling stop never spoils a run.

Scores, per question and in all:
  found    the text the model was given matches every expected pattern: the search found it
  right    the answer matches every expected pattern
  time     search and reading, then the model
"""
import inspect, json, os, re, sys, time, urllib.parse, urllib.request

# CHAT_APP: a copy of the chat to test before it goes live.
sys.path.insert(0, os.path.expanduser(os.environ.get("CHAT_APP", "~/aquarium-chat-app")))
import chat  # noqa: E402

MODEL = "qwen2.5:3b"
# --plain: search the question as asked, as the chat did before it rewrote questions (the baseline).
PLAIN = "--plain" in sys.argv
# --phone: the phone's half alone.
PHONE_ONLY = "--phone" in sys.argv
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
PHONE = open(os.path.expanduser("~/.config/node-collect")).read().strip()
TEMP = "/sys/class/thermal/thermal_zone0/temp"
# The phone's own answering instructions and length, as Rephraser.TALKING and TALK_TOKENS have them.
PHONE_SYSTEM = ("You are NODE, a small, friendly desk robot. Reply in one short sentence, to be spoken aloud. Never promise "
                "to do anything. When a message starts with Notes, answer from the notes, and reply UNKNOWN only if they say "
                "nothing about the question. Say it in your own words, as one whole sentence.")


def matches(text, patterns):
    return bool(text) and all(re.search(p, text, re.I) for p in patterns)


# node-temp.sh's mark while it has Ollama stopped: it starts it again, and removes this, below 70 C.
STOPPED = "/run/node-temp-stopped-ollama"


def cool():
    """
    Waits for the CPU to be under 75 C and for Ollama to be running: a run must not be cut off by node-temp.sh's
    cooling stop at 95, nor spend its tries while Ollama is still stopped.
    """
    while int(open(TEMP).read()) // 1000 >= 75 or os.path.exists(STOPPED):
        time.sleep(15)


def answer(system, user, tokens):
    cool()
    body = json.dumps({"model": MODEL, "stream": False, "keep_alive": -1,
                       "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                       "options": {"temperature": 0, "top_k": 1, "seed": 0, "num_predict": tokens}}).encode()
    # Up to six tries: node-temp.sh stops Ollama at 95 C and starts it again below 70, which takes minutes.
    for attempt in range(6):
        try:
            r = json.load(urllib.request.urlopen(urllib.request.Request(chat.OLLAMA, body, {"Content-Type": "application/json"}),
                                                 timeout=600))
            return r["message"]["content"].strip()
        except Exception:
            time.sleep(60)
            cool()
    return ""


def chat_pipeline(q, before=None):
    t = time.time()
    history = [{"role": "user", "content": before}] if before else []
    aqua = chat.route(q, bool(before and chat.route(before)[1]))[1]
    query = q if PLAIN else chat.search_query(q, history, aqua)
    print(f"      search: {query!r}", flush=True)
    found = chat.search(query)
    # Before step 3 the chat read pages without the search: any version of it can be measured.
    two = len(inspect.signature(chat.read_pages).parameters) > 1
    results = chat.read_pages(found, query) if two else chat.read_pages(found)
    if hasattr(chat, "with_house"):  # from step 6: the notes first, for the tank's questions
        results = chat.with_house(results, query, aqua)
    given = chat.results_block(q, results)
    searched = time.time() - t
    t = time.time()
    said = answer(chat.GENERAL.format(facts="(nothing yet)", now=time.strftime("%A %d %B %Y, %H:%M")), given, 400) if given else ""
    return given, said, searched, time.time() - t


def phone_pipeline(q, before=None):  # the phone looks up the question alone
    t = time.time()
    try:
        with urllib.request.urlopen(PHONE + "lookup?" + urllib.parse.urlencode({"q": q}), timeout=60) as r:
            notes = json.load(r).get("notes") or ""
    except Exception:
        notes = ""
    searched = time.time() - t
    t = time.time()
    said = answer(PHONE_SYSTEM, f"Notes: {notes}\n\nQuestion: {q}", 60) if notes else ""
    return notes, said, searched, time.time() - t


def main():
    path = ARGS[0] if ARGS else os.path.join(os.path.dirname(os.path.abspath(__file__)), "questions.jsonl")
    questions = [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]
    totals = {}
    for name, run in (("phone", phone_pipeline),) + (() if PHONE_ONLY else (("chat", chat_pipeline),)):
        rows = []
        print(f"\n===== {name}", flush=True)
        for item in questions:
            given, said, searched, answering = run(item["q"], item.get("before"))
            row = {"q": item["q"], "kind": item["kind"], "found": matches(given, item["expect"]),
                   "right": matches(said, item["expect"]), "search_s": round(searched, 1), "answer_s": round(answering, 1)}
            rows.append(row)
            print(f"{'F' if row['found'] else '-'}{'R' if row['right'] else '-'} {searched:5.1f}s {answering:5.1f}s "
                  f"[{item['kind']}] {item['q']}\n      -> {said[:220]!r}", flush=True)
        totals[name] = rows
    print("\n===== TOTALS (found = the search had it; right = the answer said it)", flush=True)
    for name, rows in totals.items():
        for kind in ("fact", "fish", "now", "follow", "all"):
            sel = [r for r in rows if kind == "all" or r["kind"] == kind]
            if not sel:
                continue
            f = sum(r["found"] for r in sel)
            r_ = sum(r["right"] for r in sel)
            s = sorted(r["search_s"] for r in sel)[len(sel) // 2]
            a = sorted(r["answer_s"] for r in sel)[len(sel) // 2]
            print(f"{name:6} {kind:5} found {f:2}/{len(sel)}  right {r_:2}/{len(sel)}  median search {s}s, answer {a}s", flush=True)
    print("ALL_DONE", flush=True)


if __name__ == "__main__":
    main()
