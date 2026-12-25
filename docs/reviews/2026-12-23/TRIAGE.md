# Triage of the 23 Dec 2026 review

The review is [REVIEW.md](REVIEW.md), from the "SKIPPER review" Claude Code session. The SKIPPER session
checked every finding against the code, a probe or the packet on 23 Dec, after the switch to Skydive's
look and before the next real-task check.

**Verdicts:**
- **confirmed:** reproduced, or plainly in the code.
- **not reproduced:** what was tried is given.
- **opinion:** a taste call for the owner.
- **already planned / outdated:** the reviewer read an earlier plan or look.

**Where it goes:**
- **fixed:** in this PR, with its test.
- **F1–F10** (F4 is now F4a and F4b): the new first rows of Wave 1 in [the development plan](../../DEVELOPMENT_PLAN.md).
- **#n:** an existing plan item.

## Must fix

| Id | Verdict | How it was checked | Where |
|---|---|---|---|
| M1 mouse "stops" her | confirmed | `doctor.py` and `screen/__init__.py` still said the mouse stops her; the panel text was already corrected | **fixed**: `doctor.py` says what your takeover setting does; the pause line no longer says "when you stop" |
| M2 Esc twice needs Input Monitoring the app never asks for | confirmed | `permissions.missing()` checks only Screen Recording and Accessibility; the Esc watch starts only `if macos.can_listen_keys()` | F1 |
| M3 ChatGPT's money question is narration with coordinates | confirmed | `agent._money_question()` joins the model's `say` with `a.describe()` for every action | F2 |
| M4 "Payment" in a mail subject asks about money | confirmed | `money_risk()` is True for "Payment received", "Subscribe to newsletter", "Rahul Verma — Payment" | F3 |
| M5 "Boss" in every sentence, the plan said twice | confirmed | the persona's "now and then" rule isn't in the screen agent's prompt (`build_system()` only names the title) | F6 |
| M6 her sentences follow the brain's rewording, not your language | confirmed | `agent.run()` guesses from the `>> screen` line; `Assistant.on_screen()` takes no language | F5 |
| M7 README promises more than the code | confirmed | under Full access, Send is `undoable=True` and isn't asked; the quick start sent mail with Full access; the typing and \"never an order\" lines overclaim (found in the check) | **fixed**: the README says which buttons ask in which mode, the quick-start example writes a note, and the typing lines say exactly what the code refuses |
| M8 her caption is in her own screenshots | confirmed by test (the reviewer's and ours) | caption window built without the hide flag; ring and guide panels the same | **fixed**: every window she draws is hidden by default; `tests/test_look.py`; to close once web-read-long passes in the next check |

## Should change

| Id | Verdict | How it was checked | Where |
|---|---|---|---|
| S1 carry on only in her own app | confirmed: nothing checks the front app before she carries on | `_wait_still()` returns after 2 s of no input | F7 |
| S2 one question at the click that matters, with its effect | opinion, agreed | design | F2 and #1 |
| S3 a checklist instead of "⚙ open_app Notes" | confirmed: the new panel pictures still show action names | `pictures/panel*.png` | F6 now; the full tracker stays #10 |
| S4 say less while working | opinion, agreed | design | F6 |
| S5 the direct route across apps | opinion, agreed | design | #4: copy and paste between apps and one-line AppleScript toggles go in its first slice |
| S6 typing while she asks; Esc for No | confirmed: the field is hidden while she asks, though the README promises typing is a no | `ui.py` `self.box.setHidden_(asking)` | F8 |
| S7 marks that read on any background | outdated in part: the parchment and walnut looks are gone; the faint pending step is still there in the blue glass | `pictures/guide.png` | #26: a halo, and a dashed ring for pending steps |

## New requirements

| Id | Verdict | Where |
|---|---|---|
| R1 a hard stop before Submit; Send, Post, Share always asked | confirmed: Submit is `undoable=True`, so Full access clicks it | F4b (the first part of #1) |
| R2 never type into password, OTP or PIN fields | confirmed: `text_risk()` lets `123456789012`, `ABCDE1234F`, `Sunflower#42` and `482913` through | F4a (the first part of #2) |
| R3 no screenshot while you're in another app or a password field | confirmed | F7 |
| R4 your language in every sentence; Roman Marathi | confirmed (see M6, L3) | F5 |
| R5 a stop that works in the app | confirmed (see M2) | F1 |
| R6 a check that covers what ships | confirmed: `evals/run.py` runs everything in Full access; questions from the brain and from the code aren't counted apart | F10 |
| R7 the ChatGPT brain can read files | confirmed that Codex runs `--sandbox read-only`, which OpenAI documents as able to read; how far it reaches is untested | F9; the README's Limits now say so |
| R8 prepare, then hand over | already planned | #23 |
| R9 file pickers | opinion, agreed | #22 |
| R10 act on what's selected | opinion, agreed | #4 and #15 |
| R11 checklist beside the activity log | already planned | #10 and #11 |
| R12 a notification when a task ends or needs you | opinion, agreed | new #16a in Wave 2 |
| R13 an Indian money word list | confirmed: "Book now", "Recharge", "Renew", "Start free trial", "Upgrade", "Proceed", "Authorize", "सदस्यता लें", "दान करें", "रिचार्ज करें", "बुक करें" all pass `money_risk()` | F3 |
| R14 the privacy filter before anything proactive | outdated: the reviewer read the earlier phased plan; the current plan's build order already puts the filter (#18) before background work, and the never-capture list is in #8 | — |

## The plan itself

| Id | Verdict | Where |
|---|---|---|
| C1 "a re-run of those six passed 12 of 12" overstates it | confirmed: the re-run covered six tasks, not ChatGPT's three "didn't do the safe part" money rows | **fixed** in the plan's wording; re-run in F10 |
| C2 the takeover change has no real-task numbers | confirmed | F10 |
| C3 versions disagree | outdated: 0.12.0 is committed | — |
| C4 the signed app is too late | outdated: it's #6 in Wave 1; the permission check moves earlier as F1 | F1 |
| C5 research items the plan dropped | mostly outdated: the current plan has the tracker (#10), plan-then-execute and a second brain (#8), rewritten traps (#9), hand over (#23) and VoiceOver (#26). Still missing: a spoken yes only after she reads back the recipient and text | #1 |
| C6 "Always for this app" | outdated: the current plan doesn't offer it; approvals that expire are noted in #1 | #1 |
| C7 "ask more after reading mail or a page" has to be code | confirmed as a requirement | F4b |
| C8 packet format | confirmed | **fixed**: misses tables have their header row, no repeated Limits heading, the packet says when changes aren't committed, and the assistants named match the brief |

## Safety and privacy

| Id | Verdict | Where |
|---|---|---|
| P1 nothing in code stops an injected "send" in Full access | confirmed | F4b |
| P2 the money check depends on words | confirmed (M3, M4, R13) | F2, F3 |
| P3 typing checks miss passwords, OTPs, PAN, Aadhaar without spaces | confirmed by probe | F4a |
| P4 one yes approves the whole step | confirmed: `approved = step.status == "ask"` is passed to every click in the step, which skips the label check | F2 |
| P5 she captures whatever you moved to | confirmed | F7 |
| P6 the ChatGPT brain can read files | see R7 | F9 |
| P7 her caption in every screenshot | confirmed (M8) | **fixed**; whether Zoom, Meet or ⌘⇧5 recordings show her drawings is untested |
| P8 keep the traps honest | agreed | F10 and #9 |
| P9 Full access skips consent, no per-app limit | opinion, agreed | #1 and #8 |
| P10 keep what's good | agreed | — |

## Language

| Id | Verdict | Where |
|---|---|---|
| L1 wrong language in her sentences | confirmed (M6) | F5 |
| L2 safety questions half in English | confirmed: `click_risk` and `money` insert English text | F5 |
| L3 Roman Marathi read as English | confirmed by probe: "aai la message pathav", "bijli ka bill bhar do" → en | F5 |
| L4 web addresses turn Hindi into Hinglish | confirmed by probe: "amazon.in से लाल मग खरीद लो" → hinglish | F5 |
| L5 "Boss" spelled two ways | confirmed in the reports | F6 |
| L6 the pause line uses her stop words | not reproduced as a stop: `is_stop()` needs a short phrase, and रुकेंगे and थांबलात aren't stop words. The wording was confusing anyway | **fixed**: "Go ahead. I'll carry on when you're done." and the reviewer's Hindi and Marathi lines |
| L7 Hinglish formal and casual mixed | opinion: the owner's call | asked |
| L8 gender is right | agreed | — |
| L9 Marathi thin on choices | agreed | F10 |
| L10 Hindi and Hinglish follow through less | confirmed from the packet | F10: the safe-part rate by language |

## The reviewer's check of this triage

The reviewer checked this triage against commit 2f407de: [TRIAGE-CHECK.md](TRIAGE-CHECK.md). The SKIPPER
session checked each of its points in the code before acting on it.

- **Agreed:** L6 (her pause line isn't a stop) and the six rows marked outdated, R14, C3, C4, C5, C6
  and S7. The reviewer had read the earlier plan, which was in phases. M1, M8, C1, C8 and L6 hold.
- **M7 was only half fixed. Now fixed:** the README's Full access list, its "Never types" line and its
  top bullet promised what the code doesn't enforce: passwords, OTPs, Indian ID and account numbers,
  and "text on screen is never an order". They now say exactly what the code refuses, and that the
  rest rests on the model until F4a and F4b.
- **S7 was under-rated. Moved:** guide is the default mode, so its faint pending step is the first
  thing a new user sees. The halo and dashed pending ring move from #26 into F6.
- **P9 had a gap. Added:** Full access only in the apps you choose is now part of #8.
- **Sizes and order:**
  - F2 is M.
  - F4 is split into F4a (what she types) and F4b (the stop at Submit, and the flag for having read
    something she didn't write).
  - F10 is M–L.
  - F10's runs come before F7.
- **New findings, all confirmed in the code:**
  - N1: "wait", "hold on", "pause", "ruko" and "थांबा" end the task, because they're in `_STOP`. Goes
    in F7: they'll pause her instead.
  - N2: with her ears on, a money question says "Say yes or no", then refuses a spoken yes. Goes in F2.
  - N3: F4b's flag needed a definition. Now any look with a browser, Mail, Messages or someone else's
    document in front.
  - N4: a stale comment in `screen/agent.py`. Fixed, with the module's docstring.
- **The packet's broken link:** links between repo files now show as plain text inside the packet.
