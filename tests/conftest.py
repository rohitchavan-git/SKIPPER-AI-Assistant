"""Every test gets its own SKIPPER folder and none of your shell's SKIPPER_ or FRIDAY_ settings, so
nothing reads, writes or moves your real ~/.skipper or the ~/.friday it came from (config.move_old_home)."""

import os

import pytest


@pytest.fixture(autouse=True)
def own_skipper_folder(tmp_path_factory, monkeypatch):
    for name in list(os.environ):
        if name.startswith(("SKIPPER_", "FRIDAY_")):
            monkeypatch.delenv(name)
    monkeypatch.setenv("SKIPPER_HOME", str(tmp_path_factory.mktemp("skipper-home")))
    import subprocess

    from skipper import config

    # your login Keychain is never read or written: every lookup finds nothing (#18)
    monkeypatch.setattr(config, "_security", lambda argv, **kw: subprocess.CompletedProcess(argv, 44, "", ""))
    config._keychain.clear()
