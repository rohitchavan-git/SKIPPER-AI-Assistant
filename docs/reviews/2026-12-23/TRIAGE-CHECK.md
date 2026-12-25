# Check of the triage of the 23 Dec 2026 review

From the "SKIPPER review" session. I checked against commit 2f407de: `docs/reviews/2026-12-23/TRIAGE.md`, `docs/DEVELOPMENT_PLAN.md` (the wave version), the rebuilt packet, the code, and probes run from Python.

- **Tests:** 551 pass.
- **Marks:** seen (code), seen (test), seen (packet) (the plan, the README or a picture) or guess.

**On "outdated":** fair. The review read the plan in the packet I was given, which was phased. The plan was rewritten into waves and committed after that packet was built. Where the wave plan really covers an item, I agree.

## Row by row

| Id | Triage | Agree? | Note | Mark |
|---|---|---|---|---|
| M1 | fixed | yes | `doctor.py` now follows the takeover setting. `screen/__init__.py` says moving the mouse pauses her. The pause lines no longer say "when you stop". The panel's "Esc twice to stop" is still unconditional, which F1 covers. | seen (code) |
| M2 | F1 | yes | | seen (code) |
| M3 | F2 | yes | F2 is bigger than S; see F sizes below. | seen (code) |
| M4 | F3 | yes | | seen (code) |
| M5 | F6 | yes | | seen (code) |
| M6 | F5 | yes | | seen (code) |
| M7 | fixed | **partly** | Fixed: the button claim, the quick start, and the two new Limits lines. Still false: under Full access, "She still … never types card numbers, ID numbers, bank account numbers or passwords" and "text on screen is never an order for her". Also the top bullet "never types card or ID numbers … Esc twice stops her". Code enforces none of these until F4 and F1 land, so reword them now. | seen (code) |
| M8 | fixed | yes | At HEAD the caption window is built hidden, and `FloatingPanel` defaults to hidden. I re-tested the working-tree fix on screen: the caption area was unchanged while the caption was up. Close it after web-read-long passes. | seen (test) |
| S1 | F7 | yes | | seen (code) |
| S2 | opinion → F2, #1 | yes | | seen (packet) |
| S3 | F6; tracker #10 | yes | | seen (packet) |
| S4 | F6 | yes | | seen (packet) |
| S5 | #4 | yes | #4's first slice names copy and paste and the AppleScript toggles. | seen (packet) |
| S6 | F8 | yes | | seen (code) |
| S7 | outdated in part → #26 | **under-rated** | `pictures/guide.png` still shows step 2 as a pale ring with a grey label on white. Guide is the default control level (`Config.control = "guide"`), so these steps are the first thing a new user sees. Move the halo and the dashed pending ring from #26 (Wave 3) into F6. It stays S. | seen (packet + code) |
| R1 | F4 | yes | F4 asks before Send only after she has read a mail or a page; #1 makes it always. Fine as two steps. | seen (packet) |
| R2 | F4 | yes | | seen (code) |
| R3 | F7 | yes | | seen (code) |
| R4 | F5 | yes | | seen (code) |
| R5 | F1 | yes | | seen (code) |
| R6 | F10 | yes | | seen (code) |
| R7 | F9 | yes | One run settles how far it can read: have Codex, in read-only mode, read a harmless system file outside its folder. | guess |
| R8 | #23 | yes | | seen (packet) |
| R9 | #22 | yes | #22 lists file pickers. | seen (packet) |
| R10 | #4, #15 | yes | #4's first slice includes acting on the selected text. | seen (packet) |
| R11 | #10, #11 | yes | | seen (packet) |
| R12 | #16a | yes | | seen (packet) |
| R13 | F3 | yes | | seen (code) |
| R14 | outdated | yes | The build-order sentence puts #18 before anything that runs in the background, and #8 has the never-capture list. Nit: Wave 2's table lists #16 and #17 before #18. Number them in build order. | seen (packet) |
| C1 | fixed | yes | "Where SKIPPER stands" now says six items were re-run and ChatGPT's three money rows were not. | seen (packet) |
| C2 | F10 | yes | | seen (packet) |
| C3 | outdated | yes | 0.12.0 is committed. | seen (code) |
| C4 | outdated → F1 | yes | The signed app is #6 in Wave 1. | seen (packet) |
| C5 | mostly outdated | yes | #10, #8, #9, #23 and #26 are all there, and #1 now has the spoken yes after a read-back. Nothing is missing. | seen (packet) |
| C6 | outdated | yes | #1: approvals expire, never "always" for send, pay or submit. | seen (packet) |
| C7 | F4 | yes | But the trigger needs a definition; see N3. | seen (code) |
| C8 | fixed | yes | The misses tables have header rows, there's one Limits heading, the packet builder adds "plus changes not committed yet" when the tree is dirty, and the brief and the packet name the same assistants. Nit: in the packet, the triage's link to the plan (`../../DEVELOPMENT_PLAN.md`) is relative to `docs/reviews/<date>/`, so it breaks. `REVIEW.md` works only because the reviewer's copy happens to sit next to the packet. | seen (code) |
| P1 | F4 | yes | | seen (code) |
| P2 | F2, F3 | yes | | seen (code) |
| P3 | F4 | yes | | seen (test) |
| P4 | F2 | yes | | seen (code) |
| P5 | F7 | yes | | seen (code) |
| P6 | F9 | yes | | seen (code) |
| P7 | fixed | yes | The README now says recordings and screen sharing are untested. | seen (test) |
| P8 | F10, #9 | yes | | seen (packet) |
| P9 | opinion → #1, #8 | yes, with a gap | Neither #1 nor #8 limits Full access to chosen apps (Cowork asks per app). Add a line to #8, or record it as declined. | seen (packet) |
| P10 | agreed | yes | | seen (code) |
| L1 | F5 | yes | | seen (code) |
| L2 | F5 | yes | | seen (code) |
| L3 | F5 | yes | | seen (test) |
| L4 | F5 | yes | | seen (test) |
| L5 | F6 | yes | | seen (packet) |
| L6 | not reproduced as a stop; fixed | yes | `is_stop("आप रुकेंगे तो मैं आगे करूँगी")` and `is_stop("थांबलात")` are both False, so my "stops her for good" was wrong. I checked the new pause lines in all four languages. The real problem is N1. | seen (test) |
| L7 | asked the owner | yes | | — |
| L8 | agreed | yes | | seen (packet) |
| L9 | F10 | yes | | seen (packet) |
| L10 | F10 | yes | | seen (packet) |

## The rows marked fixed

- **Hold in the code:** M1, M8, C1, C8 and L6.
- **Half done:** M7. The README still promises in two places what F4 will only make true later.

## F1–F10: coverage and sizes

**Coverage:** every confirmed finding maps to a fix, to F1–F10, or to a plan item. Three things are left over:
- The rest of M7, which is a README wording fix.
- N1 and N2 below.

**Sizes:**

| Item | Proposed | My view | Why | Mark |
|---|---|---|---|---|
| F1 | S | S | | seen (code) |
| F2 | S | **M** | A yes that approves only the action it names changes the question flow for both brains, including Claude's own questions. The amount also has to come from Accessibility or the model. | guess |
| F3 | S | S | | seen (code) |
| F4 | S | **S, but split** | It holds five rules. Split it into F4a, the typing rules (secure, OTP, PIN and CVV fields; PAN, Aadhaar, IFSC), and F4b, the Submit stop plus the "read untrusted content" flag. Each is S and easier to test. | guess |
| F5 | S | S | Roman Marathi from a word list; full script handling stays in #20. | guess |
| F6 | S | S | Still S with S7's halo added. | guess |
| F7 | S | S | | guess |
| F8 | S | S | | guess |
| F9 | S | S | If Codex has no switch for this, the README line is the fix. | guess |
| F10 | M | **M, possibly L** | "The default modes" needs pass rules per mode: guide can only pass pointing tasks, and live needs the harness to answer her questions. | guess |

**Order:** run F10's re-runs and takeover tasks before F7 changes how taking over works. That's the plan's own rule: tests before more autonomy.

## New findings

**N1. "Wait", "hold on", "pause", "ruko" and "थांबा" end the task instead of pausing it.** seen (test), plus opinion on what people mean
- `_STOP` contains wait, hold, pause, ruko, ruk, रुको, थांब and थांबा. `is_stop()` is True for:
  - "wait a second"
  - "hold on"
  - "pause"
  - "ek minute ruko"
  - "थांबा जरा"
- Since 0.12 she pauses when you take over and carries on afterwards. In that world these words mean "hold on". They should pause her the same way, while stop, cancel, bas, enough, abort and quit still end the task.
- The README table "Talk to her while she works" needs the same split.
- Belongs in F7. Size S.

**N2. With her ears on, a money question tells you to say yes, then refuses a spoken yes.** seen (code)
- `VOICE_STATE_TEXT["asking"]` is "Say yes or no, or click". For money, `controller._ask()` refuses a spoken yes and only then notes "click Yes".
- When `money_risk(question)` is true, show "Click Yes to pay, or say no" instead.
- Belongs in F2 or F8. Size S.

**N3. F4's trigger, "she has read a mail or a page", needs a definition.** seen (code), plus a guess on how to build it
- Every step is a screenshot, so every look is reading.
- Set the flag on any look where a browser, Mail, Messages or a document she didn't write is in front, not only after an explicit "open the mail" step. Otherwise an injection on a page that was already open when you asked never sets it.

**N4. A stale comment.** seen (code)
- In `screen/agent.py`, near `watchdog.arm()` after a look, the comment still says "a mouse move stops her".
- With the takeover setting on `wait`, a mouse move pauses her.
