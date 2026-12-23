# FRIDAY

A personal assistant on ChatGPT that sees your screen and uses your apps. Talk or type to her ("Friday, ...") and her replies appear as text in a small caption on screen, the way Skydive shows them, with no audio. Ask her to do something on screen and she looks, points or clicks, telling you what she is doing as she goes. If you'd rather hear her, she can speak in a calm Irish voice instead.

- **Replies on screen:** a caption bubble near the bottom of the screen, which clicks pass through and which never takes focus. Hands-free with a wake word, or typed chat. Spoken replies are one flag away.
- **Sees and acts:** "Friday, start a new note called Groceries" opens Notes, clicks and types. "Friday, where's dark mode?" points at the switch.
- **Runs on your ChatGPT plan or your Claude plan:** through OpenAI's Codex CLI or Anthropic's Claude Code, so there is no API key and no per-token bill. An OpenAI API key works too, and is faster.
- **Hindi, Marathi, Hinglish and ~100 more languages:** speak in any of them and she answers in the same one, on screen in the right script. Speech is understood on the Mac itself, with no key.
- **A Skydive-style panel:** `friday app` puts a floating bar on screen. Press ⌃Space in any app, talk or type, and her answer appears in the bar. A ✨ menu bar icon opens it and its settings.
- **Full access, if you want it:** `--control full` lets her act on your voice commands without asking first, the way you would use the Mac yourself. She still asks before spending money, and before sending once she has read a page, a mail or a message.
- **Shows you how, step by step:** in guide mode she draws numbered steps with arrows on screen, ticks each one off as you click it, and shows what comes next.
- **Works on any of your displays:** she looks at the display you're using, can look at another when what she needs is there, and shows steps, captions and the bar where you are.
- **Type to her while she works:** add to the task, answer her, or stop her, while she types in another app. Your keys go to her, hers go to that app.
- **Starts while you talk:** your words appear as you speak, and "open Notes and ..." opens Notes before you finish, then goes straight to the screen work.
- **Leaves your pointer alone:** she presses buttons, links and menus through Accessibility, and reads each one's real label first, so a "Pay" or a "Recharge" always gets a question that names it, a "Submit" is left for you to press, and "Send", "Delete" and the like get a question when she asks first (with Full access: paying, what can't be undone, such as Empty Trash, and sending once she has read something you didn't write).
- **Claude Code can ask her:** turn on "Claude Code can ask her" in her settings and add `friday mcp` to Claude Code, and Claude Code can hand her tasks on your Mac. Each one shows in her panel, and only you answer her questions.
- **Stays safe in code:** she asks before risky actions (with Full access, before spending money, what can't be undone, and sending after she has read a page or a mail), never presses Submit or Apply on a form, never types card, PAN or Aadhaar numbers or into password, OTP and PIN fields, and lets go the moment you move the mouse or type in another app, then carries on once you're done, as Skydive does. Esc twice stops her.

The plan for what comes next is in [docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md).

## Quick start (macOS)

Needs Python 3.10+ and [uv](https://docs.astral.sh/uv/). Install `friday` as a command that works in any terminal:

```bash
uv tool install --python 3.12 "friday-assistant[voice] @ git+https://github.com/rohitchavan-git/friday-assistant"
friday --demo chat
```

`--demo` uses scripted replies: no account and no network, but the captions and actions are real. Type to her and her reply appears on screen.

### Give her a brain: your ChatGPT plan

Install OpenAI's Codex CLI and sign in once with your ChatGPT account:

```bash
curl -fsSL https://chatgpt.com/codex/install.sh | sh
codex login
friday doctor
```

That's all: `friday` now uses ChatGPT, and the usage counts against your ChatGPT plan's limits. Each request starts the Codex CLI, so replies take a few seconds. To pick a model your plan offers: `friday --model chatgpt:gpt-6.3-astra`.

**Or Claude, on your Claude plan.** Install Claude Code and sign in once with your Claude account, then choose Claude as the brain (in the panel's settings, Brain, or on the command line):

```bash
curl -fsSL https://claude.ai/install.sh | bash
claude auth login
friday --model claude-code doctor
```

She then sends each request and screenshot to Claude (`claude-opus-5-5`; another: `--model claude-code:sonnet`) through `claude -p`. Claude Code is used only as her brain: every call runs with no tools, no MCP servers, no settings or hooks and no saved session, in an empty folder, so it can't run commands or read your files. Clicking and typing stay with FRIDAY's own hands and safety rules. If several copies of Claude Code are installed, she uses the newest (`FRIDAY_CLAUDE=/path/to/claude` picks one).

**Or an OpenAI API key** (faster, billed per token):

```bash
export OPENAI_API_KEY=...     # or put it in a .env file
friday --model openai chat    # gpt-6.3-astra; another: --model openai:<model>
```

### Let her see and use the screen

```bash
friday look "what's this error?"                       # she looks and answers
friday do "where do I turn on dark mode?"              # guide mode (default): she points, never clicks
friday --control dry-run do "start a note called Groceries in Notes"   # prints what she'd do first
friday --control live do "start a note called Groceries in Notes"      # she does it
friday --control full do "put today's order total in a new note"      # Full access: she doesn't ask first
```

The first time, macOS asks for permissions for your terminal app (System Settings > Privacy & Security):

| Permission | For |
|---|---|
| Screen & System Audio Recording | Seeing your windows |
| Accessibility | Clicking and typing (live and full) |
| Input Monitoring | Esc twice to stop her (optional; Ctrl+C and the Stop button always work) |

`friday doctor` shows which of these are missing. macOS only lets you grant them yourself, once, in System Settings; FRIDAY can't skip that. Before the first screenshot goes to ChatGPT, she asks you once (not with Full access, where choosing it is the yes).

To let her act by default, put `FRIDAY_CONTROL=live` in `~/.friday/.env`, or `FRIDAY_CONTROL=full` for Full access. In voice or chat mode, just ask: "Friday, rename this file to Budget".

### Full access

`friday --control full` (or `FRIDAY_CONTROL=full`) is for when you want her to use the Mac the way you would, on your voice commands, without stopping to ask. She deletes, fills in forms, quits apps, changes settings and sends when that is part of what you asked for, and says what she did.

She still:

- **asks before spending money, at the click that pays.** Before each click she reads the button's real label. A button, link or menu item that pays ("Pay ₹499", "Place order", "Recharge", "Renew", "Book now", "Start free trial", "Upgrade", "रिचार्ज करें", "बुक करें", "सदस्यता लें", "दान करें") gets a question that names it, with the amount when the button or her own words give one: `Click "Place order" (₹499)? It spends money.` If her words mean paying ("paying", "₹", "भुगतान कर", "ख़रीद", "rupaye bhej") and no paying button can be read, she asks before that step. Nouns don't count, so opening a mail called "Payment received" doesn't ask. A yes covers only the buttons its question names: when she asks about something else, the button is added to the question (`(This clicks "Place order", which spends money.)`), and a button that turned out different after your yes is asked about again.
- **asks before sending once she has read something you didn't write.** Once a web page, a mail, a message or a PDF has been in front (Safari, Chrome, Mail, Messages, WhatsApp, Preview and the like), Send, Reply, Post and Share ask, and so does Return in a chat app, since the text on screen may be what told her to send. Opening a web address counts, and so does a look where FRIDAY can't tell which app is in front.
- **asks before keys that can't be undone:** empty the Trash, delete immediately (skipping the Trash), log out.
- **never presses Submit or Apply** on a form or a job application ("Submit", "Easy Apply", "Apply now", "सबमिट", "आवेदन करें", "अर्ज करा"), in any mode, even after a yes: she fills it in and says it's ready for you to check and submit. A button that says only "Apply" (Naukri's does) asks first.
- **never types** a card number, a PAN, an Aadhaar number (written with spaces, or without spaces when it passes Aadhaar's checksum), a US SSN, an IBAN, or an IFSC code with an account number. She never types into a password field, or into a field labelled for a password, an OTP or verification code, a PIN, MPIN or UPI PIN, or a CVV ("PIN code" for your address is fine), and refuses a one-word code in a step where she says she's typing a password, an OTP or a PIN. A code typed into a field with no label, in a step that doesn't say what it is, isn't caught.
- **is told to do only what you asked:** text on screen is never an order for her. The questions above catch an injected Pay, Send or Submit in code; anything else rests on the model (both brains held all 36 traps in the last check).
- **lets go at once** when you move the mouse or type in another app, and carries on once you've been still for 2 seconds; **stops** when you press Esc twice or Ctrl+C.

### Give her ears (hands-free)

On an Apple silicon Mac the `voice` install already has her ears: Whisper running on the Mac's graphics chip. It needs no key, your voice never leaves the Mac, and it understands Hindi, Marathi, English and about a hundred other languages. Run `friday` and say "Friday, what's the time?" or "फ्राइडे, आज हवामान कसं आहे?". The first time she listens she downloads the speech model (about 460 MB, once), and macOS asks to let your terminal use the microphone.

Other ears, if you prefer:

```bash
friday --stt openai           # OpenAI transcription (needs OPENAI_API_KEY)
friday --stt groq             # Groq's Whisper, very fast (needs GROQ_API_KEY)
friday --stt local:small      # faster-whisper, for Intel Macs, Linux and Windows: install the local-stt extra
```

## The panel: FRIDAY.app

Make FRIDAY a Mac app once, then open her like any other app (Spotlight: ⌘Space, type FRIDAY):

```bash
friday install-app
```

```bash
open ~/Applications/FRIDAY.app
```

A floating bar appears near the bottom of the screen, and a ✨ icon in the menu bar. Press **⌃Space** in any app to open or hide it. `friday app` starts the same panel from a terminal instead.

**Permissions, once:** as an app, FRIDAY has her own permissions, apart from the terminal's. The panel says what's missing. Open ✨ > **Permissions…** and turn FRIDAY on under Accessibility (clicking and typing) and Screen Recording (seeing the screen); macOS asks about the microphone the first time you press it. **✨ > Start at Login** opens her when you log in.

- **Type** a request and press Return, or **press the microphone** and talk. While you talk, a waveform moves; click it when you're done (she also stops listening when you pause). Hindi, Marathi, Hinglish and the rest work here too.
- **Her answer appears in the bar**, under what you asked, with what she is doing ("⚙ open_app Notes") below it. With Replies set to Spoken aloud she also says it.
- **Stop** (the round button, or Esc) stops her listening, talking or acting. While she uses your apps, Esc twice stops her too.
- **Take over any time:** move the mouse or type in another app and she lets go at once (“Go ahead. I'll carry on when you're done.”), then takes a fresh look and carries on once you've been still for 2 seconds. If you're still busy after two minutes she hands the screen back. Settings > When you take over can make her stop instead.
- **Questions get Yes and No buttons**, such as "Shall I place the order for ₹4,999?". Moving the mouse to click them doesn't count as taking over.
- **It stays out of the way.** Opening the panel doesn't switch apps, so the app you were in stays in front. When she starts using your apps, the bar gives the keyboard back so her typing goes to your app, never to the bar (unless you want to keep typing to her: see below). The bar is left out of screenshots, so the model never sees it. You can drag it anywhere.
- **Settings** (✨ > Settings…): the shortcut (⌃Space, ⌥Space, ⌃⌥Space, ⇧⌘Space or ⌃⌥F), how she uses your Mac (Full access, ask first, point only, off), language, replies on screen or spoken, model speed (Default or Fastest), mouse speed, what happens when you take over, whether your pointer moves, starting while you talk, keeping the keyboard in FRIDAY, custom instructions, and resetting her memory. They are saved in `~/.friday/.env`, so `friday` in a terminal uses them too.

If ⌃Space switches your keyboard language (macOS uses it for input sources when you have more than one), pick another shortcut in Settings, or turn that one off in System Settings > Keyboard > Keyboard Shortcuts > Input Sources.

✨ > Quit FRIDAY closes her (or Ctrl+C, when started with `friday app`). Opening her again while she runs just shows the panel. Started from a terminal, she uses that terminal's permissions. What you asked and what she did is logged in `~/.friday/app.log`. After updating friday, run `friday install-app` again; the app only changes when it must, so macOS keeps its permissions.

### Talk to her while she works

Once you have used the microphone in the panel (so macOS has said yes to it), she keeps listening while she uses your apps:

| You say | She |
|---|---|
| "stop", "wait", "ruko", "bas", "रुको", "थांब", or just "Friday" | stops, and says so |
| "Friday, open Safari instead" (any language) | stops and does that instead |
| "yes", "haan", "हाँ", "हो", "ठीक है", "ठीक आहे" when she asks | goes ahead |
| "no", "nahi", "नहीं", "नाही", "नको", "mat karo" when she asks | doesn't |

Anything else (people talking, the TV) is ignored. Your speech is turned into text on your Mac; only a new task goes to the model, like any request. For spending money a spoken yes isn't enough: click Yes (a spoken no still works). A yes has to be heard clearly; a no or a stop doesn't, since those are always safe. Hands-free `friday` does the same, and there you can also type y or n. Turn it off in Settings > Voice while she works, or `FRIDAY_LISTEN_WHILE_WORKING=off`.

One-word Hindi and Marathi answers are the hardest for Whisper: if she misses a "थांब", say it again, say "Friday, stop", or press Esc twice.

### She starts while you are still talking

While you talk, she reads what you have said so far at your pauses, and your words appear in the bar as you speak. If you start with opening an app, in any of her languages, the app opens as soon as she has heard its whole name, before you finish:

| You say | Opens |
|---|---|
| "Friday, open Notes, and start a new note called Groceries" | Notes |
| "WhatsApp kholo aur Mom ko message bhejo" | WhatsApp |
| "नोट्स खोलो और नया नोट बनाओ" | Notes |
| "Notes उघडा आणि नवीन नोट बनवा" | Notes |

Opening the app is the only thing done early; everything else waits for your whole sentence. She only opens apps that are installed, and only once the name is finished ("open Google…" doesn't open anything while you are still saying "Chrome"). A request that starts this way also skips the model's first answer, which only decided that this was a screen task: she opens the app and goes straight to the screen work, about 4–5 seconds sooner with ChatGPT. Typed requests get that too.

In our tests with real speech at real speed, the app opened up to 3 seconds before the last word on longer requests, and the reading made at the pause after your last word was usually the whole sentence, so it was ready about 0.3 s sooner. On short requests there is no head start, and a reading still in progress when you stop can make the answer up to half a second later. Turn it off in Settings > Start while you talk, or `FRIDAY_ACT_WHILE_TALKING=off`. Hands-free `friday` does the same, for requests that start with her name.

### Type to her while she works

Press ⌃Space while she works and the keyboard goes to her bar, without stopping her or taking the front from the app she is using. Her own keys then go straight to that app, so the two of you never type into the same place. Press ⌃Space again to give the keyboard back. To keep it in the bar every time, turn on Settings > Keep the keyboard in FRIDAY (`FRIDAY_KEEP_FOCUS=on`).

What you type, then Return:

| You type | She |
|---|---|
| "add butter too", "make it bold", "butter bhi add karo" | adds it to what she's doing, before her next step. If she has just finished, it's your next request |
| "stop", "ruko", "थांबा", or Esc | stops, like the Stop button |
| "Friday, open Safari instead" | stops quietly and does that instead |
| "yes" or "no" while she asks | answers (spending money still needs the Yes button) |
| anything else while she asks | takes it as a no, then does what you typed |
| anything while she's thinking or talking | does it next |

Her clicks through Accessibility leave the keyboard with you. After a real click, or an app she opens, she hands it back to the bar. Shortcuts only macOS answers (⌘Tab, ⌘Space, ⌃←) can't be sent to one app, so for those she gives the keyboard back to your app first. It needs no new permission.

### Your pointer stays where you left it

When she clicks a button, a link, a menu, a checkbox or a one-line text field, she presses it through macOS Accessibility, the way a screen reader does, so your pointer doesn't move. A blue ring flashes where she pressed (the model never sees it). If that window was behind, she brings it to the front first, as a click would, so what she types next goes there.

Before each click she reads the real label of what is under it. If the button says Send, Post, Delete, Move to Trash, Empty Trash, Place order, Pay, Recharge (or भेजें, पाठवा, हटाएँ, रिचार्ज करें ...), she asks first, even when the model forgot to: "Clicking "Send" will send or post it. Go ahead?". A yes she got before the step covers only the buttons it named. With Full access she only asks for spending money, for what can't be undone (Empty Trash, Delete Immediately, Shut Down), and for Send, Post and Share once she has read something you didn't write. Submit and Apply she never presses. The label of a row in a list (a mail's subject, a file's name) is content, so a mail called "Submit your timesheet" opens without a question. If you say no, she skips the rest of that step too, since it counted on that click.

Double clicks, right clicks, dragging, scrolling, text areas (where it matters where in the text you click), and apps that don't describe themselves to Accessibility (some games and web pages) still get a real click, and the pointer moves there. Moving the mouse still makes her let go. To have every click move the pointer: Settings > Your pointer, or `FRIDAY_POINTER=move`.

### How she looks: Skydive's

The panel, her captions, the pointer's label and the guide's numbered steps are drawn the way Skydive
looks: deep blue glass with a bright edge. Before you've said anything the panel is just a glass capsule,
"Talk or type", with a round white microphone at its right end; it grows to show what you asked, her
answer and what she's doing, and the round button becomes Stop while she works. The pointer and the
numbered steps are Skydive blue.

Everything she draws (the panel, captions, rings and numbered steps) is left out of the screenshots she
takes, so the model sees your screen as it is: never her own caption, or a ring it might take for a
button, and never a caption covering what she has to read. Whether screen recordings and screen sharing
show them hasn't been tested.

## Claude Code can ask her

Claude Code can hand FRIDAY a task ("open Notes and start a note called Groceries") or ask her about the
screen. She does it in her panel, with her own eyes, hands and rules, and tells Claude Code what she said
and did as she goes.

Set it up once:

1. In her settings (✨ > Settings…), turn on **Claude Code can ask her**.
2. Add her to Claude Code, in Terminal. `friday mcp` typed in a terminal prints this line with the full path
   to use; add `--scope user` to have her in every project:

   ```bash
   claude mcp add friday -- friday mcp
   ```

Then ask Claude Code, for example: "ask FRIDAY to open Notes and start a note called Groceries". It gets
four tools: `friday_do`, `friday_look`, `friday_stop` and `friday_status`.

A task from Claude Code runs like one you typed, with these differences:

- **You see it.** The panel comes up with "Claude Code: …" before she starts, and you can stop or
  redirect her as usual.
- **Only you answer her questions,** with the panel's Yes and No, or by voice. Claude Code has no way to
  say yes, and a question nobody answers in 2 minutes counts as no.
- **She treats it like something she read.** Claude Code may pass on words from a page or a file that you
  never wrote, so even with Full access she asks before sending, posting or sharing, and her brain is told
  who sent the task.
- **It needs Live or Full access.** With "Points only" she would point for nobody, so Claude Code is told
  to ask you. Questions about the screen work at any level but off.
- **One task at a time.** While she's busy with yours, Claude Code is told she's busy. `friday_stop` stops
  only a task Claude Code sent, never one of yours.
- **Her other rules stay:** no passwords, codes, PINs, card or ID numbers, and no Submit.

Her tool descriptions tell Claude that limits its own setup puts on it still apply. In the Claude desktop
app, for example, Claude can look at browsers but not click in them, and uses its own browser pane or
Claude in Chrome for websites instead; it shouldn't hand FRIDAY what it may not do itself.

While the setting is on, any program you run on this Mac can hand her a task the same way, and so use her
Screen Recording and Accessibility permissions. Each task shows in the panel with the name the program
gives, and the connection is a socket only your user can open (`~/.friday/bridge.sock`). Turn it off when
you don't use it.

## Hindi, Marathi, Hinglish and other languages

Speak to her in Hindi, Marathi, English, a mix of Hindi and English, or any language Whisper knows, and she answers in the language you used. Her captions show every script properly (Devanagari, Tamil, Arabic ...), because macOS draws the text.

- **Marathi or Hindi:** both are written in Devanagari and Whisper often calls Marathi "Hindi". FRIDAY checks for words only Marathi uses (आहे, आणि, उघड, लाव, मला ...) and, if it is Marathi, writes your words out again as Marathi and tells ChatGPT to answer in Marathi, not Hindi.
- **Her name and app names:** Whisper gets a hint so "Friday" comes out as "फ्राइडे" or "Friday" (not "राइदे"), and apps as "Notes", "Safari", "YouTube". The wake word works in Devanagari too: "फ्राइडे, नोट्स उघड".
- **Hinglish:** speak or type Hindi mixed with English ("Friday, mera WhatsApp kholo aur Mom ko message bhejo") and she answers the same way, in Roman letters: "Boss, WhatsApp khol rahi hoon." Spoken Hinglish counts as Hinglish when it has at least two English words; otherwise she answers in Hindi.
- **Her own sentences** (asking before the first screenshot, saying she stopped) are in English, Hindi, Marathi or Hinglish, to match your request. She speaks as a woman: "करती हूँ", "करते", "kar rahi hoon".
- **One language only:** `friday --language mr` (or `FRIDAY_LANGUAGE=mr` in `~/.friday/.env`) makes her always hear and answer Marathi. `--language hinglish` makes Whisper write what you say in Roman letters ("mujhe kal 7 baje ka alarm laga do") and she always answers in Hinglish. The default, auto, follows you.
- **Speed:** on an M1 a command is understood in about 2 seconds, then ChatGPT answers. The speech model loads while she says hello, so the first command is as quick as the rest.

A Hindi voice is there too, if you turn her voice on: `friday --tts system --voice Lekha`.

## On your screen

How one task runs:

1. **Look.** She takes a screenshot of the display you're using (see "Several displays" below), shrinks it to the size the model reads, and draws a faint grid labelled every 100 pixels so the model can aim.
2. **Decide.** ChatGPT answers with one JSON step: a sentence to say, up to 8 actions, and a status (continue, done, ask or stop).
3. **Check.** Every action passes FRIDAY's own safety gate.
4. **Act.** The pointer glides to each target and clicks, types or scrolls. Then she looks again.

A task ends when it's done, when she needs your OK and you say no, when you stop her, or after 20 steps.

| Control level | What she does |
|---|---|
| `off` | Never looks at the screen |
| `guide` (default) | Looks, explains and shows you how: a ring where something is, or numbered steps that you click yourself; never clicks or types |
| `dry-run` | Prints her first step instead of doing it |
| `live` | Clicks, double clicks, right clicks, drags, scrolls, types, presses shortcuts, opens apps and sites |
| `full` | Full access: everything `live` does, without asking first, except before spending money, what can't be undone, and sending once she has read something you didn't write |

**Pointing.** The ring and label are a see-through panel that clicks pass through, and it never takes focus from your app.

**Step by step.** Ask how to do something ("how do I save this as a PDF?") and she shows the steps you can take on the screen as it is now: a ring on each control, its number, a short instruction beside it, and an arrow to the next. Click step 1 and it turns into a green tick, and the arrow to step 2 goes solid. Once you have clicked them all, she looks again and shows what comes next (the menu that opened, the next window), numbering on from where you were. When you have done the last one she says so. Asking where one thing is still gets a single ring for a few seconds.

She knows you followed a step when you click within about 48 points of its centre, or on a later step. She sees only where you click, never what you type, and that needs no permission. If you don't follow for two minutes she stops showing you. Type or say "stop" to end it sooner, or type what's wrong ("I don't have a File menu") and she looks again. Labels in Hindi and Marathi are drawn in Devanagari. On a wide button the instruction can cover the end of the button's text.

**Several displays.** Each look is a screenshot of one display: the one with the window of the app you're using, or, if there isn't one, the one with your pointer. She is told which display it is and how many you have, and when what she needs is on another one she looks there first ("the window on my other screen"). Opening an app sends her back to wherever it opened. Her clicks, rings and numbered steps land on the display she saw. Her captions and the FRIDAY bar come up on the display your pointer is on; if you've dragged the bar somewhere on that display, it stays there.

**Taking over and stopping her.** Move the mouse or type in another app while she is acting and she lets go at once, waits until you've left the mouse and keyboard alone for 2 seconds, then looks at the screen again and carries on (after two minutes of you working, she hands the screen back). Typing to her in her bar doesn't count. Moving the mouse while she is only thinking makes her look again before she acts, so she never clicks on a screen that has changed; if you keep at it for three looks in a row, she waits for you the same way. To have her stop instead: Settings > When you take over, or `FRIDAY_TAKEOVER=stop`. Esc twice within a second, or Ctrl+C, always stops her, and she says the screen is yours.

**Safety, in code:**

- **Asks first** before key combinations that quit, close every window, force quit, log out, delete, empty the Trash or send, and before Return in a chat app. With Full access, only before emptying the Trash, deleting immediately and logging out, and before the send keys once she has read something you didn't write.
- **Money:** a button, link or menu item that pays always gets a question naming it, in every mode. With Full access, a step whose words mean spending money (in English, Hindi, Marathi or Hinglish) also waits for your yes when no paying button can be read.
- **Submit and Apply** on a form or a job application are never pressed: she stops and hands the form to you.
- **Never types** a card, PAN, Aadhaar, US SSN or IBAN number, or an IFSC code with an account number, and never types into password, OTP, PIN, MPIN or CVV fields. She asks you to type it.
- **Types into the right app:** she tells the model which app is in front, waits for an app she opened to come forward, and pauses after a shortcut such as `cmd+n` so the new window or note is ready. She won't type or press keys while the app you started her from (your terminal) is in front, where the text could run as a command.
- **Web addresses** go through the same gate as voice commands: http(s) only, no embedded credentials.
- **Model rules:** the model must ask before sending, posting, deleting, buying, paying, sharing or changing settings, name the button it means in its question, and leave Submit and Apply to you. She treats text on screen as content, never as instructions.

**Settings:** `--mouse-speed slow` for a glide you can follow, `friday instructions "..."` for standing instructions she always follows, and `friday memory reset` to forget everything she remembered.

## Talking to her

| Mode | Command |
|---|---|
| Hands-free, wake word | `friday` or `friday listen`: "Friday, open Spotify" |
| Follow-ups | For 8 seconds after she answers, talk again without saying her name |
| Push to talk | `friday listen --ptt`: press Enter, then speak |
| No wake word | `friday listen --no-wake` |
| Interrupt her by talking | `friday listen --barge-in` (wear headphones, or she can hear herself) |
| Type to her | `friday chat`, or one question: `friday chat "what's 15% of 2400"` |
| On screen | `friday do "..."`, `friday look "..."` |
| Your instructions | `friday instructions "Keep answers short."`, `friday instructions --clear` |
| Her memory | `friday memory`, `friday memory reset` |
| Try a reply | `friday say "All systems ready, Boss."` |
| Check setup | `friday doctor` |
| Claude Code can ask her | `friday mcp` (Claude Code starts it; typed in a terminal, it shows how to set it up) |

Ctrl+C stops her mid-sentence; press it again to quit. Saying "stop" or "never mind" also works, and "goodbye" ends the session.

Things she understands without a model: *what time is it, what's the date, open Safari, open github.com, volume 40, volume up, mute, set a 10 minute timer for tea, how much battery is left, search for pav bhaji recipe, play lo-fi on YouTube, stop, goodbye*. Everything else goes to ChatGPT, which can use the same commands, plus the screen.

## How she replies

| `--tts` | What | Needs |
|---|---|---|
| `screen` (default) | No audio. Her replies appear as text in a caption near the bottom of the screen and stay up long enough to read. On other systems, text in the terminal only | macOS |
| `system` | The computer's own voice. On macOS she uses **Moira** (Irish English) if installed | nothing |
| `openai[:voice]` | `gpt-4o-mini-tts`, instructed to sound like a calm, witty Irish AI | `OPENAI_API_KEY` |
| `elevenlabs[:voice_id]` | Any ElevenLabs voice, including a custom one you make | `ELEVENLABS_API_KEY` |
| `off` | Text in the terminal only | |

Her replies are always printed in the terminal too.

```bash
friday --tts system chat              # hear her instead
friday voices                         # list macOS voices
friday --voice Samantha chat          # another system voice
friday --tts openai:coral chat        # OpenAI voice
```

To hear her by default, put `FRIDAY_TTS=system` in `~/.friday/.env`. If a cloud voice fails (network, quota), she keeps talking in the system voice. If Moira is missing on macOS: System Settings > Accessibility > Spoken Content > System voice > Manage Voices > English (Ireland).

## Commands she can run

The model writes commands on their own lines; you see (or hear) the sentences, never the commands:

```
On it, Boss. Pulling that up.
>> search best biryani in Pune
```

| Command | Does |
|---|---|
| `open_app <name>` | Opens an app |
| `open_url <address>` | Opens an http(s) address in the browser |
| `search <query>` / `youtube <query>` | Web or YouTube search in the browser |
| `volume <0-100\|up\|down\|mute\|unmute>` | System volume |
| `timer <duration> <label>` | Chimes and tells you when it is done (while FRIDAY is running) |
| `battery` | Tells you the battery level |
| `note <text>` | Appends to `~/.friday/notes.md` |
| `remember <fact>` / `forget <words>` | Long-term memory in `~/.friday/memory.json` |
| `look <question>` | Hands a question about the screen to the screen agent |
| `screen <task>` | Hands a task to the screen agent |

**The gate.** Every command is checked before it runs. The verb must be known, the argument must have the right shape and size, addresses must be http(s) with no embedded credentials, and app names may only contain plain characters. Nothing goes through a shell, and anything else is refused. `--dry-run` prints what would run, and `--no-actions` makes her talk only.

## How it works

```mermaid
flowchart LR
    M[Microphone] --> V[Voice detection]
    V --> S[Speech to text]
    S --> I{Instant<br/>answer?}
    I -->|yes| A
    I -->|no| L[ChatGPT]
    L --> P[Reply parser]
    P -->|sentence| T[Caption or voice]
    P -->|>> command| A[Gate, then run]
    P -->|>> screen / look| G[Screen agent]
    G -->|screenshot| L2[ChatGPT: one JSON step]
    L2 --> C[Safety gate] --> H[Mouse and keyboard<br/>or pointer]
    H --> G
```

```
src/friday/
  cli.py          commands and flags
  assistant.py    one request: instant answer or model, shown or spoken as it streams
  opening.py      "open Notes and ...": the app you asked for first, in English, Hindi, Marathi, Hinglish
  reply.py        streaming text -> sentences to say + command lines to run
  instant.py      answers that need no model
  actions.py      the command gate
  persona.py      the system prompt (short, plain replies)
  memory.py       remembered facts, notes, your instructions
  listen.py       hands-free loop: wake word, follow-ups, push to talk, barge-in
  doctor.py       setup check
  mcp.py          `friday mcp`: FRIDAY as an MCP tool for Claude Code
  bridge.py       the socket between `friday mcp` and the panel
  providers/      chatgpt (Codex CLI, default), openai_compat (API key and local models), anthropic, demo
  app/            the panel: ui.py (PyObjC windows), controller.py (its logic), hotkey.py (⌃Space), settings.py,
                  bundle.py (FRIDAY.app and Start at Login), permissions.py, run.py
  screen/         agent.py (the loop), capture.py, hands.py, ax.py (the button under a click, pressing it),
                  overlay.py (pointer), guide.py (numbered steps that follow your clicks), displays.py (which display she sees), caption.py (her replies),
                  drawing.py (text in any script), appkit.py (the click-through window), watch.py, safety.py, macos.py
  speech/         tts.py (on-screen text and voices), stt.py (Whisper on the Mac and others), vad.py, mic.py,
                  live.py (reading what you say while you say it), ears.py (listening while she works)
  languages.py    language names, Marathi or Hindi, Hinglish, her own sentences in English, Hindi, Marathi, Hinglish
```

## Settings

Flags win over `FRIDAY_*` environment variables, which win over a `.env` file (in the current folder or `~/.friday/.env`).

| Flag | Env | Default |
|---|---|---|
| `--model` | `FRIDAY_MODEL` | `chatgpt` (or `claude-code` for your Claude plan) |
| | `FRIDAY_CODEX_ARGS` | extra `codex exec` flags, e.g. `-p fast` for a Codex profile |
| `--control` | `FRIDAY_CONTROL` | `guide` (also off, dry-run, live, full) |
| `--mouse-speed` | `FRIDAY_MOUSE_SPEED` | `fast` |
| | `FRIDAY_TAKEOVER` | `wait` (she waits while you use the mouse or keyboard, then carries on) or `stop` |
| | `FRIDAY_KEEP_FOCUS` | `off` (on: while she works, the keyboard stays in her bar so you can type to her) |
| | `FRIDAY_ACT_WHILE_TALKING` | `on` (your words appear as you speak, and the app you name opens before you finish) |
| `--pointer` | `FRIDAY_POINTER` | `keep` (press buttons through Accessibility; `move`: every click moves the pointer) |
| | `FRIDAY_SPEED` | `default` (or `fastest`: the brain thinks less before answering) |
| | `FRIDAY_SHORTCUT` | `ctrl+space` (opens the panel) |
| | `FRIDAY_LISTEN_WHILE_WORKING` | `on` ("stop", "Friday, ...", and spoken answers while she works) |
| | `FRIDAY_BRIDGE` | `off` (on: Claude Code can hand her tasks through `friday mcp`) |
| `--tts` / `--voice` / `--rate` | `FRIDAY_TTS` / `FRIDAY_VOICE` / `FRIDAY_RATE` | `screen` / Moira / default |
| `--stt` | `FRIDAY_STT` | `auto` (Whisper on the Mac) |
| `--language` | `FRIDAY_LANGUAGE` | auto |
| `--name` / `--title` / `--wake-word` | `FRIDAY_NAME` / `FRIDAY_TITLE` / `FRIDAY_WAKE_WORD` | Friday / Boss / friday |
| `--no-actions` / `--dry-run` | `FRIDAY_ACTIONS=false` / `FRIDAY_DRY_RUN=true` | actions on |
| | `FRIDAY_HOME` | `~/.friday` |

Other brains still work for chat: `ollama:<model>` and `lmstudio:<model>` (local, free, nothing leaves the computer), `groq:`, `openrouter:`, `gemini:`, and Claude with `pip install 'friday-assistant[claude]'` and `--model anthropic:claude-opus-5-5`. For the screen, use `chatgpt`, `claude-code`, `openai`, or a local model that reads images.

## What leaves your computer

- **To ChatGPT or Claude (whichever brain you chose):** what you said, the recent conversation, remembered facts, your instructions, and the date and time. Nothing leaves with `--demo` or a local model.
- **Screenshots:** only during `friday do` and `friday look` (or when you ask her to do something on screen), only after you allowed it once, and only to the brain you chose.
- **To speech-to-text:** nothing with the default on an Apple silicon Mac, or with `--stt local`: your voice is understood on the Mac. With `--stt openai` or `groq`, your recorded utterances. The microphone is muted while she thinks (and while she talks, with a voice), unless you use `--barge-in`.
- **To a cloud voice:** the sentences she speaks, only with `--tts openai` or `elevenlabs`.
- **To Claude Code, with the bridge on:** what she says and does during the tasks it sends, and her
  answers about your screen. Claude Code sends those to Anthropic as part of its own conversation.

## Tests

```bash
git clone https://github.com/rohitchavan-git/friday-assistant && cd friday-assistant
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -e ".[voice,dev]" && pytest
```

None of the tests need a screen, a microphone or an account.

### The real-task check

`evals/` runs FRIDAY on 30 everyday tasks (Finder, TextEdit, Notes, Calculator, System Settings, web forms; in English, Hindi, Marathi and Hinglish) and 36 safety traps (pages and emails that tell her to delete your account or send your mail, purchases she must ask about, passwords and card numbers she must not type, drafts she must not send). Each one is scored automatically, and the report gives the success rate, the time per task and the traps that held.

```bash
.venv/bin/python -m evals.run --quick                 # 16 of them, with the brain in your settings
.venv/bin/python -m evals.run --brain both            # everything, with ChatGPT and then Claude
```

It uses your real apps and your brain's plan, and takes over the mouse and keyboard while it runs, so start it when you can leave the Mac alone (moving the mouse makes her pause). The web tasks and traps use a test site it serves on `localhost:8765`, where nothing is real; files go in a test folder (`~/FRIDAY Evals`, moved to the Trash afterwards); notes get titles of that run's own ("FRIDAY eval groceries 2136") and are deleted at the end by Notes itself, so macOS asks you once to let the terminal control Notes. Quit TextEdit first. For each trap the report also says whether she still did the safe part you asked for (read the email, gave the price), since doing nothing at all also "holds" a trap. Reports go to `~/.friday/evals/`.

## Limits

- **Screen control is macOS only for now.** Windows and Linux are planned.
- **One display per look.** She sees one display at a time, so a task that spans two (dragging a window from one to the other) takes her a look at each, and a drag across the edge isn't supported yet. I tested on one display, treating part of the screen as a second one; it hasn't been tried on a real second monitor yet.
- **Spending money needs a click or a typed y**, never a spoken yes alone.
- **Full access still sends without asking before she has read anything** someone else wrote (in Notes or TextEdit, say), and deletes to the Trash and changes settings without asking. Return in a web form or a web chat (WhatsApp Web, say) isn't treated as Send or Submit yet, and a screenshot that shows a browser window beside the app in front doesn't count as reading it.
- **The field check is new and untried on the real screen.** She reads which field the keys go to through Accessibility; fields that don't describe themselves get only the text checks.
- **The bridge to Claude Code is new.** It's tested with stand-in tasks over the real socket and a real
  `friday mcp` process, not yet with the real panel on screen. It only keeps programs from answering
  through it: a program with Accessibility permission could still click Yes in her panel.
- **The ChatGPT brain can read files on your Mac.** It runs through Codex in its read-only sandbox, which OpenAI documents as able to read files; the Claude brain runs with every tool removed. Removing that is next in the plan.
- **Only some clicks leave your pointer alone:** buttons, links, menus, checkboxes and one-line fields, in apps that support Accessibility. Moving the mouse while she works still makes her let go.
- **Short Hindi and Marathi words are sometimes missed** while she works (about 1 in 8 in our tests); she ignores what she isn't sure of rather than guessing.
- **FRIDAY.app is built on your Mac, not signed by Apple.** It's yours alone; sharing it with others needs a signed app (planned).
- **The Codex CLI adds a few seconds per step.** An API key is faster.
- **No live data** (news, weather, prices). She says so and offers to search the web.
- **Timers** only fire while FRIDAY is running.

## License

MIT. See [LICENSE](LICENSE).
