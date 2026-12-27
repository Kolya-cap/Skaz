"""macOS specifics: the global Hotkey, a menu-bar-only app that never takes
focus, and the Widget as an overlay on every Space.

The Hotkey uses Carbon RegisterEventHotKey, like QHotkey and
quickmachotkey. Carbon hotkeys need no Input Monitoring or Accessibility
permission and report both press and release. The app's event loop
delivers them on the main thread.
"""

import ctypes
import itertools
import os
import sys
from collections.abc import Callable
from pathlib import Path

_carbon = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")

# Modifier masks and virtual key codes from HIToolbox Events.h.
COMMAND = 0x0100
SHIFT = 0x0200
OPTION = 0x0800
CONTROL = 0x1000
ALL_MODIFIERS = COMMAND | SHIFT | OPTION | CONTROL
SPACE = 49
ESCAPE = 53
# Keys nobody types with, so they may be the Hotkey on their own: Help
# (Insert on PC keyboards) and F13 to F20.
LONE_KEYS = {114, 105, 107, 113, 106, 64, 79, 80, 90}

# Qt modifier flags. On macOS Qt reports Command as ControlModifier and
# Control as MetaModifier.
_QT_MODIFIERS = {
    0x02000000: SHIFT,
    0x04000000: COMMAND,
    0x08000000: OPTION,
    0x10000000: CONTROL,
}


def modifiers_from_qt(flags: int) -> int:
    """Carbon modifier mask for Qt keyboard modifier flags."""
    return sum(mask for qt, mask in _QT_MODIFIERS.items() if flags & qt)


def _code(name: bytes) -> int:
    return int.from_bytes(name, "big")


_KEYBOARD = _code(b"keyb")
_PRESSED, _RELEASED = 5, 6
_DIRECT_OBJECT = _code(b"----")
_HOTKEY_ID_TYPE = _code(b"hkid")
_SIGNATURE = _code(b"Skaz")
_NOT_HANDLED = -9874
_HOTKEY_TAKEN = -9878


class _EventTypeSpec(ctypes.Structure):
    _fields_ = [("cls", ctypes.c_uint32), ("kind", ctypes.c_uint32)]


class _HotKeyID(ctypes.Structure):
    _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]


_Handler = ctypes.CFUNCTYPE(
    ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p
)

_carbon.GetApplicationEventTarget.restype = ctypes.c_void_p
_carbon.GetEventKind.argtypes = [ctypes.c_void_p]
_carbon.GetEventKind.restype = ctypes.c_uint32
_carbon.GetEventParameter.argtypes = [
    ctypes.c_void_p,
    ctypes.c_uint32,
    ctypes.c_uint32,
    ctypes.c_void_p,
    ctypes.c_ulong,
    ctypes.c_void_p,
    ctypes.c_void_p,
]
_carbon.InstallEventHandler.argtypes = [
    ctypes.c_void_p,
    _Handler,
    ctypes.c_ulong,
    ctypes.POINTER(_EventTypeSpec),
    ctypes.c_void_p,
    ctypes.c_void_p,
]
_carbon.RegisterEventHotKey.argtypes = [
    ctypes.c_uint32,
    ctypes.c_uint32,
    _HotKeyID,
    ctypes.c_void_p,
    ctypes.c_uint32,
    ctypes.POINTER(ctypes.c_void_p),
]
_carbon.UnregisterEventHotKey.argtypes = [ctypes.c_void_p]
_carbon.CopySymbolicHotKeys.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
_carbon.CopySymbolicHotKeys.restype = ctypes.c_int32

_cf = ctypes.CDLL(
    "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
)
_cf.CFArrayGetCount.argtypes = [ctypes.c_void_p]
_cf.CFArrayGetCount.restype = ctypes.c_long
_cf.CFArrayGetValueAtIndex.argtypes = [ctypes.c_void_p, ctypes.c_long]
_cf.CFArrayGetValueAtIndex.restype = ctypes.c_void_p
_cf.CFDictionaryGetValue.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_cf.CFDictionaryGetValue.restype = ctypes.c_void_p
_cf.CFStringCreateWithCString.argtypes = [
    ctypes.c_void_p,
    ctypes.c_char_p,
    ctypes.c_uint32,
]
_cf.CFStringCreateWithCString.restype = ctypes.c_void_p
_cf.CFNumberGetValue.argtypes = [
    ctypes.c_void_p,
    ctypes.c_long,
    ctypes.c_void_p,
]
_cf.CFBooleanGetValue.argtypes = [ctypes.c_void_p]
_cf.CFBooleanGetValue.restype = ctypes.c_bool
_cf.CFRelease.argtypes = [ctypes.c_void_p]


def _cf_string(text: str) -> int:
    utf8 = 0x08000100
    return int(_cf.CFStringCreateWithCString(None, text.encode(), utf8))


def _cf_int(number: int) -> int:
    value = ctypes.c_int32()
    sint32 = 3  # kCFNumberSInt32Type
    _cf.CFNumberGetValue(number, sint32, ctypes.byref(value))
    return value.value


def system_hotkeys() -> set[tuple[int, int]]:
    """(key, modifiers) of every enabled macOS shortcut, such as Spotlight,
    input source switching and screenshots."""
    array = ctypes.c_void_p()
    if _carbon.CopySymbolicHotKeys(ctypes.byref(array)):
        return set()
    names = [
        _cf_string(f"kHISymbolicHotKey{name}")
        for name in ("Code", "Modifiers", "Enabled")
    ]
    code, modifiers, enabled = names
    found = set()
    for i in range(_cf.CFArrayGetCount(array)):
        entry = _cf.CFArrayGetValueAtIndex(array, i)
        flag = _cf.CFDictionaryGetValue(entry, enabled)
        if flag and _cf.CFBooleanGetValue(flag):
            key = _cf_int(_cf.CFDictionaryGetValue(entry, code))
            mask = _cf_int(_cf.CFDictionaryGetValue(entry, modifiers))
            found.add((key, mask & ALL_MODIFIERS))
    for name in names:
        _cf.CFRelease(name)
    _cf.CFRelease(array)
    return found


def hotkey_problem(key: int, modifiers: int) -> str:
    """Why a key combination cannot be the Hotkey, or "" if it can."""
    if not modifiers & (CONTROL | OPTION) and key not in LONE_KEYS:
        return "Add ⌃ or ⌥, or use Help or F13–F20 on their own."
    if (key, modifiers) in system_hotkeys():
        return "macOS already uses it."
    return ""


Callback = Callable[[], None]
_callbacks: dict[int, tuple[Callback, Callback]] = {}
_ids = itertools.count(1)


def _on_event(_call: int | None, event: int | None, _data: int | None) -> int:
    key = _HotKeyID()
    status = _carbon.GetEventParameter(
        event,
        _DIRECT_OBJECT,
        _HOTKEY_ID_TYPE,
        None,
        ctypes.sizeof(key),
        None,
        ctypes.byref(key),
    )
    if status or key.signature != _SIGNATURE or key.id not in _callbacks:
        return _NOT_HANDLED
    on_press, on_release = _callbacks[key.id]
    if _carbon.GetEventKind(event) == _PRESSED:
        on_press()
    else:
        on_release()
    return 0


# Keep a reference: Carbon calls it for as long as the app runs.
_handler = _Handler(_on_event)
_installed = False


def register(
    key: int, modifiers: int, on_press: Callback, on_release: Callback
) -> Callback:
    """Register a global Hotkey and return a function that removes it."""
    global _installed
    target = _carbon.GetApplicationEventTarget()
    if not _installed:
        specs = (_EventTypeSpec * 2)(
            _EventTypeSpec(_KEYBOARD, _PRESSED),
            _EventTypeSpec(_KEYBOARD, _RELEASED),
        )
        if _carbon.InstallEventHandler(target, _handler, 2, specs, None, None):
            raise OSError("Could not listen for hotkeys.")
        _installed = True
    hotkey_id = next(_ids)
    ref = ctypes.c_void_p()
    status = _carbon.RegisterEventHotKey(
        key,
        modifiers,
        _HotKeyID(_SIGNATURE, hotkey_id),
        target,
        0,
        ctypes.byref(ref),
    )
    if status == _HOTKEY_TAKEN:
        raise OSError("Another app already uses this hotkey.")
    if status:
        raise OSError(f"Could not register the hotkey (error {status}).")
    _callbacks[hotkey_id] = (on_press, on_release)

    def unregister() -> None:
        _carbon.UnregisterEventHotKey(ref)
        del _callbacks[hotkey_id]

    return unregister


_objc = ctypes.CDLL("/usr/lib/libobjc.dylib")
_objc.objc_getClass.argtypes = [ctypes.c_char_p]
_objc.objc_getClass.restype = ctypes.c_void_p
_objc.sel_registerName.argtypes = [ctypes.c_char_p]
_objc.sel_registerName.restype = ctypes.c_void_p
# objc_msgSend, typed for the call shapes used here.
_send = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(
    ("objc_msgSend", _objc)
)
_send_int = ctypes.CFUNCTYPE(
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong
)(("objc_msgSend", _objc))
_get_int = ctypes.CFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p)(
    ("objc_msgSend", _objc)
)


def _sel(name: str) -> int:
    return int(_objc.sel_registerName(name.encode()))


def prepare_app() -> None:
    """Call before Qt starts: a menu-bar-only app that never takes focus
    from the app the user is typing in."""
    # Qt activates the whole app when it raises a window, and it raises
    # every Tool window it shows.
    os.environ["QT_MAC_SET_RAISE_PROCESS"] = "0"
    nsapp = _objc.objc_getClass(b"NSApplication")
    app = _send(nsapp, _sel("sharedApplication"))
    accessory = 1  # NSApplicationActivationPolicyAccessory
    _send_int(app, _sel("setActivationPolicy:"), accessory)


def make_overlay(view: int) -> None:
    """Turn a Qt Tool window into a panel that does not activate Skaz and
    shows on every Space, also over full-screen apps."""
    window = _send(view, _sel("window"))
    nonactivating = 1 << 7  # NSWindowStyleMaskNonactivatingPanel
    mask = _get_int(window, _sel("styleMask"))
    _send_int(window, _sel("setStyleMask:"), mask | nonactivating)
    # CanJoinAllSpaces | FullScreenAuxiliary
    _send_int(window, _sel("setCollectionBehavior:"), 1 | 1 << 8)


# Opens System Settings at the list of apps that may use the microphone.
MICROPHONE_SETTINGS = (
    "x-apple.systempreferences:com.apple.preference.security"
    "?Privacy_Microphone"
)

# Provides SMAppService, the list of apps macOS opens at login.
ctypes.CDLL(
    "/System/Library/Frameworks/ServiceManagement.framework/ServiceManagement"
)


def _login_item() -> int | None:
    service = _objc.objc_getClass(b"SMAppService")
    item: int | None = _send(service, _sel("mainAppService"))
    return item


def starts_at_login() -> bool:
    enabled = 1  # SMAppServiceStatusEnabled
    return bool(_get_int(_login_item(), _sel("status")) == enabled)


def start_at_login(on: bool) -> str:
    """Turn the start at login on or off; returns a problem or ""."""
    # macOS keeps the path, and a disk image or Downloads may be gone later.
    if on and "Applications" not in Path(sys.executable).parts:
        return "First move Skaz to the Applications folder and open it there."
    action = "registerAndReturnError:" if on else "unregisterAndReturnError:"
    _send_int(_login_item(), _sel(action), 0)
    if starts_at_login() == on:
        return ""
    return "Change it in System Settings > General > Login Items."


def computer() -> str:
    """The chip and the memory, such as "Apple M1, 16 GB"."""
    chip, memory = ctypes.create_string_buffer(64), ctypes.c_uint64()
    for name, value in (
        (b"machdep.cpu.brand_string", chip),
        (b"hw.memsize", memory),
    ):
        size = ctypes.c_size_t(ctypes.sizeof(value))
        ctypes.CDLL(None).sysctlbyname(
            name, ctypes.byref(value), ctypes.byref(size), None, 0
        )
    return f"{chip.value.decode()}, {memory.value / 1024**3:.0f} GB"


def activate() -> None:
    """Bring Skaz to the front, for a window the user types into."""
    nsapp = _objc.objc_getClass(b"NSApplication")
    app = _send(nsapp, _sel("sharedApplication"))
    _send_int(app, _sel("activateIgnoringOtherApps:"), 1)
