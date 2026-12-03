package dev.node01.afterlife

import dev.node01.afterlife.Assistant.parse
import dev.node01.afterlife.ClaudeSessions.State
import dev.node01.afterlife.ClaudeSessions.Summary
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate
import java.time.LocalDateTime
import kotlin.random.Random

class AssistantTest {

    private val min = 60_000L
    private val sec = 1_000L

    @Test
    fun understandsEnglish() {
        val cases = mapOf(
            "What time is it?" to Command.Time,
            "What's the date today" to Command.Date,
            "nepali date" to Command.Date,
            "Set a timer for 5 minutes" to Command.Timer(5 * min),
            "timer twenty five minutes" to Command.Timer(25 * min),
            "timer 90 seconds" to Command.Timer(90 * sec),
            "timer five" to Command.Timer(5 * min),
            "set a timer" to Command.Timer(null),
            "timer for an hour" to Command.Timer(60 * min),
            "start a focus session" to Command.Focus(Assistant.FOCUS_MS),
            "focus for 50 minutes" to Command.Focus(50 * min),
            "pomodoro" to Command.Focus(Assistant.FOCUS_MS),
            "cancel the timer" to Command.CancelTimer,
            "stop focus" to Command.CancelTimer,
            "clear the timer" to Command.CancelTimer,
            "Remind me in 10 minutes to stretch" to Command.Remind(10 * min, "stretch"),
            "remind me to drink water in half an hour" to Command.Remind(30 * min, "drink water"),
            "remind me to call mom" to Command.Note("call mom"),
            "take a note buy milk" to Command.Note("buy milk"),
            "Note: buy milk" to Command.Note("buy milk"),
            "remember to water the plants" to Command.Note("water the plants"),
            "what is Claude doing" to Command.ClaudeStatus,
            "what's cloud doing" to Command.ClaudeStatus,
            "how much do i have left on claude" to Command.SessionUsage,
            "go to sleep" to Command.Sleep,
            "good night" to Command.Sleep,
            "wake up" to Command.Wake,
            "okay" to Command.Dismiss,
            "dismiss" to Command.Dismiss,
            "thank you" to Command.Thanks,
            "help" to Command.Help,
            "what can you do" to Command.Help,
            "what's your address" to Command.Address,
            "speak Nepali" to Command.Language(Lang.NE),
            "english" to Command.Language(Lang.EN),
            "blah blah" to Command.Unknown,
            "" to Command.Unknown,
        )
        for ((said, expected) in cases) assertEquals(said, expected, parse(said))
    }

    @Test
    fun understandsNepali() {
        val cases = mapOf(
            "कति बज्यो" to Command.Time,
            "समय कति भयो" to Command.Time,
            "आज कति गते" to Command.Date,
            "पाँच मिनेटको टाइमर" to Command.Timer(5 * min),
            "१० मिनेटको टाइमर राख" to Command.Timer(10 * min),
            "टाइमर रद्द गर" to Command.CancelTimer,
            "फोकस" to Command.Focus(Assistant.FOCUS_MS),
            "दस मिनेटपछि पानी पिउन सम्झाउनु" to Command.Remind(10 * min, "पानी पिउन"),
            "नोट दूध किन्नु" to Command.Note("दूध किन्नु"),
            "क्लाउड के गर्दैछ" to Command.ClaudeStatus,
            "सुत" to Command.Sleep,
            "धन्यवाद" to Command.Thanks,
            "अंग्रेजीमा बोल" to Command.Language(Lang.EN),
            "नेपालीमा बोल" to Command.Language(Lang.NE),
        )
        for ((said, expected) in cases) assertEquals(said, expected, parse(said))
    }

    @Test
    fun understandsNepaliWrittenInEnglishLetters() {
        val cases = mapOf(
            "kati bajyo" to Command.Time,
            "aaja kati gate" to Command.Date,
            "paanch minute ko timer" to Command.Timer(5 * min),
            "dhanyabad" to Command.Thanks,
            "suta" to Command.Sleep,
            "madat" to Command.Help,
        )
        for ((said, expected) in cases) assertEquals(said, expected, parse(said))
        // Short words match whole words only.
        assertEquals("sut inside sutton", Command.Unknown, parse("sutton road"))
        assertEquals("gate inside navigate", Command.Unknown, parse("navigate home"))
        assertEquals(Command.Unknown, parse("blah"))
    }

    @Test
    fun thatsWrong() {
        for (said in listOf("that's wrong", "That is wrong!", "no, that's not right", "you got that wrong", "incorrect", "गलत भयो")) {
            assertEquals(said, Command.Wrong, parse(said))
        }
        // A question about something wrong is a question, and "right" alone is no complaint.
        assertNotEquals(Command.Wrong, parse("what is wrong with my shrimp"))
        assertNotEquals(Command.Wrong, parse("turn right"))
        val now = LocalDateTime.of(2026, 12, 3, 9, 0)
        assertEquals("Sorry about that. I've noted it.", Assistant.reply(Command.Wrong, Lang.EN, facts(now).copy(answered = true)))
        assertEquals("I haven't answered anything just now.", Assistant.reply(Command.Wrong, Lang.EN, facts(now)))
    }

    @Test
    fun answersAHearingCheck() {
        for (said in listOf("test", "testing", "can you hear me", "सुन्छौ")) {
            assertEquals(said, Command.Hello, parse(said))
        }
        // Hands-free: "Hey NODE, test" reaches the parser as "test".
        assertEquals(Command.Hello, parse(Assistant.wake("hey node test")!!))
        assertEquals("I can hear you!", Assistant.reply(Command.Hello, Lang.EN, facts(LocalDateTime.of(2026, 11, 10, 9, 0))))
        // Not in the middle of other words.
        assertEquals(Command.Unknown, parse("contested results"))
    }

    @Test
    fun greetsBack() {
        val cases = mapOf(
            "hello" to Greeting.HELLO,
            "hi" to Greeting.HELLO,
            "hey there" to Greeting.HELLO,
            "नमस्ते" to Greeting.HELLO,
            "namaste" to Greeting.HELLO,
            "good morning" to Greeting.MORNING,
            "morning" to Greeting.MORNING,
            "शुभ प्रभात" to Greeting.MORNING,
            "good afternoon" to Greeting.AFTERNOON,
            "good evening buddy" to Greeting.EVENING,
            "शुभ साँझ" to Greeting.EVENING,
            "nice to meet you" to Greeting.NICE,
            "good to see you" to Greeting.NICE,
            "nice to see you" to Greeting.NICE,
            "I'm back" to Greeting.BACK,
            "how are you" to Greeting.HOW_ARE_YOU,
            "what's up" to Greeting.HOW_ARE_YOU,
            "तपाईंलाई कस्तो छ" to Greeting.HOW_ARE_YOU,
            "I'm fine" to Greeting.FINE,
            "doing well thanks" to Greeting.FINE,
            "म ठिक छु" to Greeting.FINE,
            "what's your name" to Greeting.NAME,
            "who are you" to Greeting.NAME,
            "bye" to Greeting.BYE,
            "see you later" to Greeting.BYE,
        )
        for ((said, kind) in cases) assertEquals(said, Command.Greet(kind), parse(said))
        // A command wins over the greeting around it.
        assertEquals(Command.Time, parse("hi, what time is it"))
        assertEquals(Command.Date, parse("good morning, what's the date today"))
        // "Good night" still puts it to sleep, and "ठिक छ" (OK) still dismisses.
        assertEquals(Command.Sleep, parse("good night"))
        assertEquals(Command.Dismiss, parse("ठिक छ"))
        // Not inside other words.
        assertEquals(Command.Unknown, parse("this is a high shelf"))
        assertEquals(Command.Unknown, parse("they lobbied"))
    }

    @Test
    fun greetsBackInKind() {
        // In kind, whatever the clock says: "good morning" at ten at night is still answered.
        val late = facts(LocalDateTime.of(2026, 11, 12, 22, 4))
        assertEquals("Good morning!", Assistant.reply(parse("good morning"), Lang.EN, late))
        assertEquals("Good afternoon!", Assistant.reply(parse("good afternoon"), Lang.EN, late))
        assertEquals("Good evening!", Assistant.reply(parse("good evening"), Lang.EN, late))
        assertEquals("शुभ प्रभात!", Assistant.reply(parse("शुभ प्रभात"), Lang.NE, late))
        assertEquals("Nice to see you too!", Assistant.reply(parse("nice to meet you"), Lang.EN, late))
        assertEquals("Welcome back!", Assistant.reply(parse("I'm back"), Lang.EN, late))
        assertEquals("I'm good, thanks! How are you?", Assistant.reply(Command.Greet(Greeting.HOW_ARE_YOU), Lang.EN, facts(LocalDateTime.of(2026, 11, 12, 9, 0))))
    }

    @Test
    fun handsFreeNeedsNoNameWhileYouFaceIt() {
        // Facing NODE: a command or a greeting is enough.
        assertEquals("what time is it", Assistant.handsFree("what time is it", facing = true))
        assertEquals("hello", Assistant.handsFree("hello", facing = true))
        // Talk that is not for it is never answered.
        assertNull(Assistant.handsFree("I'll call you back after lunch", facing = true))
        // Not facing it: only with its name.
        assertNull(Assistant.handsFree("what time is it", facing = false))
        assertEquals("what time is it", Assistant.handsFree("hey buddy what time is it", facing = false))
        // Its name on its own is a hello, in the language it was said in.
        assertEquals("hello", Assistant.handsFree("hey buddy", facing = false))
        assertEquals(Command.Greet(Greeting.HELLO), parse(Assistant.handsFree("हे बडी", facing = false)!!))
        // "Pookie" anywhere in the sentence, not facing it.
        assertEquals("hello", Assistant.handsFree("hi pookiee", facing = false))
        assertEquals(
            "when is barcelona next match pookie",
            Assistant.handsFree("when is barcelona next match pookie", facing = false),
        )
        assertNull(Assistant.handsFree("my bookie called", facing = false))
        // As Vosk hears it, which has no "Pookie".
        assertEquals("hello", Assistant.handsFree("hey booking", facing = false))
        assertEquals("what time is it", Assistant.handsFree("hi poking what time is it", facing = false))
        assertEquals("what time is it", Assistant.handsFree("pooky what time is it", facing = false))
        assertEquals(
            "when his barcelona next match pokey",
            Assistant.handsFree("when his barcelona next match pokey", facing = false),
        )
        assertNull(Assistant.handsFree("booking a flight for friday", facing = false))
        assertNull(Assistant.handsFree("stop poking me", facing = false))
    }

    @Test
    fun hearsItsName() {
        assertEquals("what time is it", Assistant.wake("Hey NODE, what time is it?"))
        assertEquals("what time is it", Assistant.wake("Hey Buddy, what time is it?"))
        assertEquals("test", Assistant.wake("hey body test"))
        assertEquals("", Assistant.wake("ok buddy"))
        assertEquals("what's the date", Assistant.wake("buddy what's the date"))
        assertEquals("कति बज्यो", Assistant.wake("हे बडी कति बज्यो"))
        assertEquals("what time is it", Assistant.wake("hey nod what time is it"))
        assertEquals("what time is it", Assistant.wake("hey no what time is it"))
        assertEquals("test", Assistant.wake("hello know test"))
        assertEquals("set a timer for 5 minutes", Assistant.wake("ok node set a timer for 5 minutes"))
        assertEquals("", Assistant.wake("hey node"))
        assertEquals("what's the date", Assistant.wake("node what's the date"))
        assertEquals("so um what time is it", Assistant.wake("hey node so um what time is it"))
        assertEquals("कति बज्यो", Assistant.wake("हे नोड कति बज्यो"))
        assertEquals("", Assistant.wake("नोड"))
    }

    @Test
    fun ignoresEverythingElse() {
        for (s in listOf("what time is it", "take a note buy milk", "note: call mom", "the nodes are down",
            "everybody hey", "somebody told me", "my buddy is here",
            "anode", "nodejs is slow", "", "कति बज्यो")) {
            assertEquals(s, null, Assistant.wake(s))
        }
    }

    @Test
    fun nepaliIsIsNotSix() {
        // "छ" means "is" as well as six: without a unit it is never a length of time.
        assertEquals(Command.Note("पानी पिउनु छ भनेर"), parse("पानी पिउनु छ भनेर सम्झाउ"))
        assertEquals(6 * min, Assistant.duration("छ मिनेट"))
    }

    @Test
    fun tellsTheLanguagesApart() {
        assertEquals(Lang.EN, Assistant.langOf("what time is it"))
        assertEquals(Lang.NE, Assistant.langOf("कति बज्यो"))
        assertEquals(Lang.NE, Assistant.langOf("Claude के गर्दैछ"))
    }

    @Test
    fun saysTheTime() {
        val afternoon = facts(LocalDateTime.of(2026, 11, 10, 15, 45))
        assertEquals("It's 3:45 PM.", Assistant.reply(Command.Time, Lang.EN, afternoon))
        assertEquals("अहिले दिउँसो ३:४५ बजेको छ।", Assistant.reply(Command.Time, Lang.NE, afternoon))
        val morning = facts(LocalDateTime.of(2026, 11, 10, 7, 5))
        assertEquals("अहिले बिहान ७:०५ बजेको छ।", Assistant.reply(Command.Time, Lang.NE, morning))
    }

    @Test
    fun saysTheDateInBothCalendars() {
        val f = facts(LocalDateTime.of(2026, 11, 10, 9, 0))
        val bs = Bs.fromAd(LocalDate.of(2026, 11, 10))!!
        assertEquals(2083, bs.year)
        assertEquals("10 November 2026 is in Kartik", 7, bs.month)
        assertEquals(
            "Tuesday, November 10. In Bikram Sambat, Kartik ${bs.day}, 2083.",
            Assistant.reply(Command.Date, Lang.EN, f),
        )
        assertEquals("आज २०८३ कार्तिक ${Bs.neDigits(bs.day)} गते, मंगलबार।", Assistant.reply(Command.Date, Lang.NE, f))
    }

    @Test
    fun answersAboutClaude() {
        val base = facts(LocalDateTime.of(2026, 11, 10, 9, 0))
        assertEquals("No Claude sessions right now.", Assistant.reply(Command.ClaudeStatus, Lang.EN, base))
        // Never which project: the answer is shown on screen.
        assertEquals(
            "Claude needs you. And 1 more.",
            Assistant.reply(Command.ClaudeStatus, Lang.EN, base.copy(claude = Summary(State.NEEDS_YOU, "node01", 1, false))),
        )
        assertEquals(
            "Claude काम गर्दैछ।",
            Assistant.reply(Command.ClaudeStatus, Lang.NE, base.copy(claude = Summary(State.WORKING, "node01", 0, false))),
        )
        for (state in State.entries) {
            for (lang in Lang.entries) {
                val said = Assistant.reply(Command.ClaudeStatus, lang, base.copy(claude = Summary(state, "node01", 0, false)))
                assertFalse("$state $lang: $said", "node01" in said)
            }
        }
    }

    @Test
    fun aLengthOfTimeIsNotAClockTime() {
        // "for 5 minutes" is how long, not when: it was being heard as five o'clock.
        assertEquals(Command.Remind(5 * min, "stretch"), parse("remind me to stretch for 5 minutes"))
        assertEquals(Command.Remind(120 * min, "call her"), parse("remind me to call her for 2 hours"))
        // An alarm still reads "for" as the hour, because no length follows it.
        assertEquals(Command.Alarm(6, 30, true), parse("set an alarm for 6:30 am"))
        assertEquals(Command.Timer(5 * min), parse("set a timer for 5 minutes"))
    }

    @Test
    fun aWordThatMerelyContainsDieIsNotADice() {
        assertEquals(Command.Unknown, parse("did you see the ladies"))
        assertEquals(Command.Dice(6), parse("roll a die"))
    }

    @Test
    fun understandsAClockTime() {
        assertEquals(Command.RemindAt(5, 30, false, "call mom"), parse("remind me at 5:30 to call mom"))
        assertEquals(Command.RemindAt(17, 30, true, "call mom"), parse("remind me at 5:30 pm to call mom"))
        assertEquals(Command.RemindAt(7, 0, false, "stretch"), parse("remind me at 7 to stretch"))
        assertEquals(Command.RemindAt(20, 15, true, "Reminder"), parse("remind me at 20:15"))
        assertEquals(Command.RemindAt(0, 30, true, "Reminder"), parse("remind me at 00:30"))
        // Noon and midnight, where the 12 has to flip.
        assertEquals(Command.RemindAt(12, 0, true, "lunch"), parse("remind me at 12 pm about lunch"))
        assertEquals(Command.RemindAt(0, 0, true, "Reminder"), parse("remind me at 12 am"))
        // Nepali, in both scripts, and romanized.
        assertEquals(Command.RemindAt(5, 0, false, "पानी पिउन"), parse("५ बजे पानी पिउन सम्झाउनु"))
        assertEquals(Command.RemindAt(5, 30, false, "पानी पिउन"), parse("पाँच:३० बजे पानी पिउन सम्झाउनु"))
        assertEquals(Command.RemindAt(7, 0, false, "Reminder"), parse("saat baje samjhau"))
        // Still a relative reminder when no clock time is named.
        assertEquals(Command.Remind(10 * min, "stretch"), parse("remind me in 10 minutes to stretch"))
        // "at the gym" is not a time.
        assertEquals(Command.Note("meet her at the gym"), parse("remind me to meet her at the gym"))
    }

    @Test
    fun stopwatchVolumeAndSinging() {
        val f = facts(LocalDateTime.of(2026, 11, 10, 9, 0))
        assertEquals(Command.StopwatchStart, parse("start a stopwatch"))
        assertEquals(Command.StopwatchRead, parse("how long"))
        assertEquals(Command.Volume(true), parse("louder"))
        assertEquals(Command.Volume(false), parse("quieter"))
        assertEquals(Command.Volume(false), parse("quiet down"))
        assertEquals(Command.Quiet(true), parse("quiet"))
        assertEquals(Command.Quiet(true), parse("be quiet"))
        assertEquals(Command.Quiet(true), parse("silent mode"))
        assertEquals(Command.Quiet(true), parse("mute"))
        assertEquals(Command.Quiet(true), parse("quite"))
        assertEquals(Command.Quiet(true), parse("be quite"))
        assertNotEquals(Command.Quiet(true), parse("it's quite late"))
        assertEquals(Command.Quiet(false), parse("unmute"))
        assertEquals(Command.Quiet(false), parse("you can talk now"))
        assertEquals(Command.Sing, parse("sing me a song"))

        assertEquals("No stopwatch is running.", Assistant.reply(Command.StopwatchRead, Lang.EN, f))
        assertEquals(
            "1 minute 30 seconds.",
            Assistant.reply(Command.StopwatchRead, Lang.EN, f.copy(stopwatchMs = 90 * sec)),
        )
        assertEquals("५ मिनेट भयो।", Assistant.reply(Command.StopwatchRead, Lang.NE, f.copy(stopwatchMs = 5 * min)))

        // A stopwatch counts up and is not a timer, however alike they sound.
        assertEquals(Command.Timer(5 * min), parse("set a timer for 5 minutes"))
    }

    @Test
    fun askingForSomethingInALanguageDoesNotSwitchToIt() {
        // Answering a question must never change a setting: "in english" is
        // how you ask for something to be put into a language, not how you
        // ask NODE to change over.
        assertEquals(Command.Unknown, parse("what's mangsir 26 in english"))
        assertEquals(Command.Unknown, parse("how do you write this in nepali"))
        // The real switch still works, in both languages.
        assertEquals(Command.Language(Lang.EN), parse("speak english"))
        assertEquals(Command.Language(Lang.EN), parse("english"))
        assertEquals(Command.Language(Lang.NE), parse("switch to nepali"))
        assertEquals(Command.Language(Lang.NE), parse("नेपालीमा बोल"))
        assertEquals(Command.Language(Lang.EN), parse("अंग्रेजीमा बोल"))
    }

    @Test
    fun echoesAndSpells() {
        val f = facts(LocalDateTime.of(2026, 11, 10, 9, 0))
        assertEquals(Command.Echo("you're a good robot"), parse("say you're a good robot"))
        assertEquals(Command.Echo("hello"), parse("repeat after me hello"))
        // What follows is words, not an instruction: this does not go to sleep.
        assertEquals(Command.Echo("go to sleep"), parse("say go to sleep"))
        assertEquals("go to sleep", Assistant.reply(parse("say go to sleep"), Lang.EN, f))
        assertEquals(Command.Echo("नमस्ते"), parse("नमस्ते भन"))
        // Nepali asks for things the same way round, so a real request wins.
        assertEquals(Command.Time, parse("समय भन"))
        assertEquals(Command.Time, parse("कति बज्यो भन"))
        assertEquals(Command.ClaudeStatus, parse("Claude के गर्दैछ भन"))

        assertEquals(Command.Spell("kathmandu"), parse("spell kathmandu"))
        assertEquals("N O D E", Assistant.reply(Command.Spell("node"), Lang.EN, f))
        assertEquals("H I  T H E R E", Assistant.reply(Command.Spell("hi there"), Lang.EN, f))

        // "say" with nothing after it is not an echo, and a question is not one either.
        assertEquals(Command.Unknown, parse("say"))
        assertEquals(Command.Unknown, parse("what did you say"))
    }

    @Test
    fun flipsCoinsAndRollsDice() {
        assertEquals(Command.Coin, parse("flip a coin"))
        assertEquals(Command.Coin, parse("heads or tails"))
        assertEquals(Command.Dice(6), parse("roll a dice"))
        assertEquals(Command.Dice(20), parse("roll a 20 sided dice"))
        assertEquals(Command.Pick(1, 10), parse("pick a number between 1 and 10"))
        assertEquals(Command.Pick(1, 10), parse("pick a number"))
        assertEquals(Command.Pick(50, 100), parse("pick a number between 50 and 100"))

        // Seeded, so the answers are checkable rather than merely plausible.
        val f = facts(LocalDateTime.of(2026, 11, 10, 9, 0))
        for (seed in 1L..50L) {
            val seeded = f.copy(random = Random(seed))
            assertTrue(Assistant.reply(Command.Coin, Lang.EN, seeded) in setOf("Heads.", "Tails."))
            val rolled = Assistant.reply(Command.Dice(6), Lang.EN, seeded).removePrefix("You rolled a ").removeSuffix(".")
            assertTrue(rolled, rolled.toInt() in 1..6)
            val picked = Assistant.reply(Command.Pick(1, 10), Lang.EN, seeded).removeSuffix(".")
            assertTrue(picked, picked.toInt() in 1..10)
        }
        // Nonsense asked for out loud still answers something sane.
        assertTrue(Assistant.reply(Command.Dice(1), Lang.EN, f.copy(random = Random(1))).isNotBlank())
        assertEquals("7.", Assistant.reply(Command.Pick(7, 7), Lang.EN, f))
        assertTrue(Assistant.reply(Command.Pick(10, 1), Lang.EN, f).removeSuffix(".").toInt() in 1..10)
    }

    @Test
    fun convertsUnits() {
        val f = facts(LocalDateTime.of(2026, 11, 10, 9, 0))
        assertEquals(Measure.MILE, (parse("10 km in miles") as Command.Convert).to)
        assertEquals(6.21371, (parse("10 km in miles") as Command.Convert).value, 0.0001)
        // The unit beside the number is what you have, wherever the other one sits.
        assertEquals(154.32, (parse("how many pounds is 70 kilos") as Command.Convert).value, 0.01)
        // No target named: the pair's other half.
        assertEquals(Measure.KM, (parse("5 miles") as Command.Convert).to)
        assertEquals(68.0, (parse("20 degrees celsius in fahrenheit") as Command.Convert).value, 0.001)
        assertEquals(100.0, (parse("212 fahrenheit in celsius") as Command.Convert).value, 0.001)
        // Rupees are pegged, so this needs no network and cannot go stale.
        assertEquals(1000.0, (parse("1600 nepali rupees in indian") as Command.Convert).value, 0.001)
        assertEquals(160.0, (parse("100 indian rupees") as Command.Convert).value, 0.001)

        assertEquals("That's 6.21 miles.", Assistant.reply(parse("10 km in miles"), Lang.EN, f))
        assertEquals("६.२१ माइल हुन्छ।", Assistant.reply(parse("10 km in miles"), Lang.NE, f))
        // A sentence with no number is not a conversion.
        assertEquals(Command.Unknown, parse("miles and miles"))
    }

    @Test
    fun doesArithmeticWrittenInSymbols() {
        // What the speech recognizer actually returns: "5 + 5", not "five plus five".
        assertEquals(Command.Calc(10.0), parse("5 + 5"))
        assertEquals(Command.Calc(10.0), parse("5+5"))
        assertEquals(Command.Calc(10.0), parse("what's 5 + 5"))
        assertEquals(Command.Calc(7.0), parse("10 - 3"))
        assertEquals(Command.Calc(7.0), parse("10-3"))
        assertEquals(Command.Calc(391.0), parse("17 x 23"))
        assertEquals(Command.Calc(12.0), parse("3 × 4"))
        assertEquals(Command.Calc(5.0), parse("10 / 2"))
        assertEquals(Command.Calc(25.0), parse("100 ÷ 4"))
        // A hyphen inside a word still joins it rather than subtracting.
        assertEquals(Command.Timer(25 * min), parse("twenty-five minutes timer"))
        assertEquals(Command.Remind(25 * min, "stretch"), parse("remind me in twenty-five minutes to stretch"))
    }

    @Test
    fun doesArithmetic() {
        val f = facts(LocalDateTime.of(2026, 11, 10, 9, 0))
        assertEquals(Command.Calc(391.0), parse("what's 17 times 23"))
        assertEquals(Command.Calc(360.0), parse("15% of 2400"))
        assertEquals(Command.Calc(360.0), parse("what is 15 percent of 2400"))
        assertEquals(Command.Calc(8.0), parse("5 plus 3"))
        assertEquals(Command.Calc(25.0), parse("100 divided by 4"))
        assertEquals(Command.Calc(5.0), parse("seven minus two"))
        assertEquals(Command.Calc(75.0), parse("twenty five times three"))
        assertEquals(Command.Calc(15.0), parse("१० जोड ५"))

        assertEquals("That's 391.", Assistant.reply(Command.Calc(391.0), Lang.EN, f))
        assertEquals("That's 2.5.", Assistant.reply(Command.Calc(2.5), Lang.EN, f))
        assertEquals("३९१ हुन्छ।", Assistant.reply(Command.Calc(391.0), Lang.NE, f))
        assertTrue(Assistant.reply(Command.Calc(Double.NaN), Lang.EN, f).contains("divide by zero"))
        assertEquals(Command.Calc(Double.NaN).result.isNaN(), (parse("10 divided by 0") as Command.Calc).result.isNaN())

        // Asking the time is still the time, even though "times" contains it.
        assertEquals(Command.Time, parse("what time is it"))
        assertEquals(Command.Unknown, parse("17 and 23"))
    }

    @Test
    fun givesTheMorningsOneLine() {
        val now = LocalDateTime.of(2026, 11, 10, 7, 5)
        val bs = Bs.fromAd(LocalDate.of(2026, 11, 10))!!
        assertEquals(
            "It's 7:05 AM. Kartik ${bs.day}. 18 degrees, rain. one thing waiting.",
            Assistant.briefing(now, 1, Lang.EN, "18 degrees, rain"),
        )
        // A quiet morning, with no weather and nothing waiting, is a short sentence.
        assertEquals("It's 7:05 AM. Kartik ${bs.day}.", Assistant.briefing(now, 0, Lang.EN, null))
        assertTrue(Assistant.briefing(now, 3, Lang.EN, null).endsWith("3 things waiting."))
        val ne = Assistant.briefing(now, 2, Lang.NE, "१८ डिग्री, पानी परेको")
        assertTrue(ne, ne.startsWith("अहिले बिहान ७:०५ बजे"))
        assertTrue(ne, ne.endsWith("२ वटा कुरा पर्खिरहेको छ।"))
    }

    @Test
    fun understandsARepeatingNudge() {
        assertEquals(Command.RemindEvery(45 * min, "stretch"), parse("remind me to stretch every 45 minutes"))
        assertEquals(Command.RemindEvery(60 * min, "drink water"), parse("remind me to drink water every hour"))
        assertEquals(Command.RemindEvery(30 * min, "look away"), parse("remind me every 30 minutes to look away"))
        assertEquals(Command.RemindEvery(20 * min, "पानी पिउन"), parse("हरेक २० मिनेटमा पानी पिउन सम्झाउनु"))
        // Nothing absurd: a nudge is never oftener than once a minute.
        assertEquals(60 * sec, (parse("remind me to blink every 5 seconds") as Command.RemindEvery).everyMs)
        // A one-off reminder is still a one-off.
        assertEquals(Command.Remind(10 * min, "stretch"), parse("remind me in 10 minutes to stretch"))

        val f = facts(LocalDateTime.of(2026, 11, 10, 9, 0))
        assertEquals(
            "OK. Every 45 minutes while you're here: stretch.",
            Assistant.reply(Command.RemindEvery(45 * min, "stretch"), Lang.EN, f),
        )
        assertTrue(Assistant.reply(Command.RemindEvery(45 * min, "स्ट्रेच"), Lang.NE, f).contains("हरेक ४५ मिनेट"))
    }

    @Test
    fun understandsAnAlarm() {
        assertEquals(Command.Alarm(7, 0, false), parse("wake me at 7"))
        assertEquals(Command.Alarm(6, 30, true), parse("set an alarm for 6:30 am"))
        assertEquals(Command.Alarm(7, 0, false), parse("७ बजे उठाउ"))
        // "Wake up" with no hour is still just waking it up, and the time is still the time.
        assertEquals(Command.Wake, parse("wake up"))
        assertEquals(Command.Time, parse("कति बज्यो"))
        // An alarm with no hour at all is not an alarm.
        assertEquals(Command.Wake, parse("wake me"))

        val f = facts(LocalDateTime.of(2026, 11, 10, 9, 0))
        // Same rule as a reminder: a bare 7, heard at nine in the morning, is this evening.
        assertEquals(
            "Alarm set for 7:00 PM. Tap me to turn it off.",
            Assistant.reply(Command.Alarm(7, 0, false), Lang.EN, f),
        )
        // Say "am" for the morning, and it is tomorrow's -- and says so.
        assertEquals(
            "Alarm set for tomorrow at 7:00 AM. Tap me to turn it off.",
            Assistant.reply(Command.Alarm(7, 0, true), Lang.EN, f),
        )
        assertTrue(Assistant.reply(Command.Alarm(7, 0, true), Lang.NE, f).startsWith("भोलि बिहान ७:०० बजे"))
        assertEquals("Wake up!", Assistant.wakeUp(Lang.EN))
    }

    @Test
    fun picksTheNextTimeTheClockReadsThat() {
        val morning = LocalDateTime.of(2026, 11, 10, 9, 0)
        // Said without am or pm, the sooner reading wins: 5 in the morning means this evening.
        assertEquals(LocalDateTime.of(2026, 11, 10, 17, 0), Assistant.dueAt(morning, 5, 0, exact = false))
        // Before either: this morning.
        assertEquals(
            LocalDateTime.of(2026, 11, 10, 5, 0),
            Assistant.dueAt(LocalDateTime.of(2026, 11, 10, 3, 0), 5, 0, exact = false),
        )
        // After both: tomorrow morning.
        assertEquals(
            LocalDateTime.of(2026, 11, 11, 5, 0),
            Assistant.dueAt(LocalDateTime.of(2026, 11, 10, 18, 0), 5, 0, exact = false),
        )
        // Said exactly: that hour, today if it is still coming.
        assertEquals(LocalDateTime.of(2026, 11, 10, 17, 30), Assistant.dueAt(morning, 17, 30, exact = true))
        assertEquals(
            LocalDateTime.of(2026, 11, 11, 8, 0),
            Assistant.dueAt(morning, 8, 0, exact = true),
        )
    }

    @Test
    fun confirmsAClockReminderInBothLanguages() {
        val f = facts(LocalDateTime.of(2026, 11, 10, 9, 0))
        assertEquals(
            "OK. At 5:30 PM, I'll remind you: call mom.",
            Assistant.reply(Command.RemindAt(5, 30, false, "call mom"), Lang.EN, f),
        )
        assertEquals(
            "हुन्छ, बेलुका ५:३० बजे सम्झाउँछु: फोन गर्न।",
            Assistant.reply(Command.RemindAt(5, 30, false, "फोन गर्न"), Lang.NE, f),
        )
        assertEquals("5:30 PM", Assistant.clockEn(17, 30))
        assertEquals("12:00 AM", Assistant.clockEn(0, 0))
        assertEquals("बिहान ९:०५", Assistant.clockNe(9, 5))
    }

    @Test
    fun answersAboutTheSessionWindow() {
        val base = facts(LocalDateTime.of(2026, 11, 10, 9, 0))
        assertEquals(Command.SessionUsage, Assistant.parse("how much of my session is left"))
        assertEquals(Command.SessionUsage, Assistant.parse("when does my claude session reset"))
        assertEquals(Command.SessionUsage, Assistant.parse("what's my usage"))
        // Asking what Claude is doing is still that, not the window.
        assertEquals(Command.ClaudeStatus, Assistant.parse("what is claude doing"))

        assertTrue(Assistant.reply(Command.SessionUsage, Lang.EN, base).startsWith("I haven't been told"))
        assertEquals(
            "Your session is 80% used. It resets in 2 hours 10 minutes.",
            Assistant.reply(Command.SessionUsage, Lang.EN, base.copy(usagePercent = 80, usageResetsInMs = 130 * min)),
        )
        // No reset time known: the percentage alone, with no dangling sentence.
        assertEquals(
            "Your session is 42% used.",
            Assistant.reply(Command.SessionUsage, Lang.EN, base.copy(usagePercent = 42)),
        )
        assertEquals(
            "तपाईंको सेसन ४२% प्रयोग भयो।",
            Assistant.reply(Command.SessionUsage, Lang.NE, base.copy(usagePercent = 42)),
        )
    }

    @Test
    fun warnsOnceAtEachUsageMark() {
        assertEquals(0, Assistant.usagePassed(0))
        assertEquals(0, Assistant.usagePassed(79))
        assertEquals(80, Assistant.usagePassed(80))
        assertEquals(80, Assistant.usagePassed(94))
        assertEquals(95, Assistant.usagePassed(95))
        assertEquals(95, Assistant.usagePassed(100))
        assertEquals("Session 95% used.", Assistant.usageWarning(95, Lang.EN))
        assertEquals("सेसन ८०% प्रयोग भयो।", Assistant.usageWarning(80, Lang.NE))
    }

    @Test
    fun confirmsWhatItDid() {
        val f = facts(LocalDateTime.of(2026, 11, 10, 9, 0))
        assertEquals("Timer set for 5 minutes.", Assistant.reply(Command.Timer(5 * min), Lang.EN, f))
        assertEquals("५ मिनेटको टाइमर राखेँ।", Assistant.reply(Command.Timer(5 * min), Lang.NE, f))
        assertEquals("There's nothing to cancel.", Assistant.reply(Command.CancelTimer, Lang.EN, f))
        assertEquals("Cancelled.", Assistant.reply(Command.CancelTimer, Lang.EN, f.copy(timerRunning = true)))
        assertEquals(
            "OK. In 10 minutes, I'll remind you: stretch.",
            Assistant.reply(Command.Remind(10 * min, "stretch"), Lang.EN, f),
        )
        assertTrue(Assistant.reply(Command.Unknown, Lang.EN, f).startsWith("Sorry"))
    }

    @Test
    fun durations() {
        assertEquals("1 minute 30 seconds", Assistant.durationEn(90 * sec))
        assertEquals("1 hour 30 minutes", Assistant.durationEn(90 * min))
        assertEquals("२५ मिनेट", Assistant.durationNe(25 * min))
        assertEquals(30 * min, Assistant.duration("half an hour"))
        assertEquals(null, Assistant.duration("a timer please"))
    }

    @Test
    fun newsAndWeatherAreLookedUp() {
        assertEquals(Command.News(null), Assistant.parse("what's the news"))
        assertEquals(Command.News(null), Assistant.parse("read me the headlines"))
        assertEquals(Command.News("cricket"), Assistant.parse("any news about cricket?"))
        assertEquals(Command.ClaudeStatus, Assistant.parse("any news from claude"))
        assertEquals(Command.Weather(tomorrow = true), Assistant.parse("will it rain tomorrow"))
        assertEquals(Command.Weather(tomorrow = false), Assistant.parse("what's the weather today"))
        assertEquals(Command.Weather(tomorrow = false), Assistant.parse("do I need an umbrella"))
        assertEquals(Command.Weather(tomorrow = true), Assistant.parse("भोलि मौसम कस्तो छ"))
        assertEquals("not the weather", Command.Unknown, Assistant.parse("my coffee is cold"))
        assertEquals("rain inside a word", Command.Unknown, Assistant.parse("I missed the train"))
        assertEquals(Command.Convert(68.0, Measure.F), Assistant.parse("20 celsius in fahrenheit"))
        assertEquals(
            "Here's the news. Nepal win the series. Is it over? Rain due.",
            Assistant.headlines(listOf("Nepal win the series", "Is it over?", "Rain due", "A fourth")),
        )
    }

    @Test
    fun twoRequestsInOneSentence() {
        assertEquals(
            listOf("Set a timer for 10 minutes", "remind me at 5 pm to call mum"),
            Assistant.split("Set a timer for 10 minutes and remind me at 5 pm to call mum"),
        )
        assertEquals(listOf("what time is it", "what's the date?"), Assistant.split("what time is it, and what's the date?"))
        assertEquals(listOf("take a note buy milk", "tell me the time"), Assistant.split("take a note buy milk and then tell me the time"))
        // One request with "and" inside it stays whole.
        assertNull(Assistant.split("remind me to call dad and wish him good night"))
        assertNull(Assistant.split("remind me in an hour to call dad and tell him good night"))
        assertNull(Assistant.split("take a note buy eggs and milk"))
        assertNull(Assistant.split("what time is it"))
        assertNull("the news is looked up, one at a time", Assistant.split("what time is it and what's the news"))
    }

    @Test
    fun aquariumJobsSaidDone() {
        assertEquals(Command.TankDone(Tank.Job.FEED), parse("I fed the fish"))
        assertEquals(Command.TankDone(Tank.Job.FEED), parse("just fed them"))
        assertEquals(Command.TankDone(Tank.Job.WATER_CHANGE), parse("water change done"))
        assertEquals(Command.TankDone(Tank.Job.WATER_CHANGE), parse("I changed the water"))
        assertEquals(Command.TankDone(Tank.Job.FILTER), parse("cleaned the filter"))
        assertEquals(Command.TankDone(Tank.Job.TRIM), parse("I trimmed the plants"))
        assertEquals(Command.TankDone(Tank.Job.FERTILIZE), parse("added fertilizer"))
        assertEquals(Command.TankDone(Tank.Job.FEED), parse("माछालाई खाना दिएँ"))
    }

    @Test
    fun aquariumQuestions() {
        assertEquals(Command.TankLast(Tank.Job.WATER_CHANGE), parse("when did I last change the water"))
        assertEquals("asks, does not log", Command.TankLast(Tank.Job.FEED), parse("did I feed the fish today"))
        assertEquals(Command.TankLast(Tank.Job.FEED), parse("how long since I fed the fish"))
        assertEquals(Command.TankStatus, parse("how is the tank"))
        assertEquals(Command.TankStatus, parse("are the fish ok"))
        assertEquals("a question, not a feeding", Command.TankStatus, parse("should I feed the fish"))
        assertEquals("the tank's, not the weather's", Command.TankStatus, parse("what's the tank temperature"))
        assertEquals(Command.TankStatus, parse("माछा कस्तो छ"))
    }

    @Test
    fun notTheAquarium() {
        assertEquals(Command.Unknown, parse("I cleaned my room"))
        assertEquals(Command.Unknown, parse("I'm fed up"))
        assertTrue(parse("remind me in 10 minutes to feed the fish") is Command.Remind)
        assertTrue(parse("set a timer for 5 minutes") is Command.Timer)
        assertEquals(Command.StopwatchRead, parse("how long"))
    }

    @Test
    fun aquariumReplies() {
        val now = LocalDateTime.of(2026, 11, 26, 18, 0)
        val f = facts(now)
        val ms = f.nowMs
        val fed = Tank.start(ms - 10 * Tank.DAY_MS).done(Tank.Job.FEED, ms - 2 * 3_600_000L)
        assertEquals("Noted: fish fed.", Assistant.reply(Command.TankDone(Tank.Job.FEED), Lang.EN, f))
        assertTrue(
            Assistant.reply(Command.TankDone(Tank.Job.FEED), Lang.EN, f.copy(tank = fed)).startsWith("Noted, but they were already fed at 4:00 PM"),
        )
        assertEquals(
            "Noted: changed the water. Next in 7 days.",
            Assistant.reply(Command.TankDone(Tank.Job.WATER_CHANGE), Lang.EN, f.copy(tank = fed)),
        )
        assertEquals("You last fed the fish 2 hours ago.", Assistant.reply(Command.TankLast(Tank.Job.FEED), Lang.EN, f.copy(tank = fed)))
        assertTrue(Assistant.reply(Command.TankLast(Tank.Job.FILTER), Lang.EN, f.copy(tank = fed)).startsWith("I have no record"))
        assertTrue(Assistant.reply(Command.TankStatus, Lang.EN, f.copy(tank = fed)).contains("Time for a water change."))
    }

    private fun facts(now: LocalDateTime) =
        Assistant.Facts(now = now, claude = null, timerRunning = false, noteDue = false, address = null)

    @Test
    fun allowOrDenyTakesOnlyAWholeSentenceAnswer() {
        for (yes in listOf("Allow", "yes", "Yes, allow it.", "go ahead", "approve", "हो")) assertEquals(yes, true, Assistant.allowOrDeny(yes))
        for (no in listOf("Deny", "no", "No, don't.", "don't do it", "होइन", "नगर")) assertEquals(no, false, Assistant.allowOrDeny(no))
        // Never a yes from inside a longer sentence, and "okay" stays a dismissal.
        for (other in listOf("yes I think the weather is nice", "allow me to set a timer", "okay", "what is Claude doing", ""))
            assertNull(other, Assistant.allowOrDeny(other))
    }

    // 2026-12-03 is a Thursday.
    private val thursday10am = LocalDateTime.of(2026, 12, 3, 10, 0)

    @Test
    fun remindersOnANamedDay() {
        val fri = java.time.DayOfWeek.FRIDAY
        assertEquals(Command.RemindAt(9, 0, false, "call mom", tomorrow = true), parse("remind me tomorrow at 9 to call mom"))
        assertEquals(Command.RemindAt(5, 0, false, "pay rent", weekday = fri), parse("remind me on Friday at 5 to pay rent"))
        assertEquals(Command.RemindAt(19, 0, true, "call dad", tomorrow = true), parse("remind me tomorrow evening at 7 to call dad"))
        assertEquals("a day and no hour is 9 am", Command.RemindAt(9, 0, true, "call mom", tomorrow = true),
            parse("remind me tomorrow to call mom"))
        assertEquals(Command.RemindAt(5, 0, false, "पानी पिउन", tomorrow = true), parse("भोलि ५ बजे पानी पिउन सम्झाउनु"))
        assertEquals(Command.Alarm(6, 0, false, tomorrow = true), parse("wake me tomorrow at 6"))
    }

    @Test
    fun aNamedDaySettlesTheHourByDaylight() {
        val now = thursday10am
        fun at(d: Int, h: Int) = LocalDateTime.of(2026, 12, d, h, 0)
        assertEquals(at(4, 9), Assistant.dueAt(now, 9, 0, false, tomorrow = true))
        assertEquals(at(4, 17), Assistant.dueAt(now, 5, 0, false, tomorrow = true))
        assertEquals(at(4, 12), Assistant.dueAt(now, 12, 0, false, tomorrow = true))
        assertEquals(at(4, 17), Assistant.dueAt(now, 5, 0, false, weekday = java.time.DayOfWeek.FRIDAY))
        assertEquals("today, still ahead", at(3, 17), Assistant.dueAt(now, 5, 0, false, weekday = java.time.DayOfWeek.THURSDAY))
        assertEquals("today, gone: next week", at(10, 9), Assistant.dueAt(now, 9, 0, false, weekday = java.time.DayOfWeek.THURSDAY))
        assertEquals("just past midnight, tomorrow is today", at(3, 9),
            Assistant.dueAt(LocalDateTime.of(2026, 12, 3, 1, 0), 9, 0, false, tomorrow = true))
        assertEquals("an alarm is for the morning", at(4, 6), Assistant.dueAt(now, Command.Alarm(6, 0, false, tomorrow = true)))
        assertEquals("no day: as before", at(3, 17), Assistant.dueAt(now, 5, 0, false))
    }

    @Test
    fun repliesSayTheDay() {
        val f = facts(thursday10am)
        assertEquals("OK. Tomorrow at 9:00 AM, I'll remind you: call mom.",
            Assistant.reply(Command.RemindAt(9, 0, false, "call mom", tomorrow = true), Lang.EN, f))
        assertEquals("OK. On Monday at 5:00 PM, I'll remind you: pay rent.",
            Assistant.reply(Command.RemindAt(5, 0, false, "pay rent", weekday = java.time.DayOfWeek.MONDAY), Lang.EN, f))
        assertEquals("OK. At 5:30 PM, I'll remind you: call mom.",
            Assistant.reply(Command.RemindAt(5, 30, false, "call mom"), Lang.EN, f))
        assertTrue(Assistant.reply(Command.Alarm(7, 0, true, tomorrow = true), Lang.EN, f).startsWith("Alarm set for tomorrow at 7:00 AM."))
    }

    @Test
    fun listsAndCancelsOneReminder() {
        assertEquals(Command.ListReminders, parse("What reminders do I have?"))
        assertEquals(Command.ListReminders, parse("do I have any reminders"))
        assertEquals(Command.CancelReminder("stretch"), parse("cancel the stretch reminder"))
        assertEquals(Command.CancelReminder("call mom"), parse("cancel the reminder to call mom"))
        assertEquals(Command.CancelReminder("stretch"), parse("stop reminding me to stretch"))
        assertEquals(Command.CancelReminder("", alarm = true), parse("cancel the alarm"))
        assertEquals("no words left: everything, as before", Command.CancelTimer, parse("cancel the reminder"))
        assertEquals(Command.CancelTimer, parse("cancel the timer"))

        val now = thursday10am
        val nowMs = now.atZone(java.time.ZoneId.systemDefault()).toInstant().toEpochMilli()
        val inbox = Inbox()
        inbox.add("call mom", 7 * 3_600_000L, nowMs, Inbox.Kind.REMINDER)
        inbox.add("stretch", 45 * 60_000L, nowMs, Inbox.Kind.REMINDER, repeatMs = 45 * 60_000L)
        inbox.add("Wake up!", 21 * 3_600_000L, nowMs, Inbox.Kind.ALARM)
        inbox.add("Time's up!", 5 * 60_000L, nowMs, Inbox.Kind.TIMER)
        val f = facts(now).copy(upcoming = inbox.all.toList())
        assertEquals("You have 3 reminders: stretch, every 45 minutes; call mom, at 5:00 PM; an alarm tomorrow at 7:00 AM.",
            Assistant.reply(Command.ListReminders, Lang.EN, f))
        assertEquals("You have no reminders.", Assistant.reply(Command.ListReminders, Lang.EN, facts(now)))
        assertEquals("Cancelled: stretch.", Assistant.reply(Command.CancelReminder("stretch"), Lang.EN, f))
        assertEquals("I couldn't find a reminder about laundry.", Assistant.reply(Command.CancelReminder("laundry"), Lang.EN, f))
        assertEquals("Alarm cancelled.", Assistant.reply(Command.CancelReminder("", alarm = true), Lang.EN, f))
    }

    @Test
    fun quietForAWhile() {
        val hour = 3_600_000L
        assertEquals(Command.Quiet(true, forMs = hour), parse("be quiet for an hour"))
        assertEquals(Command.Quiet(true, forMs = 30 * 60_000L), parse("quiet for 30 minutes"))
        assertEquals(Command.Quiet(true, untilMorning = true), parse("be quiet until morning"))
        assertEquals(Command.Quiet(true, untilMorning = true), parse("quiet tonight"))
        assertEquals(Command.Quiet(true, forMs = hour), parse("एक घण्टा चुप"))
        assertEquals("plain: until told", Command.Quiet(true), parse("be quiet"))

        val now = thursday10am
        assertEquals(now.plusHours(1), Assistant.quietUntil(now, Command.Quiet(true, forMs = hour)))
        assertEquals(LocalDateTime.of(2026, 12, 4, 7, 0), Assistant.quietUntil(now, Command.Quiet(true, untilMorning = true)))
        assertEquals("just past midnight: this morning", LocalDateTime.of(2026, 12, 3, 7, 0),
            Assistant.quietUntil(LocalDateTime.of(2026, 12, 3, 1, 0), Command.Quiet(true, untilMorning = true)))
        assertNull(Assistant.quietUntil(now, Command.Quiet(true)))
        assertEquals("you can talk: now", now, Assistant.quietUntil(now, Command.Quiet(false)))

        val f = facts(now)
        assertEquals("Quiet for 1 hour.", Assistant.reply(Command.Quiet(true, forMs = hour), Lang.EN, f))
        assertEquals("Quiet until 7:00 AM.", Assistant.reply(Command.Quiet(true, untilMorning = true), Lang.EN, f))
        assertEquals("Quiet mode.", Assistant.reply(Command.Quiet(true), Lang.EN, f))
    }

    @Test
    fun suggestsTheNearestThingItKnows() {
        val en = Assistant.suggestions(Lang.EN)
        assertEquals("flip a coin", Assistant.nearest("flip a coyne", en))
        assertEquals("what's the weather", Assistant.nearest("what's the whether like", en))
        assertEquals("go to sleep", Assistant.nearest("go to slip", en))
        // Nothing close: no guess.
        assertNull(Assistant.nearest("my coffee is cold", en))
        assertNull(Assistant.nearest("pass me the remote", en))
        assertNull(Assistant.nearest("", en))
        assertEquals("सिक्का उफार", Assistant.nearest("सिक्का उफारी", Assistant.suggestions(Lang.NE)))
    }

    @Test
    fun everySuggestionIsUnderstood() {
        for (lang in Lang.entries) for (s in Assistant.suggestions(lang)) assertNotEquals(s, Command.Unknown, parse(s))
    }

    @Test
    fun saysWhatItHeard() {
        assertEquals("I heard \"flip a coyne\". Did you mean \"flip a coin\"?", Assistant.didntCatch("flip a coyne", "flip a coin", Lang.EN))
        assertEquals("I heard \"blah\", but I don't know that one. Say help for ideas.", Assistant.didntCatch("blah", null, Lang.EN))
        assertTrue(Assistant.didntCatch("x".repeat(500), null, Lang.EN).length < 140)
    }

    @Test
    fun helpIsShort() {
        val f = facts(thursday10am)
        for (lang in Lang.entries) assertTrue(Assistant.reply(Command.Help, lang, f).split(' ').size <= 35)
    }

    @Test
    fun gesturesAreAskedFor() {
        assertEquals(Command.Gestures, parse("gestures"))
        assertEquals(Command.Gestures, parse("help with gestures"))
        assertEquals(Command.Gestures, parse("how do I touch you"))
        assertEquals(Command.Gestures, parse("इशारा"))
        assertEquals(Command.Help, parse("help"))
        val f = facts(thursday10am)
        assertTrue(Assistant.reply(Command.Help, Lang.EN, f).contains("Say gestures"))
        for (word in listOf("Tap", "Hold", "Swipe", "Rub")) assertTrue(word, Assistant.reply(Command.Gestures, Lang.EN, f).contains(word))
    }

    @Test
    fun answersToPookie() {
        assertEquals("hi", Assistant.unnamed("hi pookiee"))
        assertEquals("when is barcelona next match", Assistant.unnamed("when is barcelona next match pookie"))
        assertEquals("what time is it?", Assistant.unnamed("Pookie, what time is it?"))
        assertEquals("hello", Assistant.unnamed("Pookie"))
        assertEquals("hello", Assistant.unnamed("pooky!"))
        assertEquals("when is the match?", Assistant.unnamed("when is the match, Pookie?"))
        assertEquals("नमस्ते", Assistant.unnamed("पुकी"))
        assertEquals("कति बज्यो", Assistant.unnamed("पुकी कति बज्यो"))
        // Not a word that only starts like it, and not a different word.
        assertEquals("call the bookie", Assistant.unnamed("call the bookie"))
        assertEquals("pookies are cute", Assistant.unnamed("pookies are cute"))

        assertEquals(Command.Greet(Greeting.HELLO), parse(Assistant.unnamed("hi pookiee")))
        assertEquals(Command.Unknown, parse(Assistant.unnamed("when is barcelona next match pookie")))
        assertEquals("", Assistant.wake("hey pookie"))
        assertEquals("what time is it", Assistant.wake("hey pookie what time is it"))
        assertEquals("I'm Pookie, your desk buddy.", Assistant.reply(Command.Greet(Greeting.NAME), Lang.EN, facts(thursday10am)))
    }
}
