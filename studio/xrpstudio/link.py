# MIT License with Commons Clause
#
# Copyright (c) 2026 Jeff Curless
#
# Required Notice: Copyright (c) 2026 Jeff Curless.
#
# This software is licensed under the MIT License, subject to the Commons Clause
# License Condition v1.0. You may use, copy, modify, and distribute this software,
# but you may not sell the software itself, offer it as a paid service, or use it
# in a product or service whose value derives substantially from the software
# without prior written permission from the copyright holder.

"""Talk to the real robot.

SerialLink moves bytes over USB and TcpLink over the robot's own WiFi network.
RobotLink speaks the `prog` and `net` shell commands on top of either.
src/apps/prog.c and src/xrp/net.c describe the replies.

RobotLink's methods wait for the robot, so call them from a worker thread, not
from the window's own thread.  What a running program does arrives in
RobotLink.events, a queue of (kind, text):
  "output"                 a line the program printed
  "button" | "countdown"   waiting for the XRP button; about to run main
  "start"                  running
  "done" | "stopped"
  "error"                  text is "<line> <message>"
  "lost"                   the connection has gone
"""

import queue
import re
import select
import socket
import threading
import time
import zlib
from collections.abc import Callable
from typing import Protocol

from .pcode import MAX_FILE, OLD_MAX_FILE

CHUNK = 48                  # bytes of program per line (CHUNK_MAX in prog.c)
NAME_MAX = 11
START_UP = "main"           # runs by itself at power-on (START_UP_NAME in prog.c)
PICO_VID = 0x2E8A
PICO_PIDS = {0x000A, 0x0009, 0x000F}
PROMPT = b"pico> "
WIFI_HOST = "192.168.77.1"  # the same on every robot (WIFI_AP_IP in picoOS)
WIFI_PORT = 7777
BUSY = b"[another computer is connected]"    # NETCON_BUSY in picoOS


class LinkError(Exception):
    """Something went wrong; the message is for the user."""


class Link(Protocol):
    """Moves bytes to and from the robot.  Problems raise LinkError."""

    name: str

    def read(self) -> bytes:
        """Some bytes, or b"" if none came for a moment."""

    def write(self, data: bytes, /) -> None:
        """Send all of data."""

    def close(self) -> None:
        """Let go of the connection."""


def find_port() -> str | None:
    """The serial port of a connected Pico, or None."""
    try:
        # pyserial is only needed for a USB cable.
        import serial.tools.list_ports as lp    # pylint: disable=import-outside-toplevel
    except ImportError:
        raise LinkError("pyserial is not installed. Install it with: "
                        "pip install pyserial") from None
    for p in lp.comports():
        if p.vid == PICO_VID and p.pid in PICO_PIDS:
            return str(p.device)
    return None


class SerialLink:
    """A USB cable."""

    def __init__(self, port: str | None = None) -> None:
        port = port or find_port()
        if port is None:
            raise LinkError("No XRP found. Check the USB cable and that the "
                            "robot is on")
        import serial                   # pylint: disable=import-outside-toplevel
        self.name = port
        self._errors = (serial.SerialException, OSError, TypeError)
        try:
            self._ser = serial.Serial(port, 115200, timeout=0.1, write_timeout=3,
                                      exclusive=True)
        except (serial.SerialException, OSError) as e:
            text = str(e)
            if "lock" in text or "Errno 16" in text or "Access is denied" in text:
                raise LinkError(f"{port} is being used by another program, such "
                                f"as console.py. Close it and try again") from None
            if "Errno 13" in text:
                raise LinkError(f"You do not have permission to use {port}. On "
                                f"Linux, add yourself to the 'dialout' group") from None
            raise LinkError(f"Cannot open {port}: {text}") from None

    def read(self) -> bytes:
        try:
            return bytes(self._ser.read(self._ser.in_waiting or 1))
        except self._errors as e:
            raise LinkError("The robot was disconnected") from e

    def write(self, data: bytes) -> None:
        try:
            self._ser.write(data)
        except self._errors as e:
            raise LinkError("The robot is not answering") from e

    def close(self) -> None:
        try:
            self._ser.close()
        except self._errors:
            pass


class TcpLink:
    """The robot's own WiFi network, which this computer has to have joined."""

    def __init__(self, host: str = WIFI_HOST, port: int = WIFI_PORT,
                 timeout: float = 2.0) -> None:
        self.name = "WiFi"
        self._start = b""
        try:
            self._sock = socket.create_connection((host, port), timeout)
        except OSError:
            raise LinkError("No XRP found. Plug in its USB cable, or join its "
                            "WiFi network (XRP-...) on this computer") from None
        self._sock.settimeout(3)
        self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        # Notice within about 15 s that the robot was switched off.
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        for option, value in (("TCP_KEEPIDLE", 5), ("TCP_KEEPINTVL", 3),
                              ("TCP_KEEPCNT", 3)):
            if hasattr(socket, option):
                self._sock.setsockopt(socket.IPPROTO_TCP, getattr(socket, option), value)

    def read(self) -> bytes:
        try:
            if not select.select([self._sock], [], [], 0.1)[0]:
                return b""
            data = self._sock.recv(4096)
        except (OSError, ValueError) as e:
            raise LinkError(self._why()) from e
        if not data:
            raise LinkError(self._why())
        self._start = (self._start + data)[:len(BUSY)]
        return data

    def _why(self) -> str:
        if self._start == BUSY:
            return "Another computer is using this robot"
        return "The WiFi connection to the robot was lost"

    def write(self, data: bytes) -> None:
        try:
            self._sock.sendall(data)
        except OSError as e:
            raise LinkError(self._why()) from e

    def close(self) -> None:
        self._sock.close()


def open_link() -> Link:
    """USB if a robot is plugged in, otherwise WiFi."""
    usb_problem: LinkError | None = None
    port = None
    try:
        port = find_port()
    except LinkError as e:              # no pyserial; WiFi does not need it
        usb_problem = e
    if port is not None:
        return SerialLink(port)
    try:
        return TcpLink()
    except LinkError as e:
        raise usb_problem or e from None


def program_name(stem: str) -> str:
    """Turn a file name into one the robot accepts."""
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", stem).strip("_")[:NAME_MAX].strip("_")
    return name or "program"


class RobotLink:
    def __init__(self, link: Link, reply_s: float = 3.0) -> None:
        self.link = link
        self.events: queue.Queue[tuple[str, str]] = queue.Queue()
        self._reply_s = reply_s
        self._replies: queue.Queue[tuple[str, str]] = queue.Queue()
        self._files: list[tuple[str, int]] = []
        self._lock = threading.Lock()       # one command at a time
        self._stop_wanted = threading.Event()   # send() must let a stop through
        self._closing = False
        self._partial = b""                 # a long printed line so far
        self._lost: str | None = None       # why the connection ended
        self._thread = threading.Thread(target=self._reader, daemon=True)
        self._thread.start()
        try:
            self._hello()
        except LinkError:
            self.close()
            raise

    def _hello(self) -> None:
        self.link.write(b"\r")              # finish any half-typed line
        for attempt in range(3):            # a robot that just started is slow
            try:
                self.command("status")
                return
            except LinkError:
                if self._lost is not None:
                    raise LinkError(self._lost) from None
                if attempt == 2:
                    raise LinkError("The robot answers, but not to XRP Studio. "
                                    "It may need newer XRPOS firmware (0.2.0 or "
                                    "later)") from None

    def close(self) -> None:
        self._closing = True
        if threading.current_thread() is not self._thread:
            self._thread.join(timeout=1)
        self.link.close()

    # ---- incoming -------------------------------------------------------
    def _reader(self) -> None:
        buf = b""
        while not self._closing:
            try:
                buf += self.link.read()
            except LinkError as e:
                if not self._closing:
                    self._lost = str(e)     # before the reply: see _command
                    self._replies.put(("err", str(e)))
                    self.events.put(("lost", str(e)))
                return
            *lines, buf = re.split(rb"[\r\n]", buf)
            for line in lines:
                self._line(line)

    def _line(self, line: bytes) -> None:
        while line.startswith(PROMPT):
            line = line[len(PROMPT):]
        if line[:2] in (b"| ", b"|+"):
            self._partial += line[2:]
            if line[:2] == b"| ":
                self.events.put(("output", self._partial.decode("utf-8", "replace")))
                self._partial = b""
            return
        if not line.startswith((b"@prog ", b"@net ")):
            return                          # echo, prompts, other output
        kind, _, rest = line.partition(b" ")[2].decode("utf-8", "replace").partition(" ")
        if kind in ("ok", "err"):
            self._replies.put((kind, rest))
        elif kind == "file":
            name, _, size = rest.rpartition(" ")
            if size.isdecimal():            # else damaged: list() will notice
                self._files.append((name, int(size)))
        else:
            self.events.put((kind, rest))

    # ---- commands -------------------------------------------------------
    def command(self, text: str) -> str:
        """Send one prog command; return what follows "ok"."""
        with self._lock:
            return self._command(text)

    def _command(self, text: str, shell: str = "prog") -> str:
        while not self._replies.empty():
            self._replies.get_nowait()
        if self._lost is not None:
            raise LinkError(self._lost)
        self.link.write(f"{shell} {text}\r".encode("ascii"))
        want = text.split()[0]
        while True:
            try:
                kind, rest = self._replies.get(timeout=self._reply_s)
            except queue.Empty:
                raise LinkError("The robot did not answer") from None
            if kind == "err":
                raise LinkError(rest)
            if rest.split(" ")[0] == want:  # skip a late answer to something else
                return rest[len(want):].strip()

    def send(self, name: str, data: bytes,
             progress: Callable[[float], object] = lambda fraction: None) -> None:
        """Store a program on the robot as <name>.xpc."""
        with self._lock:
            try:
                self._command(f"put {name} {len(data)}")
            except LinkError as e:
                if (str(e) == "bad program size"
                        and OLD_MAX_FILE < len(data) <= MAX_FILE):
                    raise LinkError(f"This program is {len(data)} bytes. The robot's "
                                    f"XRPOS only takes {OLD_MAX_FILE}: update it "
                                    f"to 0.5.2 or later") from None
                raise
            for at in range(0, len(data), CHUNK):
                self._stop_if_wanted()
                line = f"data {at} {data[at:at + CHUNK].hex()}"
                try:
                    self._command(line)
                except LinkError as e:
                    if str(e) != "The robot did not answer":
                        raise
                    self._command(line)     # sending a piece twice is harmless
                progress(min(1.0, (at + CHUNK) / len(data)))
            self._stop_if_wanted()
            self._command(f"end {zlib.crc32(data):08x}")

    def run(self, name: str, now: bool = False) -> None:
        self.command(f"run {name}" + (" now" if now else ""))

    def stop(self) -> None:
        """Stop the robot's program, even while another thread is in send()."""
        self._stop_wanted.set()
        with self._lock:
            try:
                self._stop_if_wanted()      # unless send() has done it
            finally:
                self._stop_wanted.clear()

    def _stop_if_wanted(self) -> None:
        if self._stop_wanted.is_set():
            self._command("stop")
            self._stop_wanted.clear()

    def status(self) -> str:
        """For example "idle square: done"."""
        return self.command("status")

    def make_idle(self) -> None:
        """Stop whatever is running and wait until it has ended."""
        for _ in range(30):
            if not self.status().startswith("running"):
                return
            self.stop()
            time.sleep(0.1)
        raise LinkError("The robot's program will not stop")

    def info(self) -> dict[str, object] | None:
        """The robot's XRPOS and picoOS versions, board and chip, and from
        0.4.18 on its battery: "battery" in volts, and "motor_power" True when
        the power switch is on and the battery can drive the motors and servos.

        None if its XRPOS is older than 0.4.17, which cannot say.
        """
        try:
            answer = self.command("info")
        except LinkError as e:
            if str(e) == "unknown prog command":
                return None
            raise
        parts = answer.split("|")
        if len(parts) not in (4, 6):        # 0.4.17 has no battery
            raise LinkError("The robot's answer was damaged. Try again")
        info: dict[str, object] = dict(zip(("xrpos", "picoos", "board", "chip"), parts))
        if len(parts) == 6:
            try:
                info["battery"] = float(parts[4])
            except ValueError:
                raise LinkError("The robot's answer was damaged. Try again") from None
            if parts[5] not in ("on", "off"):
                raise LinkError("The robot's answer was damaged. Try again")
            info["motor_power"] = parts[5] == "on"
        return info

    def list(self) -> "list[tuple[str, int]]":
        """[(name, bytes)] of the programs on the robot."""
        with self._lock:
            self._files = []
            count = self._command("list")
            if count != str(len(self._files)):
                raise LinkError("The robot's answer was damaged. Try again")
            return self._files

    def remove(self, name: str) -> None:
        self.command(f"rm {name}")

    def wifi(self, what: str = "status") -> tuple[bool, str, str, int]:
        """Do `net <what>`; return (on, name, password, channel)."""
        with self._lock:
            answer = self._command(what, "net")
        try:
            on, name, password, channel, _ = answer.split()
            return on == "on", name, password, int(channel)
        except ValueError:
            raise LinkError("The robot's answer was damaged. Try again") from None
