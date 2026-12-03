# NODE Companion: UX checklist

Started 2026-12-03. Tick each box once it is built, tested and checked on the phone.

## 1. Answer Claude from NODE
- [x] When Claude asks permission, saying "allow" / "deny" to NODE sends the answer back to Claude Code
  (voice only: a tap also starts listening and dismisses notes, too easy to do by accident)
  - [x] Built, unit-tested, installed on the phone
  - [x] Hook switched in ~/.claude/settings.json (2026-12-03)
  - [x] You: say "allow" to NODE during a real permission prompt, and see Claude carry on
  - [x] You: check whether Claude's prompt still shows on the PC while NODE waits: it does not, so the wait is now 15 s, plus 15 s from a tap to answer
- [x] One command at a time: never "always allow", never automatic
- [x] If NODE does not answer in 15 s (or 15 s after a tap to answer), Claude Code asks on the PC as before
- [x] An answer at the PC releases NODE's wait (tested: released 4 s later, at the next event)
- [x] Hook lines on the browser page and README updated

## 2. Times people actually say
Built, unit-tested and installed 2026-12-03. Each box is ticked once you have tried it by voice on the phone.
- [x] "Tomorrow at 9" and "on Friday at 5" (also "tomorrow evening at 7", "remind me tomorrow to call mom" = 9 am, Nepali "भोलि ...")
- [x] "What reminders do I have?"
- [x] "Cancel the stretch reminder" cancels only that one (also "stop reminding me to stretch", "cancel the alarm")

## 3. Quiet mode that lasts a set time
Built, unit-tested and installed 2026-12-03. Each box is ticked once you have tried it on the phone.
- [x] "Quiet for an hour" / "quiet until morning" (also "quiet tonight", Nepali "एक घण्टा चुप"); the speaker-X icon goes by itself when it ends
- [x] Kept across a restart (say "be quiet", close and reopen NODE: the speaker-X icon is still there)
- [x] Plain "be quiet" behaves as before ("Quiet mode.", until "you can talk")

## 4. A more helpful "didn't catch that"
Built, unit-tested and installed 2026-12-03. Each box is ticked once you have tried it on the phone.
- [x] Shows what it heard and suggests the nearest command ("I heard "flip a coyne". Did you mean "flip a coin"?"; say "yes" within 30 s to do it)
- [x] "Help" gives a short answer, not 30+ commands read aloud (four examples; the full list is on the page under TALK TO IT)

## 5. Show the gestures somewhere
Built, unit-tested and installed 2026-12-03. Each box is ticked once you have tried it on the phone.
- [x] Gesture guide on the browser page (TOUCH IT, under TALK TO IT)
- [x] "Help" points to gestures ("Say gestures for touch"), and "gestures" reads out tap, hold, swipes and rubbing
  (changed from "help mentions them all", which would have made help long again)

## 6. Easier to find the browser page
- [x] Give the phone a fixed address in the router and bookmark the page (no code; done 2026-12-03)
