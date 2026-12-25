# SKIPPER's logo

His talk capsule, with his glowing dot, and beside the dot the waveform of **"Rohit Chavan"** spoken:
macOS's Hindi voice, Lekha, says रोहित चव्हाण, and each bar is how loud a slice of that is, start to
finish. You can see रो-हित, the pause between the two names, then चव्हाण. The dot is the same one that
sits beside his name in the panel: where you see it, he's there.

| File | What it is |
| --- | --- |
| `icon.svg` | The app icon, 128 px and up: the name in 15 bars |
| `icon-small.svg` | Under 128 px (Finder lists, Spotlight): the capsule larger, the name in 7 wider bars |
| `banner.svg`, `banner.png` | The top of the README |
| `make_logo.py` | Writes the three SVGs. `--from-voice` says the name again and measures it |

The menu bar shows his dot and the name in the same 7 bars (`MENU_BAR_LEVELS` in `src/skipper/app/ui.py`). The app
uses PNGs of the icons in `src/skipper/app/assets/`; `skipper install-app` turns them into SKIPPER.app's
icon (only the picture changes, so macOS keeps his permissions).

**Colours.** The tile is his panel's deep blue glass: `#4B5D96` at the top to `#19203F` at the bottom,
with a white edge at 30 %. The bars run from white to `#B4CEFF`; his dot is white to `#7BA9FF` with a
soft `#8DB6FF` glow. **Type** in the banner: the Mac's system font, as in his panel.

**Making the PNGs again,** on a Mac with Google Chrome, from this folder:

```bash
python3 make_logo.py
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
"$CHROME" --headless=new --hide-scrollbars --default-background-color=00000000 --window-size=1024,1024 --screenshot=icon.png icon.svg
"$CHROME" --headless=new --hide-scrollbars --default-background-color=00000000 --window-size=1024,1024 --screenshot=icon-small.png icon-small.svg
"$CHROME" --headless=new --hide-scrollbars --default-background-color=00000000 --window-size=1280,400 --force-device-scale-factor=2 --screenshot=banner.png banner.svg
```

Then copy `icon.png` and `icon-small.png` (at 128 px) to `src/skipper/app/assets/`, and change
`ICON_VERSION` in `src/skipper/app/bundle.py` so installed apps redraw their icon.
