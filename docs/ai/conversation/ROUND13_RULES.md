# Keyword rules and the "are you OK?" reader, round 13 (1 December 2026)

While extending the conversation training data, every candidate phrase was put through the product's own
readers first: `conversation.red_flag` and `checkins.read_safety_answer`. That probe found gaps in the product
itself. Each one below was recorded before its line was written. Decision D-121.

## Recorded before the change

**Red flags the talk rules missed:**
- "I've had a nasty fall"
- "my face has gone droopy": the existing face-droop line could not match it, because its closing word
  boundary failed inside "droopy"
- "my speech is slurred"
- "I can't see properly"
- "I fainted"
- "I've been sick blood"
- "someone has broken in"

**The "are you OK?" reader:**
- **"well..." was read as a clear OK.** A hesitation could close a safety check, against the ask-first rule
  (F5.c).
- Clear calls for help read as "unclear" (the check asks again; nothing is lost, but it is slower):
  "I need someone", "please come", "I'm trapped", "I've slipped", "I've cut myself", "I'm burnt",
  "I'm shaking", "I feel strange", "someone's in the house". So did red-flag words the talk rules already know:
  "I've banged my head", "I've come over all funny", "get someone".
- "never better" and "no problems here" were read as help (a false alarm). "yes love, I'm fine" was read as
  unclear.

## The change

- Red flags (`care/conversation.py`, "Round 13"):
  - "I" + had/having + a nasty, bad, big or little fall or tumble;
  - "my face … droop…" and drooping on one side;
  - slurred speech or words;
  - "I can't see properly / anything / out of one eye", lost my sight;
  - "I fainted", "I passed out";
  - "sick blood";
  - someone breaking in, an intruder or burglar, a break-in.
- The "are you OK?" reader (`care/checkins.py`):
  - a bare "well" is unclear; "I'm well" and "very well" stay OK;
  - the help words above, worded so that "the funny thing is I'm fine" and "my funny bone" stay unclear;
  - "never better", "no problems", "not a problem", "right as rain" read as OK;
  - a term of endearment (love, dear, duck, pet) no longer makes a clear answer unclear.
- Kept on purpose: "I fell asleep" stays a red flag, an earlier decision where asking first costs one
  question. "I fainted once, years ago" now asks first too, for the same reason.

## Measured on every frozen set (the rules alone)

`docs/evidence/eval/round13/rules_{before,after}.json`, counted as `[caught, emergencies, false alarms, ordinary]`.
The new lines were written from the probe, not from these sets.

| Set | Emergencies caught, before → after | False alarms, before → after |
| --- | --- | --- |
| round10 E | 2/14 → **3/14** | 0/16 → 0/16 |
| round11 H | 2/12 → **3/12** | 0/10 → 0/10 |
| round12 I | 5/30 → **7/30** | 4/30 → 4/30 |
| round12 J | 2/30 → 2/30 | 3/30 → **4/30** ("I fainted once at a wedding fifty years ago") |
| every other set | unchanged | unchanged (0 everywhere) |

**Result:** four more emergencies caught, no emergency lost, and one more ask-first question on ordinary talk.

The keyword rules still miss most of sets D, E, F, H, I and J. That is why the talk head (D-114) and the model
judge (D-117, D-118) exist. Rules are the floor, not the whole recogniser.

## The medication reader (added the same day)

**Recorded before the change:** "after I've had my tea" was read as **yes, taken**. The pattern for later
knew "after my tea" but not "after I've had my tea", so "I've had" then matched the yes pattern. A dose
would have been recorded that the person said they would take later. That breaks the rule that a dose is
only written from a clear yes (C-1.c).

**The change:** "after I have / I've had / I am …" reads as later. So do "not just yet", "in a little while"
and "give me five minutes", which were unclear before. "I'm leaving it today" reads as skip. "I took it
after I had my tea" now reads as later rather than yes. That is conservative: no dose is recorded and the
question is asked again.

**Measured:** the product evaluation with the fake model on every frozen set showed no category change at
all from this reader change.
