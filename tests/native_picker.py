"""Interact only with common file dialogs owned by the running test instance."""
import ctypes as ct
import os
import time
from ctypes import wintypes as wt
from pathlib import Path

user = ct.WinDLL("user32",use_last_error=True)
ENUM = ct.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
user.SendMessageW.argtypes = [wt.HWND,wt.UINT,wt.WPARAM,wt.LPARAM]
user.SendMessageW.restype = ct.c_ssize_t
user.PostMessageW.argtypes = [wt.HWND,wt.UINT,wt.WPARAM,wt.LPARAM]
user.GetClassNameW.argtypes = [wt.HWND,wt.LPWSTR,ct.c_int]
user.GetDlgCtrlID.argtypes = [wt.HWND]
user.GetWindowThreadProcessId.argtypes = [wt.HWND,ct.POINTER(wt.DWORD)]
user.IsWindowVisible.argtypes = [wt.HWND]


def controls(parent, cls):
    found = []

    @ENUM
    def visit(handle, param):
        pid = wt.DWORD()
        user.GetWindowThreadProcessId(handle,ct.byref(pid))
        if pid.value==os.getpid() and user.IsWindowVisible(handle):
            name = ct.create_unicode_buffer(120)
            user.GetClassNameW(handle,name,len(name))
            if name.value == cls:
                found.append(handle)
        return True

    if parent:
        user.EnumChildWindows(parent,visit,0)
    else:
        user.EnumWindows(visit,0)
    return found


def choose(page, action, path: Path | None):
    page.action(action)
    deadline = time.monotonic()+10
    while not controls(None,"#32770") and time.monotonic()<deadline:
        time.sleep(0.08)
    dialogs = controls(None,"#32770")
    assert len(dialogs)==1, (action,dialogs)
    dialog = dialogs[0]
    try:
        time.sleep(0.4)
        if path is None:
            user.PostMessageW(dialog,0x10,0,0)
        elif action=="folder":
            # The file import above made the test folder the initial selection.
            user.PostMessageW(dialog,0x0111,1,0)
        else:
            edits = controls(dialog,"Edit")
            assert edits, "No filename field"
            file_edit = next((h for h in edits if user.GetDlgCtrlID(h)==1001),edits[-1])
            value = ct.create_unicode_buffer(str(path.resolve()))
            assert user.SendMessageW(file_edit,0x0c,0,ct.addressof(value))
            time.sleep(0.12)
            user.PostMessageW(dialog,0x0111,1,0)
            if action=="output":
                # A folder path in this field navigates to the destination.
                time.sleep(0.6)
                if dialog in controls(None,"#32770"):
                    user.PostMessageW(dialog,0x0111,1,0)
        while controls(None,"#32770") and time.monotonic()<deadline:
            time.sleep(0.09)
        assert not controls(None,"#32770"),"Dialog did not accept input"
        page.wait()
    finally:
        for remaining in controls(None,"#32770"):
            user.PostMessageW(remaining,0x10,0,0)
