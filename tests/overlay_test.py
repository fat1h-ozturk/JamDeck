"""Sayaç overlay'i sahipsiz / kapatılamaz kalmamalı.

Çalıştır: python tests/overlay_test.py
Derlenmiş exe ile: JAMDECK_EXE=dist/JamDeck/JamDeck.exe python tests/overlay_test.py
"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXE = os.environ.get("JAMDECK_EXE")
BASE = [EXE] if EXE else [sys.executable, str(ROOT / "main.py")]
if not EXE:
    os.environ.setdefault("TCL_LIBRARY", str(Path(sys.base_prefix, "tcl", "tcl8.6")))
    os.environ.setdefault("TK_LIBRARY", str(Path(sys.base_prefix, "tcl", "tk8.6")))
u32 = ctypes.windll.user32
fails = []


def step(name, ok, extra=""):
    print(("PASS  " if ok else "FAIL  ") + name, extra, flush=True)
    if not ok:
        fails.append(name)


def find_windows(pid):
    import psutil
    try:
        p = psutil.Process(pid)
        pids = {pid} | {c.pid for c in p.children(recursive=True)}
    except psutil.NoSuchProcess:
        return []
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        owner = wintypes.DWORD()
        u32.GetWindowThreadProcessId(h, ctypes.byref(owner))
        if owner.value in pids and u32.IsWindowVisible(h):
            r = wintypes.RECT()
            u32.GetWindowRect(h, ctypes.byref(r))
            out.append((h, r.right - r.left))
        return True
    u32.EnumWindows(cb, 0)
    return out


def wait(cond, timeout):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.1)
    return False


def start(minutes, pid):
    return subprocess.Popen(BASE + ["--overlay", str(minutes), "#00f2ff", str(pid)])


def post(p, *messages):
    """Mesajları overlay'in tüm (alt) pencerelerine yolla."""
    for h, _ in find_windows(p.pid):
        targets = [h]

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(c, _):
            targets.append(c)
            return True
        u32.EnumChildWindows(h, cb, 0)
        for c in targets:
            for m in messages:
                u32.PostMessageW(c, *m)


CLICK = ((0x0201, 1, 0x00050005), (0x0202, 0, 0x00050005))
SRC_ENV = dict(os.environ,
               TCL_LIBRARY=str(Path(sys.base_prefix, "tcl", "tcl8.6")),
               TK_LIBRARY=str(Path(sys.base_prefix, "tcl", "tk8.6")))
INPROC = """
import sys, tkinter as tk
from backend import overlay
ev, early = sys.argv[1], sys.argv[2] == "1"
class Root(tk.Tk):
    def __init__(self):
        super().__init__()
        self.after(1500 if early else 4000, self.fire)
    def fire(self):
        w = self  # en içteki etiket: gerçek tıklama da oraya düşer
        while "Button" in ev and w.winfo_children():
            w = w.winfo_children()[0]
        if "Escape" in ev:
            self.focus_force()
        w.event_generate(ev)
tk.Tk = Root
overlay.TIMEUP_AUTOCLOSE_SEC = 60  # kapanış yalnız girdiden gelsin
overlay.run_overlay("5" if early else "0.03", "#00f2ff")
"""


def main():
    me = os.getpid()
    parent = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])

    p = start(5, parent.pid)
    step("sayaç penceresi açıldı", wait(lambda: find_windows(p.pid), 15))
    time.sleep(1.5)
    step("ana süreç yaşarken açık kalıyor", p.poll() is None)
    post(p, *CLICK)
    time.sleep(1)
    step("sayarken tıklama kapatmıyor", p.poll() is None)
    parent.kill()
    parent.wait()
    step("ana süreç ölünce kapanıyor", wait(lambda: p.poll() is not None, 5), p.poll())

    p = start(0.03, me)

    def timeup():
        return wait(lambda: any(w > 500 for _, w in find_windows(p.pid)), 15)

    step("SÜRE BİTTİ göründü", timeup())
    t = time.time()
    ok = wait(lambda: p.poll() is not None, 14)
    dt = time.time() - t
    step("kendiliğinden kapandı (~8 sn)", ok and 5 < dt < 11, f"{dt:.1f}s")

    # Tk, PostMessage ile gelen girdiyi güvenilir işlemez: olayı Tk içinden üret
    for name, ev in (("tıklama", "<Button-1>"), ("Esc", "<Escape>")):
        for early in (True, False):
            p = subprocess.Popen([sys.executable, "-c", INPROC, ev, str(int(early))], cwd=ROOT, env=SRC_ENV)
            closed = wait(lambda: p.poll() is not None, 6)
            if early:
                step(name + " sayarken kapatmıyor", not closed, p.poll())
            else:
                step(name + " süre bitince kapatıyor", closed and p.returncode == 0, p.poll())
            p.kill()

    print("\nSONUÇ:", "HATA " + str(fails) if fails else "hepsi geçti")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
