"""SKIPPER.app: open SKIPPER like any Mac app (Spotlight, Launchpad, at login), with its own permissions.

The app is a small launcher compiled on this Mac. It starts `python -m skipper app` as its child, so
macOS asks for (and remembers) Microphone, Screen Recording and Accessibility for SKIPPER itself,
not for the terminal.

The launcher never changes. macOS knows an app that isn't signed by a developer by the exact bytes of
its program: a rebuilt launcher counts as a new app, and switches that still look on in System Settings
stop working. So what the launcher starts (Python, the PATH, the log) isn't built into it: it reads them
at launch from launch.conf, which can change as often as it likes, and SKIPPER takes the PATH from
launch.conf when he starts (`apply_launch_conf`).

Before 0.15 he was FRIDAY: FRIDAY.app, with its own ID and launcher. Installing SKIPPER.app moves that app
to the Trash and carries Start at Login over (`retire_old_app`). macOS sees SKIPPER as a new app, so it
asks for his permissions once more.
"""

from __future__ import annotations

import hashlib
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BUNDLE_ID = "local.skipper.assistant"
APP_PATH = Path.home() / "Applications" / "SKIPPER.app"
EXE = "SKIPPER"  # the launcher's file, in Contents/MacOS
LOGIN_AGENT = Path.home() / "Library" / "LaunchAgents" / f"{BUNDLE_ID}.plist"
IN_APP_ENV = "SKIPPER_APP_BUNDLE"  # set by the launcher: we are running as SKIPPER.app
# What the launcher starts, read at every launch (the launcher looks for it under $HOME)
LAUNCH_CONF = Path.home() / "Library" / "Application Support" / "SKIPPER" / "launch.conf"
# The app before 0.15, under his former name: replaced by SKIPPER.app when you install it
OLD_BUNDLE_ID = "local.friday.assistant"
OLD_APP_PATH = Path.home() / "Applications" / "FRIDAY.app"
OLD_EXE = "FRIDAY"
OLD_LOGIN_AGENT = Path.home() / "Library" / "LaunchAgents" / f"{OLD_BUNDLE_ID}.plist"
OLD_LAUNCH_CONF = Path.home() / "Library" / "Application Support" / "FRIDAY" / "launch.conf"
TRASH = Path.home() / ".Trash"

INFO = {
    "CFBundleIdentifier": BUNDLE_ID,
    "CFBundleName": "SKIPPER",
    "CFBundleDisplayName": "SKIPPER",
    "CFBundleExecutable": EXE,
    "CFBundleIconFile": EXE,
    "CFBundlePackageType": "APPL",
    "CFBundleShortVersionString": "1.0",  # the launcher's version, kept fixed (see the module notes)
    "CFBundleVersion": "1",
    "LSUIElement": True,  # a menu bar app: no Dock icon
    "LSMinimumSystemVersion": "12.0",
    "NSHighResolutionCapable": True,
    "NSMicrophoneUsageDescription": "SKIPPER listens when you press the microphone, and for the wake word if you turn that on.",
    "NSAppleEventsUsageDescription": "SKIPPER opens and controls apps when you ask him to.",
}

_LAUNCHER = r"""
/* SKIPPER.app's launcher. It never changes, so macOS keeps knowing it as the same app and keeps its
   permissions: what it starts is read at launch from launch.conf (Python, PATH, log: one per line). */
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

extern char **environ;
static pid_t child = 0;

static void forward(int sig) { if (child > 0) kill(child, sig); }

static int read_line(FILE *f, char *buf, size_t size) {
    if (!fgets(buf, (int)size, f)) return 0;
    size_t n = strlen(buf);
    while (n && (buf[n - 1] == '\n' || buf[n - 1] == '\r')) buf[--n] = 0;
    return n > 0;
}

static int set_up_again(void) {
    char *argv[] = {"/usr/bin/osascript", "-e",
                    "display alert \"SKIPPER needs setting up again\" message "
                    "\"In Terminal, run: skipper install-app\"", NULL};
    pid_t pid;
    if (posix_spawn(&pid, argv[0], NULL, NULL, argv, environ) == 0) waitpid(pid, NULL, 0);
    return 78;
}

int main(void) {
    static char conf[PATH_MAX], python[PATH_MAX], path[32768], output_log[PATH_MAX];
    const char *home = getenv("HOME");
    if (!home) return set_up_again();
    snprintf(conf, sizeof conf, "%s/Library/Application Support/SKIPPER/launch.conf", home);
    FILE *f = fopen(conf, "r");
    if (!f) return set_up_again();
    int ok = read_line(f, python, sizeof python) && read_line(f, path, sizeof path)
             && read_line(f, output_log, sizeof output_log);
    fclose(f);
    if (!ok || access(python, X_OK) != 0) return set_up_again();
    setenv("PATH", path, 1);
    setenv("SKIPPER_APP_BUNDLE", "1", 1);
    char *argv[] = {python, "-m", "skipper", "app", NULL};
    posix_spawn_file_actions_t files;
    posix_spawn_file_actions_init(&files);
    posix_spawn_file_actions_addopen(&files, 0, "/dev/null", O_RDONLY, 0);
    posix_spawn_file_actions_addopen(&files, 1, output_log, O_WRONLY | O_CREAT | O_APPEND, 0644);
    posix_spawn_file_actions_adddup2(&files, 1, 2);
    signal(SIGTERM, forward);
    signal(SIGINT, forward);
    signal(SIGHUP, forward);
    if (posix_spawn(&child, argv[0], &files, NULL, argv, environ) != 0) return set_up_again();
    int status = 0;
    while (waitpid(child, &status, 0) < 0 && errno == EINTR) {}
    return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}
"""

class InstallError(RuntimeError):
    pass


def _c(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def launcher_source() -> str:
    """The launcher's C source: the same on every Mac and in every version."""
    return _LAUNCHER


def launch_conf_text(python: str, path: str, output_log: str) -> str:
    for value in (python, path, output_log):
        if not value or "\n" in value or "\r" in value:
            raise InstallError(f"Can't start SKIPPER from {value!r}: a path with a line break in it")
    return f"{python}\n{path}\n{output_log}\n"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def apply_launch_conf(conf: Path | None = None, environ=None) -> None:
    """Running as SKIPPER.app: use the PATH from launch.conf (an older launcher sets the one it was built
    with), so he finds `codex` and `claude` where your terminal does."""
    environ = os.environ if environ is None else environ
    try:
        lines = (conf or LAUNCH_CONF).read_text().splitlines()
    except OSError:
        return
    if len(lines) >= 2 and lines[1].strip():
        environ["PATH"] = lines[1].strip()


# Folders that come and go (a tool's per-session folder, temporary files): kept out of the app's PATH, or
# every install would build a different launcher, and macOS would ask for SKIPPER's permissions again.
_PASSING = ("/.claude/", "/tmp/", "/private/tmp/", "/var/folders/", "/private/var/folders/", "/var/run/")


def app_path_env(current: str | None = None) -> str:
    """The PATH the app runs with: this terminal's, so it finds `codex` as the terminal does (without
    folders that change from one session to the next)."""
    parts: list[str] = []
    for p in (current if current is not None else os.environ.get("PATH", "")).split(":"):
        if p and p not in parts and not any(t in p.rstrip("/") + "/" for t in _PASSING):
            parts.append(p)
    for extra in (str(Path.home() / ".local" / "bin"), "/opt/homebrew/bin", "/usr/local/bin",
                  "/usr/bin", "/bin", "/usr/sbin", "/sbin"):
        if extra not in parts:
            parts.append(extra)
    return ":".join(parts)


ICON_VERSION = "name-wave-1"  # change it when the icon's design changes, so installed apps redraw it
ICONS = Path(__file__).parent / "assets"  # icon.png (128 px and up), icon-small.png (smaller): docs/brand


def install_app(home: Path, app: Path = APP_PATH, python: str | None = None, path: str | None = None,
                compiler: str = "cc", conf: Path | None = None, old: Path | None = None,
                agent: Path = LOGIN_AGENT, old_agent: Path | None = None, old_conf: Path | None = None,
                trash: Path = TRASH) -> list[str]:
    """Create or update SKIPPER.app and what it starts. Returns what was done, one line each. `old`,
    `old_agent`, `old_conf`: the app from before 0.15 and its files (`skipper install-app` gives the real
    ones), retired first if they're there."""
    if sys.platform != "darwin":
        raise InstallError("SKIPPER.app is for macOS.")
    if shutil.which(compiler) is None:
        raise InstallError("Building SKIPPER.app needs Apple's command line tools: run `xcode-select --install`.")
    python = python or sys.executable
    conf = conf or LAUNCH_CONF
    home.mkdir(parents=True, exist_ok=True)
    env_path, output_log = app_path_env(path), str(home / "app-output.log")
    done: list[str] = retire_old_app(app, old, agent, old_agent, old_conf, trash)

    text = launch_conf_text(python, env_path, output_log)
    if not conf.exists() or conf.read_text() != text:
        conf.parent.mkdir(parents=True, exist_ok=True)
        conf.write_text(text)
        done.append("set what SKIPPER starts (launch.conf)")
    contents = app / "Contents"
    (contents / "MacOS").mkdir(parents=True, exist_ok=True)
    (contents / "Resources").mkdir(parents=True, exist_ok=True)

    info = contents / "Info.plist"
    data = plistlib.dumps(INFO)
    if not info.exists() or info.read_bytes() != data:
        info.write_bytes(data)
        done.append("wrote Info.plist")

    stamp = contents / "Resources" / "launcher.sha256"
    exe = contents / "MacOS" / EXE
    installed = stamp.read_text().strip() if exe.exists() and stamp.exists() else ""
    if installed != _sha(launcher_source()):
        with tempfile.TemporaryDirectory() as tmp:
            c_file = Path(tmp) / "skipper_launcher.c"
            c_file.write_text(launcher_source())
            out = Path(tmp) / EXE
            r = subprocess.run([compiler, "-O2", "-o", str(out), str(c_file)], capture_output=True, text=True)
            if r.returncode != 0:
                raise InstallError(f"Couldn't build the launcher: {r.stderr.strip()[:400]}")
            shutil.move(str(out), exe)
        stamp.write_text(_sha(launcher_source()) + "\n")
        done.append("built the launcher: macOS asks for SKIPPER's permissions this once, and keeps them "
                    "through updates")

    icon = contents / "Resources" / f"{EXE}.icns"
    icon_stamp = contents / "Resources" / "icon.version"
    if not icon.exists() or not icon_stamp.exists() or icon_stamp.read_text().strip() != ICON_VERSION:
        try:  # only the picture changes, so macOS keeps SKIPPER's permissions
            make_icon(icon)
            icon_stamp.write_text(ICON_VERSION + "\n")
            done.append("drew the icon")
        except Exception:  # an icon is nice, not needed
            pass
    subprocess.run(["touch", str(app)], check=False)  # Finder and Spotlight notice the change
    lsregister = ("/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/"
                  "Support/lsregister")
    if Path(lsregister).exists():
        subprocess.run([lsregister, "-f", str(app)], check=False, capture_output=True)
    return done or ["already up to date"]


def iconset_sizes() -> list[tuple[str, int, str]]:
    """(file name, pixels, which picture) for an .iconset: the full icon from 128 px up; below that, the
    capsule larger and with fewer, wider bars, so it stays clear."""
    sizes = []
    for pt in (16, 32, 128, 256, 512):
        for scale, suffix in ((1, ""), (2, "@2x")):
            px = pt * scale
            sizes.append((f"icon_{pt}x{pt}{suffix}.png", px, "icon.png" if px >= 128 else "icon-small.png"))
    return sizes


def make_icon(target: Path, icons: Path = ICONS) -> None:
    """SKIPPER's logo as an .icns: his talk capsule on deep blue glass, his dot, and the waveform of
    "Rohit Chavan" spoken (docs/brand)."""
    from PIL import Image

    pictures = {name: Image.open(icons / name).convert("RGBA") for name in ("icon.png", "icon-small.png")}
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / f"{EXE}.iconset"
        iconset.mkdir()
        for name, px, picture in iconset_sizes():
            pictures[picture].resize((px, px), Image.LANCZOS).save(iconset / name)
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(target)], check=True,
                       capture_output=True)


def in_app() -> bool:
    return os.environ.get(IN_APP_ENV) == "1"


def _to_trash(item: Path, trash: Path) -> Path:
    """Move it to the Trash (never delete it), under a new name if one like it is there already."""
    trash.mkdir(parents=True, exist_ok=True)
    target = trash / item.name
    n = 2
    while target.exists() or target.is_symlink():
        target = trash / f"{item.stem} {n}{item.suffix}"
        n += 1
    shutil.move(str(item), target)
    return target


def retire_old_app(app: Path = APP_PATH, old: Path | None = OLD_APP_PATH, agent: Path = LOGIN_AGENT,
                   old_agent: Path | None = OLD_LOGIN_AGENT, old_conf: Path | None = OLD_LAUNCH_CONF,
                   trash: Path = TRASH) -> list[str]:
    """Before 0.15 he was FRIDAY.app, with the ID local.friday.assistant and a launcher named FRIDAY.
    Move such an app to the Trash (FRIDAY.app, or SKIPPER.app still holding the old launcher), carry
    Start at Login over to SKIPPER.app, and take away the old app's launch.conf. Returns what was done."""
    done: list[str] = []
    for item in [p for p in (old, app) if p is not None]:
        if (item / "Contents" / "MacOS" / OLD_EXE).exists():
            where = _to_trash(item, trash)
            done.append(f"moved the old {item.name} (FRIDAY's) to the Trash as {where.name}: macOS sees "
                        "SKIPPER as a new app, so it asks for his permissions once more")
            lsregister = ("/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/"
                          "Support/lsregister")
            if Path(lsregister).exists():  # Spotlight forgets it
                subprocess.run([lsregister, "-u", str(item)], check=False, capture_output=True)
    if old_agent is not None and old_agent.exists():
        old_agent.unlink()
        set_login(True, app, agent)
        done.append("moved Start at Login over to SKIPPER.app")
    if old_conf is not None and old_conf.exists():
        old_conf.unlink()
        try:
            old_conf.parent.rmdir()  # only if nothing else is in it
        except OSError:
            pass
    return done


def installed_app(app: Path = APP_PATH) -> Path:
    """The installed app: SKIPPER.app (`skipper install-app` makes it)."""
    return app


def open_installed(app: Path = APP_PATH, run=subprocess.run) -> bool:
    """Open SKIPPER.app instead of starting the panel in this terminal, so macOS gives the permissions to
    SKIPPER and not to the terminal. False when there's no app to open (or we already are it)."""
    if sys.platform != "darwin" or in_app() or not (app / "Contents" / "MacOS" / EXE).exists():
        return False
    return run(["/usr/bin/open", str(app)], check=False).returncode == 0


# ---- start at login ---------------------------------------------------------------------------


def login_enabled(agent: Path = LOGIN_AGENT) -> bool:
    return agent.exists()


def set_login(on: bool, app: Path = APP_PATH, agent: Path = LOGIN_AGENT) -> None:
    """Start SKIPPER.app when you log in (a LaunchAgent that opens it), or stop doing that."""
    if on:
        agent.parent.mkdir(parents=True, exist_ok=True)
        agent.write_bytes(plistlib.dumps({
            "Label": BUNDLE_ID,
            "ProgramArguments": ["/usr/bin/open", "-a", str(app)],
            "RunAtLoad": True,
        }))
    else:
        agent.unlink(missing_ok=True)
