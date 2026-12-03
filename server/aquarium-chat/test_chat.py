"""The parts of chat.py that decide things, without a model or a phone: python3 -m unittest test_chat"""
import json
import os
import tempfile
import time
import unittest

import chat

NOW = 1_795_694_400_000  # 2026-11-26 12:00 UTC
DAY = 86_400_000
TANK = {
    "kind": "low-tech planted", "litres": 60, "livestock": "6 neon tetras", "plants": "hornwort",
    "jobs": [
        {"job": "FEED", "name": "Feeding", "every": 1, "last": NOW - 3 * 3_600_000, "due": NOW + 21 * 3_600_000},
        {"job": "WATER_CHANGE", "name": "Water change", "every": 7, "last": NOW - 9 * DAY, "due": NOW - 2 * DAY},
        {"job": "FILTER", "name": "Filter clean", "every": 30, "last": None, "due": NOW + 20 * DAY},
    ],
    "risk": "building", "why": ["9 days since the last water change"], "lightOn": "7:00", "lightHours": 9.5,
    "watching": True, "described": "2026-11-26 12:10  A planted aquarium with clear water.",
}


class Route(unittest.TestCase):
    def test_aquarium_tiers(self):
        self.assertEqual((0, True, False), chat.route("When did I last change the water?"))
        self.assertEqual((0, True, False), chat.route("when was the filter cleaned"))
        self.assertEqual((0, True, False), chat.route("How long has the light been on today?"))
        self.assertEqual((3, True, False), chat.route("Look at the tank: is there algae?"))
        self.assertEqual((2, True, False), chat.route("Why are my plant leaves melting?"))
        self.assertEqual((1, True, False), chat.route("Is my tank healthy?"))

    def test_general_questions(self):
        self.assertEqual((1, False, False), chat.route("hello"))
        self.assertEqual((2, False, False), chat.route("Explain compound interest"))
        self.assertEqual((2, False, False), chat.route("Write a short message to my landlord"))

    def test_search(self):
        self.assertTrue(chat.route("What is the latest news about Nepal?")[2])
        self.assertTrue(chat.route("Who won the match yesterday?")[2])
        self.assertTrue(chat.route("What is the weather in Kathmandu tomorrow?")[2])
        self.assertFalse(chat.route("What is 15% of 2400?")[2])
        self.assertFalse(chat.route("When was the filter cleaned?")[2], "the log answers it, not the web")

    def test_follow_ups_stay_with_the_tank(self):
        self.assertTrue(chat.route("and how often?", aqua_before=True)[1])
        self.assertFalse(chat.route("and how often?")[1])
        long_new = "Now something else entirely: explain how mortgages work in a few simple steps please"
        self.assertFalse(chat.route(long_new, aqua_before=True)[1], "a long new question starts afresh")


class Search(unittest.TestCase):
    def test_news_asks_for_articles(self):
        self.assertEqual("news", chat.search_params("What is the latest news about Nepal?").get("categories"))
        self.assertNotIn("categories", chat.search_params("ideal temperature for neon tetras"))
        self.assertEqual("week", chat.search_params("latest news about Nepal").get("time_range"), "news is this week's")
        self.assertNotIn("time_range", chat.search_params("ideal temperature for neon tetras"))
        self.assertEqual("en", chat.search_params("x")["language"])

    def test_trusted_sites_first_videos_never(self):
        found = [{"title": "Video", "url": "https://www.youtube.com/watch?v=1", "content": "x"},
                 {"title": "Blog", "url": "https://blog.example.com/neon", "content": "x"},
                 {"title": "Wiki", "url": "https://en.wikipedia.org/wiki/Neon_tetra", "content": "x"},
                 {"title": "Look-alike", "url": "https://notwikipedia.org/neon", "content": "x"}]
        self.assertEqual(["Wiki", "Blog", "Look-alike"], [r["title"] for r in chat.pick_results(found)])

    def test_cache_keeps_finds_for_a_while(self):
        calls = []
        make = lambda: calls.append(1) or ["found"]
        key = ("test", time.time())
        self.assertEqual(["found"], chat.cached(key, 60, make))
        self.assertEqual(["found"], chat.cached(key, 60, make))
        self.assertEqual(1, len(calls), "the second from memory")
        chat.cached(key, 0, make)
        self.assertEqual(2, len(calls), "too old: made again")
        nothing = ("test-empty", time.time())
        chat.cached(nothing, 60, lambda: calls.append(1) or [])
        chat.cached(nothing, 60, lambda: calls.append(1) or [])
        self.assertEqual(4, len(calls), "nothing found is not kept")

    def test_the_rewritten_query_is_cleaned(self):
        self.assertEqual("aquarium cloudy water cause", chat.clean_query('Query: "aquarium cloudy water cause".\nok', "x"))
        self.assertEqual("water is cloudy", chat.clean_query("", "water is cloudy"), "nothing back: the message itself")
        self.assertEqual("q", chat.clean_query(" ".join(["word"] * 17), "q"), "a ramble: the message itself")
        self.assertEqual("Nepal news", chat.clean_query("Nepal", "latest news about Nepal?"), "news stays news")

    def test_spoken_notes_from_passages_else_snippets(self):
        read = [{"content": "snip a", "page": "Kathmandu is the capital of Nepal."}, {"content": "snip b"}]
        self.assertEqual("Kathmandu is the capital of Nepal.", chat.notes_text(read))
        self.assertEqual("snip a snip b", chat.notes_text([{"content": "snip a"}, {"content": "snip b"}, {"content": ""}]))
        self.assertEqual(chat.SPOKEN_CHARS, len(chat.notes_text([{"content": "x" * 2000}])))
        self.assertEqual("", chat.notes_text([]))

    def test_spoken_notes_drop_pages_not_about_the_question(self):
        pages = {"Barcelona next match schedule": "On 17 January OpenAI said it would test ads over the next year.",
                 "latest news about Nepal": "KATHMANDU (Reuters) - Nepal has declared thousands missing dead.",
                 "distance to the moon": "The Moon's average distance to Earth is 384,399 km."}
        saved = chat.route, chat.search_query, chat.with_house, chat.search, chat.read_pages
        try:
            chat.route = lambda q: (None, False)
            chat.search_query = lambda q, history, aqua: q
            chat.with_house = lambda results, query, aqua, budget: []
            chat.search = lambda q: [q]
            chat.read_pages = lambda found, q, budget: [{"content": "", "page": pages[q], "url": "https://e.com/", "host": "e.com"}]
            self.assertEqual("", chat.spoken_notes("Barcelona next match schedule")["notes"], "junk: the phone looks it up")
            self.assertEqual([], chat._spoken["Barcelona next match schedule"]["hosts"], "and no site is blamed for it")
            self.assertIn("Nepal", chat.spoken_notes("latest news about Nepal")["notes"], "news words aside")
            self.assertIn("384,399", chat.spoken_notes("distance to the moon")["notes"])
        finally:
            chat.route, chat.search_query, chat.with_house, chat.search, chat.read_pages = saved

    def test_picks_usable_results(self):
        found = [{"title": "Neon tetra care", "url": "https://example.org/neon", "content": "Keep them   at 22-26 C."},
                 {"title": "No link", "url": "javascript:alert(1)", "content": "x"},
                 {"title": "", "url": "https://example.org/empty", "content": "x"}] + \
                [{"title": f"r{i}", "url": f"https://e.com/{i}", "content": None} for i in range(10)]
        picked = chat.pick_results(found)
        self.assertEqual(chat.SEARCH_RESULTS, len(picked))
        self.assertEqual({"title": "Neon tetra care", "url": "https://example.org/neon", "host": "example.org",
                          "content": "Keep them at 22-26 C."}, picked[0])
        self.assertEqual("", picked[1]["content"])

    def test_block_for_the_model(self):
        self.assertEqual("", chat.results_block("q", []))
        block = chat.results_block("neon tetra temperature", chat.pick_results(
            [{"title": "Neon tetra care", "url": "https://example.org/neon", "content": "22-26 C."}]))
        self.assertIn("My question: neon tetra temperature", block)
        self.assertIn("[1] Neon tetra care (example.org)\n22-26 C.", block)


class House(unittest.TestCase):
    def test_notes_are_passages_with_their_headings(self):
        ps = chat.house_passages()
        self.assertTrue(ps)
        self.assertTrue(all(len(p) <= chat.PASSAGE_CHARS + 60 for p in ps))
        self.assertFalse(any("NODE read these" in p for p in ps), "the file's own preface is not a note")
        self.assertTrue(any(p.startswith("Corydoras: ") for p in ps))

    def test_the_notes_answer_first(self):
        found = chat.house_result("how to find corydoras eggs in aquarium")
        self.assertIn("glass", found["page"])
        self.assertIsNone(chat.house_result("capital of australia"))
        self.assertEqual("your notes", chat.with_house([{"host": "w"}], "pest snails aquarium", True)[0]["host"])
        self.assertEqual([{"host": "w"}], chat.with_house([{"host": "w"}], "pest snails aquarium", False))

    def test_notes_cover_a_question_or_not(self):
        self.assertTrue(chat.covers("aquarium corydoras eggs", "Corydoras lay their sticky eggs on the glass."))
        self.assertFalse(chat.covers("corydoras price in kathmandu", "Corydoras lay their sticky eggs on the glass."))
        self.assertIsNone(chat.house_result("neon tetra temperature"), "shares only 'temperature': no help")
        self.assertIn("bacterial bloom", chat.house_result("aquarium water cloudy after 2 days")["page"][:400], "best first")
        self.assertFalse(chat.covers("aquarium", "anything"), "no words of its own: never covered")
        self.assertEqual(["breed", "breed", "feed", "feed", "egg", "class", "fed"],
                         chat.terms("breeding breeds feeding feed eggs classes fed"), "a stem keeps three letters")


class DataAnswers(unittest.TestCase):
    def test_jobs(self):
        a = chat.data_answer("When did I last change the water?", TANK, [], NOW)
        self.assertIn("Water change: last done 9 days ago", a)
        self.assertIn("overdue by 2.0 days", a)
        self.assertIn("last done 3 hours ago", chat.data_answer("when did I last feed them", TANK, [], NOW))
        self.assertIn("No filter clean is logged yet", chat.data_answer("when did I last clean the filter", TANK, [], NOW))

    def test_light(self):
        from datetime import datetime
        today = datetime.fromtimestamp(NOW / 1000).strftime("%Y-%m-%d")
        a = chat.data_answer("how long has the light been on", TANK, [f"{today},300,4.6,3,0.19,0.387,82.1,1"], NOW)
        self.assertIn("about 5.0 hours today", a)
        self.assertIn("usually on at 7:00 for 9.5 hours", a)
        self.assertIn("not seen the light on today", chat.data_answer("how long has the light been on", TANK, [], NOW))

    def test_no_phone_no_guess(self):
        self.assertIsNone(chat.data_answer("When did I last change the water?", None, [], NOW))


class Knowledge(unittest.TestCase):
    def test_tank_lines(self):
        lines = chat.tank_lines(TANK, NOW)
        self.assertEqual("Tank: low-tech planted, 60 litres, fish: 6 neon tetras, plants: hornwort.", lines[0])
        self.assertIn("Water change: last 9 days ago, every 7 days, overdue by 2.0 days.", lines)
        self.assertIn("Filter clean: not logged yet, every 30 days, due in 20.0 days.", lines)
        self.assertTrue(any("(can be wrong): A planted aquarium with clear water." in l for l in lines))
        self.assertIn("not answering", chat.tank_lines(None, NOW)[0])
        self.assertIn("Risk of the water going bad, guessed from care habits only (no tests): building, "
                      "a water change may be due soon (9 days since the last water change).", lines)

    def test_days_lines(self):
        rows = ["date,lit_minutes,activity,moving_at_once,plants,green,clarity,feeds", "2026-11-26,300,4.60,3,0.190,0.387,82.1,1"]
        self.assertEqual(["2026-11-26: lit 5.0 h, activity 4.60, up to 3 moving at once, plants 19% of picture, "
                          "green 0.387, clarity 82.1, fed 1x"], chat.days_lines(rows))
        self.assertIn("lit 5.0 h so far today,", chat.days_lines(rows, today="2026-11-26")[0])


class Improvements(unittest.TestCase):
    def test_problems_go_deep(self):
        self.assertEqual(2, chat.route("we have snail issue in this tanl")[0])
        self.assertEqual(2, chat.route("my filter is not working")[0])
        self.assertTrue(chat.route("we have snail issue in this tanl")[1])

    def test_a_retry_does_not_see_the_answer_it_replaces(self):
        msgs = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"},
                {"role": "user", "content": "snails?"}, {"role": "assistant", "content": "old answer"}]
        self.assertEqual(msgs[:2], chat.retry_base(msgs, "snails?", again=True))
        self.assertEqual(msgs, chat.retry_base(msgs, "snails?", again=False), "a new question keeps it all")
        self.assertEqual(msgs, chat.retry_base(msgs, "something else", again=True), "only the last question is retried")

    def test_page_text_keeps_the_reading_not_the_menus(self):
        html = """<html><head><style>p{}</style><script>var x = "<p>no</p>";</script></head><body>
            <nav><p>Home About Contact and more menu items here for the site</p></nav>
            <h2>Getting rid of pest snails in an aquarium</h2>
            <p>Overfeeding is the main cause: snails multiply on leftover food, so feed less.</p>
            <p>Short.</p>
            <ul><li>Put a blanched lettuce leaf in overnight and lift it out with the snails on it.</li></ul>
            <footer><p>Copyright and cookie notice that goes on for a while here</p></footer></body></html>"""
        text = " ".join(chat.page_parts(html))
        self.assertIn("Getting rid of pest snails", text)
        self.assertIn("Overfeeding is the main cause", text)
        self.assertIn("blanched lettuce leaf", text)
        for gone in ("menu items", "Copyright", "Short.", "var x"):
            self.assertNotIn(gone, text)

    def test_long_paragraphs_become_passages(self):
        cut = chat.passages(["A long sentence here. " * 100, "Short one, but long enough."])
        self.assertTrue(all(len(p) <= chat.PASSAGE_CHARS for p in cut))
        self.assertTrue(all(p.endswith(".") for p in cut), "split between sentences")
        self.assertEqual("Short one, but long enough.", cut[-1])
        self.assertEqual([], chat.passages(["Neon Tetra Water Temperature Requirements"]), "a heading is no answer")

    def test_the_best_passages_not_the_first(self):
        pages = [{"title": "Corydoras", "url": "https://a.org", "host": "a.org", "content": "snippet a", "passages": [
                     "Corydoras are peaceful catfish from South America, kept in groups of six or more.",
                     "Cookie notice: this site uses cookies to improve your experience.",
                     "When breeding, the female lays sticky eggs on the glass and on broad plant leaves."]},
                 {"title": "Other", "url": "https://b.org", "host": "b.org", "content": "snippet b",
                  "passages": ["Subscribe to our newsletter for weekly deals on aquarium gear."]}]
        best = chat.best_passages("corydoras breeding eggs", pages)
        self.assertIn("lays sticky eggs", best[0]["page"])
        self.assertNotIn("Cookie", best[0]["page"])
        self.assertNotIn("page", best[1], "nothing on the question: the snippet stays")
        self.assertNotIn("passages", best[0])
        self.assertEqual([], chat.bm25("q", []))

    def test_results_go_with_the_question(self):
        block = chat.results_block("snail issue", [{"title": "Snails", "url": "https://e.org/s", "host": "e.org",
                                                    "content": "snippet", "page": "Feed less."}])
        self.assertIn("[1] Snails (e.org)\nFeed less.", block)
        self.assertTrue(block.rstrip().endswith("My question: snail issue"))

    def test_only_public_hosts_are_read(self):
        for private in ("localhost", "127.0.0.1", "192.168.1.76", "10.0.0.1"):
            self.assertFalse(chat.public(private), private)
        self.assertEqual(chat.read_page({"url": "http://192.168.1.76:8090/x", "content": "c"}),
                         {"url": "http://192.168.1.76:8090/x", "content": "c"})


class Feedback(unittest.TestCase):
    def setUp(self):
        self.saved = chat.FEEDBACK, chat.HOME, chat.REVIEWED
        chat.HOME = tempfile.mkdtemp()
        chat.FEEDBACK = os.path.join(chat.HOME, "feedback.jsonl")
        chat.REVIEWED = os.path.join(chat.HOME, "reviewed.json")

    def tearDown(self):
        chat.FEEDBACK, chat.HOME, chat.REVIEWED = self.saved

    def test_wrong_answers_wait_until_looked_at(self):
        vote = lambda chat_id, n, good, at: json.dumps({"chat": chat_id, "n": n, "good": good, "at": at, "q": f"q{n}"})
        lines = [vote("a", 0, False, "2026-12-01"), vote("a", 1, False, "2026-12-02"), vote("a", 1, None, "2026-12-02"),
                 vote("b", 0, True, "2026-12-02"), vote("phone", "17.5", False, "2026-12-03")]
        self.assertEqual(["phone:17.5", "a:0"], [f["key"] for f in chat.to_review(lines)], "newest first; taken back or good: not")
        chat.reviewed("a:0")
        chat.reviewed("a:0")
        self.assertEqual(["phone:17.5"], [f["key"] for f in chat.to_review(lines)])

    def test_reminded_weekly_in_the_day(self):
        week, now = chat.REMIND_EVERY_S, 10 * chat.REMIND_EVERY_S
        self.assertTrue(chat.reminder_due(2, 0, now, 10))
        self.assertFalse(chat.reminder_due(0, 0, now, 10), "nothing waiting")
        self.assertFalse(chat.reminder_due(2, now - week + 60, now, 10), "reminded this week")
        self.assertFalse(chat.reminder_due(2, 0, now, 22), "not at night")

    def test_a_thumb_is_kept_and_logged(self):
        c = {"id": "abc", "messages": [
            {"role": "user", "content": "why is my water cloudy"},
            {"role": "assistant", "content": "A bacterial bloom.", "query": "aquarium cloudy water", "model": "m",
             "sources": [{"host": "your notes", "url": ""}, {"host": "fishlore.com", "url": "https://fishlore.com/x"}]}]}
        self.assertTrue(chat.feedback(c, 0, False))
        self.assertEqual("down", c["messages"][1]["feedback"])
        logged = json.loads(open(chat.FEEDBACK, encoding="utf-8").read())
        self.assertEqual(("why is my water cloudy", "aquarium cloudy water", ["fishlore.com"], False),
                         (logged["q"], logged["query"], logged["hosts"], logged["good"]))
        self.assertTrue(chat.feedback(c, 0, None))
        self.assertNotIn("feedback", c["messages"][1], "taken back")
        self.assertFalse(chat.feedback(c, 1, True), "no second answer")

    def test_node_told_it_was_wrong(self):
        chat._spoken["how tall is everest"] = {"query": "mount everest height", "hosts": ["bad.com"]}
        chat.heard_wrong("how tall is everest", "Nine kilometres.")
        chat.heard_wrong("something never searched", "Yes.")
        first, second = [json.loads(x) for x in open(chat.FEEDBACK, encoding="utf-8").read().splitlines()]
        self.assertEqual((False, "phone", "mount everest height", ["bad.com"], "Nine kilometres."),
                         (first["good"], first["chat"], first["query"], first["hosts"], first["answer"]))
        self.assertEqual([], second["hosts"])

    def test_thats_wrong(self):
        for said in ("That's wrong", "thats wrong, they lay eggs on the glass", "No, that's not right", "incorrect"):
            self.assertTrue(chat.WRONG.search(said), said)
        for said in ("what is wrong with my shrimp", "is it wrong to feed twice", "the right temperature"):
            self.assertFalse(chat.WRONG.search(said), said)

    def test_sites_marked_wrong_go_last(self):
        line = lambda good, *hosts: json.dumps({"good": good, "hosts": list(hosts)})
        lines = [line(False, "bad.com", "ok.com"), line(False, "bad.com"), line(True, "ok.com"), line(None, "x.com"), "junk"]
        self.assertEqual({"bad.com"}, chat.doubted_hosts(lines))
        vote = lambda n, good: json.dumps({"chat": "c", "n": n, "good": good, "hosts": ["bad.com"]})
        self.assertEqual({"bad.com"}, chat.doubted_hosts([vote(0, False), vote(1, False)]))
        self.assertEqual(set(), chat.doubted_hosts([vote(0, False), vote(1, False), vote(1, None)]), "taken back")
        self.assertEqual(set(), chat.doubted_hosts([vote(0, False), vote(1, False), vote(1, True)]), "changed to up")
        with open(chat.FEEDBACK, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        found = [{"title": t, "url": f"https://{t}/p", "content": ""} for t in ("bad.com", "ok.com")]
        self.assertEqual(["ok.com", "bad.com"], [r["host"] for r in chat.pick_results(found)])


class Cooling(unittest.TestCase):
    def test_the_cooling_stop_is_named(self):
        words = chat.failure_words(OSError("closed"), cooling=True, celsius=96)
        self.assertIn("paused its AI to cool down (the CPU reached 96 °C)", words)
        self.assertIn("under 70 °C", words)
        self.assertIn("did not answer: closed", chat.failure_words(OSError("closed"), cooling=False, celsius=60))


class Status(unittest.TestCase):
    def test_the_next_job(self):
        st = chat.tank_status(TANK, NOW)
        self.assertEqual({"watching": True, "risk": "building", "next": "Water change overdue", "late": True}, st)
        self.assertIsNone(chat.tank_status(None, NOW))


class Memory(unittest.TestCase):
    def test_new_facts_ignore_case_and_repeats(self):
        known = ["The owner has 6 neon tetras."]
        found = ["the owner has 6 neon tetras", "The heater is set to 26 °C.", "The heater is set to 26 °C!"]
        self.assertEqual(["The heater is set to 26 °C."], chat.new_facts(found, known))


class Paths(unittest.TestCase):
    def test_chat_ids_only(self):
        self.assertTrue(chat.chat_path("0123456789ab").endswith("0123456789ab.json"))
        for bad in ["../../etc/passwd", "0123456789ab/../x", "", "0123456789AB"]:
            with self.assertRaises(ValueError):
                chat.chat_path(bad)


if __name__ == "__main__":
    unittest.main()
