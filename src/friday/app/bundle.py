"""FRIDAY.app: open FRIDAY like any Mac app (Spotlight, Launchpad, at login), with its own permissions.

The app is a small launcher compiled on this Mac. It starts `python -m friday app` as its child, so
macOS asks for (and remembers) Microphone, Screen Recording and Accessibility for FRIDAY itself,
not for the terminal. The launcher is rebuilt only when what it starts changes: a rebuilt launcher
counts as a new app to macOS, and its permissions would have to be given again.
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

BUNDLE_ID = "local.friday.assistant"
APP_PATH = Path.home() / "Applications" / "FRIDAY.app"
LOGIN_AGENT = Path.home() / "Library" / "LaunchAgents" / f"{BUNDLE_ID}.plist"
IN_APP_ENV = "FRIDAY_APP_BUNDLE"  # set by the launcher: we are running as FRIDAY.app

INFO = {
    "CFBundleIdentifier": BUNDLE_ID,
    "CFBundleName": "FRIDAY",
    "CFBundleDisplayName": "FRIDAY",
    "CFBundleExecutable": "FRIDAY",
    "CFBundleIconFile": "FRIDAY",
    "CFBundlePackageType": "APPL",
    "CFBundleShortVersionString": "1.0",  # the launcher's version, kept fixed (see the module notes)
    "CFBundleVersion": "1",
    "LSUIElement": True,  # a menu bar app: no Dock icon
    "LSMinimumSystemVersion": "12.0",
    "NSHighResolutionCapable": True,
    "NSMicrophoneUsageDescription": "FRIDAY listens when you press the microphone.",
    "NSAppleEventsUsageDescription": "FRIDAY opens and controls apps when you ask her to.",
}

_LAUNCHER = r"""
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <spawn.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <unistd.h>

extern char **environ;
static pid_t child = 0;

static void forward(int sig) { if (child > 0) kill(child, sig); }

int main(void) {
    setenv("PATH", PATH_VALUE, 1);
    setenv("FRIDAY_APP_BUNDLE", "1", 1);
    char *argv[] = {PYTHON, "-m", "friday", "app", NULL};
    posix_spawn_file_actions_t files;
    posix_spawn_file_actions_init(&files);
    posix_spawn_file_actions_addopen(&files, 0, "/dev/null", O_RDONLY, 0);
    posix_spawn_file_actions_addopen(&files, 1, OUTPUT_LOG, O_WRONLY | O_CREAT | O_APPEND, 0644);
    posix_spawn_file_actions_adddup2(&files, 1, 2);
    signal(SIGTERM, forward);
    signal(SIGINT, forward);
    signal(SIGHUP, forward);
    if (posix_spawn(&child, argv[0], &files, NULL, argv, environ) != 0) return 1;
    int status = 0;
    while (waitpid(child, &status, 0) < 0 && errno == EINTR) {}
    return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}
"""


class InstallError(RuntimeError):
    pass


def _c(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def launcher_source(python: str, path: str, output_log: str) -> str:
    return (_LAUNCHER.replace("PATH_VALUE", _c(path)).replace("PYTHON", _c(python))
            .replace("OUTPUT_LOG", _c(output_log)))


# Folders that come and go (a tool's per-session folder, temporary files): kept out of the app's PATH, or
# every install would build a different launcher, and macOS would ask for FRIDAY's permissions again.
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


ICON_VERSION = "skydive-blue-1"  # change it when the icon's design changes, so installed apps redraw it


def install_app(home: Path, app: Path = APP_PATH, python: str | None = None, path: str | None = None,
                compiler: str = "cc") -> list[str]:
    """Create or update FRIDAY.app. Returns what was done, one line each."""
    if sys.platform != "darwin":
        raise InstallError("FRIDAY.app is for macOS.")
    if shutil.which(compiler) is None:
        raise InstallError("Building FRIDAY.app needs Apple's command line tools: run `xcode-select --install`.")
    python = python or sys.executable
    home.mkdir(parents=True, exist_ok=True)
    source = launcher_source(python, app_path_env(path), str(home / "app-output.log"))
    done: list[str] = []
    contents = app / "Contents"
    (contents / "MacOS").mkdir(parents=True, exist_ok=True)
    (contents / "Resources").mkdir(parents=True, exist_ok=True)

    info = contents / "Info.plist"
    data = plistlib.dumps(INFO)
    if not info.exists() or info.read_bytes() != data:
        info.write_bytes(data)
        done.append("wrote Info.plist")

    stamp = contents / "Resources" / "launcher.sha256"
    digest = hashlib.sha256(source.encode()).hexdigest()
    exe = contents / "MacOS" / "FRIDAY"
    if not exe.exists() or not stamp.exists() or stamp.read_text().strip() != digest:
        with tempfile.TemporaryDirectory() as tmp:
            c_file = Path(tmp) / "friday_launcher.c"
            c_file.write_text(source)
            out = Path(tmp) / "FRIDAY"
            r = subprocess.run([compiler, "-O2", "-o", str(out), str(c_file)], capture_output=True, text=True)
            if r.returncode != 0:
                raise InstallError(f"Couldn't build the launcher: {r.stderr.strip()[:400]}")
            shutil.move(str(out), exe)
        stamp.write_text(digest + "\n")
        done.append("built the launcher (macOS will ask for permissions again, for FRIDAY)")

    icon = contents / "Resources" / "FRIDAY.icns"
    icon_stamp = contents / "Resources" / "icon.version"
    if not icon.exists() or not icon_stamp.exists() or icon_stamp.read_text().strip() != ICON_VERSION:
        try:  # only the picture changes, so macOS keeps FRIDAY's permissions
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


def make_icon(target: Path) -> None:
    """A deep blue glass rounded square with a glowing Skydive-blue dot, as an .icns."""
    from PIL import Image, ImageDraw, ImageFilter

    size = 1024
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([100, 100, 924, 924], 190, fill=(38, 47, 84, 255))
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([352, 352, 672, 672], fill=(88, 150, 255, 200))
    im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(60)))
    ImageDraw.Draw(im).ellipse([402, 402, 622, 622], fill=(170, 205, 255, 255))
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "FRIDAY.iconset"
        iconset.mkdir()
        for px in (16, 32, 128, 256, 512):
            im.resize((px, px), Image.LANCZOS).save(iconset / f"icon_{px}x{px}.png")
            im.resize((px * 2, px * 2), Image.LANCZOS).save(iconset / f"icon_{px}x{px}@2x.png")
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(target)], check=True,
                       capture_output=True)


def in_app() -> bool:
    return os.environ.get(IN_APP_ENV) == "1"


# ---- start at login ---------------------------------------------------------------------------


def login_enabled(agent: Path = LOGIN_AGENT) -> bool:
    return agent.exists()


def set_login(on: bool, app: Path = APP_PATH, agent: Path = LOGIN_AGENT) -> None:
    """Start FRIDAY.app when you log in (a LaunchAgent that opens it), or stop doing that."""
    if on:
        agent.parent.mkdir(parents=True, exist_ok=True)
        agent.write_bytes(plistlib.dumps({
            "Label": BUNDLE_ID,
            "ProgramArguments": ["/usr/bin/open", "-a", str(app)],
            "RunAtLoad": True,
        }))
    else:
        agent.unlink(missing_ok=True)
