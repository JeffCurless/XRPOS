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

"""The connection to the robot, against a pretend one."""

import queue
import socket
import threading
import time
import unittest
import zlib

from xrpstudio.link import BUSY, LinkError, RobotLink, TcpLink, program_name


class FakeLink:
    """Behaves like the XRPOS shell: echoes, prompts and answers."""

    name = "pretend"

    def __init__(self, lose=(), corrupt=False, old_firmware=False, no_info=False,
                 battery="7.21|on", max_size=32768):
        self.out: queue.Queue[bytes] = queue.Queue()
        self.files: dict[str, bytes] = {}
        self.seen: list[str] = []
        self.rx_name, self.rx_size, self.rx = "", 0, b""
        self.lose = set(lose)               # commands whose answer gets lost
        self.corrupt, self.old = corrupt, old_firmware
        self.no_info = no_info              # XRPOS before 0.4.17
        self.battery = battery              # None: 0.4.17, which has no battery
        self.typed = b""
        self.max_size = max_size            # 4096 before XRPOS 0.5.2
        self.busy = 0                       # stops needed before it is idle
        self.dead = False

    def read(self):
        if self.dead:
            raise LinkError("The robot was disconnected")
        try:
            return self.out.get(timeout=0.02)
        except queue.Empty:
            return b""

    def write(self, data):
        for ch in data:
            if ch == 13:
                line, self.typed = self.typed.decode(), b""
                self.out.put(line.encode() + b"\r\n")
                if line:
                    self.answer(line)
                self.out.put(b"pico> ")
            else:
                self.typed += bytes([ch])
        assert len(self.typed) < 127        # SHELL_LINE_MAX

    def close(self):
        pass

    def say(self, text):
        raw = text.encode() + b"\r\n"
        self.out.put(raw[:5])               # USB splits things anywhere
        self.out.put(raw[5:])

    def answer(self, line):
        self.seen.append(line)
        if self.old:
            self.say("Unknown command: 'prog'  (type 'help')")
            return
        shell, cmd, *args = line.split()
        if shell == "net":
            self.say(f"@net ok {cmd} on XRP-3F7A abcdefgh23 6 1")
            return
        reply = f"@prog ok {cmd}"
        if cmd == "put" and not 20 <= int(args[1]) <= self.max_size:
            reply = "@prog err bad program size"
        elif cmd == "put":
            self.rx_name, self.rx_size, self.rx = args[0], int(args[1]), b""
        elif cmd == "data":
            at = int(args[0])
            self.rx = self.rx[:at] + bytes.fromhex(args[1])
        elif cmd == "end":
            if self.corrupt:
                self.rx = b"x" + self.rx[1:]
            if zlib.crc32(self.rx) != int(args[0], 16) or len(self.rx) != self.rx_size:
                reply = "@prog err the program was damaged on the way"
            else:
                self.files[self.rx_name] = self.rx
        elif cmd == "list":
            for n, d in self.files.items():
                self.say(f"@prog file {n} {len(d)}")
            reply += f" {len(self.files)}"
        elif cmd == "status":
            reply += " running main: running" if self.busy else \
                     " idle -: nothing has run yet"
        elif cmd == "stop":
            self.busy -= self.busy > 0
        elif cmd == "info":
            reply = ("@prog err unknown prog command" if self.no_info else
                     reply + (" 0.4.17" if self.battery is None else " 0.4.18") +
                     "|0.7.4|XRP Beta controller (Pico W)|"
                     "RP2040, dual ARM Cortex-M0+ (133 MHz max)" +
                     ("" if self.battery is None else "|" + self.battery))
        if line in self.lose:
            self.lose.discard(line)
            return
        self.say(reply)


class Link(unittest.TestCase):
    DATA = bytes(range(256)) * 2

    def connect(self, **kw):
        fake = FakeLink(**kw)
        robot = RobotLink(fake, reply_s=0.3)
        self.addCleanup(robot.close)
        return fake, robot

    def events(self, robot, n):
        return [robot.events.get(timeout=1) for _ in range(n)]

    def test_send_and_list(self):
        fake, robot = self.connect()
        done: list[float] = []
        robot.send("square", self.DATA, done.append)
        self.assertEqual(fake.files, {"square": self.DATA})
        self.assertEqual(done[-1], 1.0)
        self.assertEqual(robot.list(), [("square", 512)])

    def test_a_lost_answer_is_tried_again(self):
        fake, robot = self.connect(lose=[f"prog data 48 {self.DATA[48:96].hex()}"])
        robot.send("square", self.DATA)
        self.assertEqual(fake.files["square"], self.DATA)

    def test_damage_is_reported_and_not_stored(self):
        fake, robot = self.connect(corrupt=True)
        with self.assertRaisesRegex(LinkError, "damaged"):
            robot.send("square", self.DATA)
        self.assertEqual(fake.files, {})

    def test_too_big_for_old_firmware(self):
        fake, robot = self.connect(max_size=4096)
        with self.assertRaises(LinkError) as c:
            robot.send("big", bytes(5000))
        self.assertIn("update it", str(c.exception))
        with self.assertRaises(LinkError) as c:     # a size it refuses for another reason
            robot.send("big", bytes(10))
        self.assertEqual(str(c.exception), "bad program size")
        fake.max_size = 32768                       # new firmware: too big for any
        with self.assertRaises(LinkError) as c:
            robot.send("big", bytes(40000))
        self.assertEqual(str(c.exception), "bad program size")
        self.assertEqual(fake.files, {})

    def test_old_firmware(self):
        with self.assertRaisesRegex(LinkError, "newer XRPOS"):
            self.connect(old_firmware=True)

    def test_program_output_among_prompts_and_echo(self):
        fake, robot = self.connect()
        fake.out.put(b"pico> prog st\r| hello 1\r\n\r|+long \xc3")
        fake.out.put(b"\r\n\r| \xa9 end\r\n\r| \r\npico> \r@prog error 3 cannot ")
        fake.out.put(b"divide by zero\r\n")
        self.assertEqual(self.events(robot, 4), [
            ("output", "hello 1"), ("output", "long \u00e9 end"), ("output", ""),
            ("error", "3 cannot divide by zero")])

    def test_make_idle(self):
        fake, robot = self.connect()
        fake.busy = 2
        robot.make_idle()
        self.assertEqual(fake.seen.count("prog stop"), 2)
        fake.busy = 10 ** 6
        with self.assertRaisesRegex(LinkError, "will not stop"):
            robot.make_idle()

    def test_stop_does_not_wait_for_a_transfer(self):
        fake, robot = self.connect()
        stopper = threading.Thread(target=robot.stop)

        def progress(_fraction):
            if not stopper.ident:
                stopper.start()
                while not robot._stop_wanted.is_set():  # pylint: disable=protected-access
                    time.sleep(0.001)
        robot.send("square", self.DATA, progress)
        stopper.join(2)
        self.assertEqual(fake.files["square"], self.DATA)
        self.assertEqual(fake.seen.count("prog stop"), 1)
        # Straight after the piece being sent when it was asked for.
        self.assertEqual(fake.seen.index("prog stop"),
                         [s[:11] for s in fake.seen].index("prog data 0") + 1)

    def test_a_stop_that_fails_is_not_done_later(self):
        fake, robot = self.connect(lose=["prog stop"])
        with self.assertRaisesRegex(LinkError, "did not answer"):
            robot.stop()
        robot.send("square", self.DATA)
        self.assertEqual(fake.seen.count("prog stop"), 1)

    def test_a_damaged_answer_does_not_end_the_connection(self):
        fake, robot = self.connect()
        fake.files = {"square": b"abc", "sq 5x2": b""}
        real, fake.say = fake.say, lambda text: real(text.replace("5x2 0", "5x2"))
        with self.assertRaisesRegex(LinkError, "damaged"):
            robot.list()
        del fake.files["sq 5x2"]
        self.assertEqual(robot.list(), [("square", 3)])
        fake.say = lambda text: real("@net ok on XRP")
        with self.assertRaisesRegex(LinkError, "damaged"):
            robot.wifi("on")

    def test_unplugged(self):
        fake, robot = self.connect()
        fake.dead = True
        self.assertEqual(self.events(robot, 1)[0][0], "lost")

    def test_names(self):
        for stem, want in (("square", "square"), ("my robot!", "my_robot"),
                           ("a_very_long_name", "a_very_long"), ("\u00e9\u00e9", "program"),
                           ("", "program"), ("1_square", "1_square")):
            self.assertEqual(program_name(stem), want)

    def test_info(self):
        _, robot = self.connect()
        chip = {"picoos": "0.7.4", "board": "XRP Beta controller (Pico W)",
                "chip": "RP2040, dual ARM Cortex-M0+ (133 MHz max)"}
        self.assertEqual(robot.info(), {"xrpos": "0.4.18", **chip,
                                        "battery": 7.21, "motor_power": True})
        _, robot = self.connect(battery="3.10|off")
        info = robot.info()
        self.assertEqual((info["battery"], info["motor_power"]), (3.1, False))
        _, robot = self.connect(battery=None)
        self.assertEqual(robot.info(), {"xrpos": "0.4.17", **chip})
        _, robot = self.connect(battery="7.2")
        with self.assertRaises(LinkError):
            robot.info()
        _, robot = self.connect(no_info=True)
        self.assertIsNone(robot.info())

    def test_wifi_settings(self):
        fake, robot = self.connect()
        self.assertEqual(robot.wifi("on"), (True, "XRP-3F7A", "abcdefgh23", 6))
        self.assertEqual(fake.seen[-1], "net on")


class Tcp(unittest.TestCase):
    """TcpLink against a socket on this computer."""

    def serve(self, talk):
        server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(server.close)

        def body():
            conn, _ = server.accept()
            with conn:
                talk(conn)
        thread = threading.Thread(target=body, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        return TcpLink("127.0.0.1", server.getsockname()[1])

    def test_send(self):
        fake, over = FakeLink(), threading.Event()

        def talk(conn):
            conn.settimeout(0.01)
            while not over.is_set():
                try:
                    fake.write(conn.recv(100))
                except socket.timeout:
                    pass
                while not fake.out.empty():
                    conn.sendall(fake.out.get())
        robot = RobotLink(self.serve(talk), reply_s=1)
        robot.send("square", Link.DATA)
        self.assertEqual(fake.files, {"square": Link.DATA})
        over.set()
        self.assertEqual(robot.events.get(timeout=2),
                         ("lost", "The WiFi connection to the robot was lost"))
        with self.assertRaisesRegex(LinkError, "WiFi connection"):
            robot.status()
        robot.close()

    def test_robot_in_use(self):
        def talk(conn):
            conn.sendall(BUSY[:7])
            conn.sendall(BUSY[7:] + b"\r\n")
            conn.recv(1)
        with self.assertRaisesRegex(LinkError, "Another computer"):
            RobotLink(self.serve(talk), reply_s=1)

    def test_nothing_there(self):
        with socket.create_server(("127.0.0.1", 0)) as s:
            port = s.getsockname()[1]
        with self.assertRaisesRegex(LinkError, "USB cable, or join"):
            TcpLink("127.0.0.1", port, timeout=0.5)


if __name__ == "__main__":
    unittest.main()
