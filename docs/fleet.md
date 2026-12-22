# Several XRPs together (design, not built yet)

This is a plan for future work. None of it is in XRPOS or XRP Studio yet.

The goal: several XRP robots connected to one computer over WiFi, working
together. They might map an area and report the obstacles, or carry out a
coordinated task. Each robot reports its position, measured from where that
robot started.

Decisions so far (2026-12-16):
- **The computer coordinates.** XRP Fleet Studio runs the fleet. Robots do not talk
  to each other directly; Fleet Studio passes their messages along.
- **Start spots are entered in Fleet Studio,** so that every robot appears on one
  shared map.
- **Two apps on one shared code base:** XRP Studio for one robot, unchanged
  for students, and XRP Fleet Studio for several robots. Fleet Studio has the
  same editor. One installer installs both.

## 1. The main problem
Today each robot is its own WiFi access point (`src/xrp/net.c`,
192.168.77.1, port 7777). A computer has one WiFi radio, so it can be on only
one robot's network at a time. For one computer to control several robots,
they all have to **join one shared network**. The rest of the design builds
on that.

## 2. Two apps, one code base
**XRP Studio** stays the app for one robot, with the window students know and
the book describes. **XRP Fleet Studio** is a second app for several robots.
Both live in the one `studio/xrpstudio/` package and share everything except
their main windows:

| Layer | Modules | Used by |
|---|---|---|
| Language, compiler, VM | `lang.py`, `compiler.py`, `pcode.py`, `vm.py` | both, as today |
| Simulator | `sim.py`, `world.py`, `model.py`, `worlds/` | both; Fleet puts several robots in one world |
| Robot connection | `link.py` (`RobotLink`, `TcpLink`, `SerialLink`) | both; Fleet adds `discovery.py` (listens for beacons) |
| Shared window parts, new `ui.py` | `Editor` and the canvas `View`, moved out of `app.py`; the output pane and its colours; the `in_background` helper; File open and save, Examples and the `may_discard` check; the Help menu | both |
| Dialogs | `dialogs.py` (help, robot info, About, WiFi) | both; About names the app |
| **XRP Studio window** | `app.py`, slimmed down to the one-robot layout and menus | Studio only |
| **XRP Fleet Studio window** | new `fleet_app.py`: the robot list, start spots, the map (live or simulated), Send/Start/Stop all, messages, Save map | Fleet Studio only |

Starting the apps:
- `python3 -m xrpstudio` starts XRP Studio, as today.
- `python3 -m xrpstudio --fleet` starts XRP Fleet Studio. `__main__.py`
  picks the window from that argument.
- In a git checkout, `studio/xrpfleet.py` sits beside
  `studio/xrpstudio.py`.

One installer installs both apps:
- **Linux** (`package` and `packaging/linux/install.sh`):
  - A second launcher, `xrpfleet`, which runs
    `exec python3 -m xrpstudio --fleet`. It goes in `/usr/bin` from the
    .deb and in `~/.local/bin` from the tarball.
  - A second menu entry, `xrpfleet.desktop` ("XRP Fleet Studio", under
    `Categories=Development;`).
  - A second icon, `xrpfleet.png`.
  - `uninstall.sh` removes all three.
- **Windows** (`packaging/windows/xrpos.iss` and
  `.github/workflows/windows-installer.yml`):
  - Still one PyInstaller build. No second 20 MB copy.
  - A second Start-menu shortcut, and optionally one on the desktop:
    "XRP Fleet Studio". It runs `XRP Studio.exe` with
    `Parameters: "--fleet"` and has its own `fleet.ico`.
  - In fleet mode the app sets its own AppUserModelID (ctypes
    `SetCurrentProcessExplicitAppUserModelID`), so the taskbar shows the
    two apps apart.
- Help > About in each app shows that app's name and the shared VERSION.

Rules that keep the code shared:
- Anything about robots, the simulator or the window that both apps could
  use goes in `ui.py`, `link.py` or `sim.py`, not in `app.py` or
  `fleet_app.py`.
- `ui.py` and `fleet_app.py` get the same mypy and pylint settings as
  `app.py` (the overrides in `studio/pyproject.toml`).
- The unit tests cover the shared modules. A small new test builds each
  app's window without showing it, and is skipped when there is no display.
- After the split, `docs/book/build screenshots` must still pass. That shows
  XRP Studio did not change.

## 3. The shared network (the hub)
The robots get a second WiFi mode: **join**. Today's mode, where the robot
makes its own network, stays for use with one robot.

| Hub | Notes |
|---|---|
| The teacher's laptop hotspot | Free. The Raspberry Pi CM5 laptop supports AP mode (`iw list`; NetworkManager says `AP: yes`). Its radio uses one channel at a time and the Pico W works only on 2.4 GHz, so **the laptop leaves its own WiFi while the hotspot runs**: `nmcli dev wifi hotspot ifname wlan0 ssid XRP-FLEET password <pw> band bg`. Expect about 8 robots. School-managed Windows laptops often block Mobile Hotspot, or need an internet connection to share. |
| A travel router with no internet (recommended for school) | About $25 and kept in the kit, with 2.4 GHz on. Enough clients for a class. It is not the school's WiFi, which the school does not allow the robots on. |

The hub's WPA2 password is the only lock: the robot's WiFi shell (netcon) has
no log-in. Use a hub only for the class's robots.

### Robot side (XRPOS, `src/xrp/net.c`)
- New commands:
  - `net join <ssid> <password>`: join that network now and at every power-on.
  - `net on`: go back to the robot's own network.
  - `net off`: turn WiFi off.
- `net.txt` starts with a mode word: `ap <password> <channel>`, as today, or
  `join <ssid> <password>`. An old file without a mode word means `ap`.
- The reply grows:
  `@net ok <cmd> <ap|join|off> <name> <password|-> <channel> <joined> <ip>`.
  Studio's `link.wifi()` must still accept the old, shorter reply.
- Joining can take up to about 30 s (`wifi_connect`: 3 tries of 10 s). It
  runs in the existing `net-start` thread, so the shell and `main.xpc` do not
  wait for it.
- The robot's name stays `XRP-xxxx` (the last two bytes of the MAC address).
  Students can write it on the robot.

### picoOS side (its own release; then update the submodule)
1. **The WiFi shell on a joined network.** `netcon.c` binds the console to the
   access point interface only (`tcp_bind_netif(..., CYW43_ITF_AP)`, line
   362). Add `netcon_start_on(itf)`, or bind to whichever interface is up, so
   the shell answers on port 7777 on a joined network too. It stays one
   computer per robot. That is fine, because Fleet Studio holds one connection to
   each robot.
2. **Rejoin.** `wifi_connect()` does nothing if the link drops later. The
   wifi-poll thread should watch the link and rejoin after a wait (2 s, 4 s,
   and so on up to 30 s). Add `wifi_sta_is_up()`.
3. **UDP broadcast.** `wifi_mcast_*` only sends to multicast groups, and on
   many hubs broadcast gets through more reliably than multicast. Add
   `wifi_udp_broadcast(port, data, len)`, or accept `255.255.255.255` as the
   group. Robots only send broadcasts; they never need to receive them.
4. Check that lwIP has enough memory (`lwipopts.h`) with the joined network,
   netcon and the beacon all running at once.

## 4. Finding the robots
In join mode, each robot broadcasts a UDP **beacon** to port 7778 once a
second:
```
XRP1 <name> <ip> <xrpos> <volts> <idle|running|button|countdown> <program>
```
Fleet Studio listens on port 7778 and lists the robots it hears. A robot that has
been quiet for 5 s is shown as gone. Some hubs block broadcast, so **Add by
address...** also takes an IP address. To connect, Fleet Studio opens
`<ip>:7777` with the existing `TcpLink(host, port)` (`studio/xrpstudio/link.py`)
and uses the existing `RobotLink`.

## 5. Position (odometry) on the robot
A new `src/xrp/odometry.c/.h` updates the position every 10 ms. It runs in
the xrp-ctl loop (`control.c`), right after `imu_update(dt)`:
```
d     = ((ΔL + ΔR) / 2) * XRP_WHEEL_CIRC_CM    ΔL, ΔR: change in wheel turns
                                                (encoded_motor_get_position)
θmid  = (yaw_before + yaw_now) / 2             from imu_get_yaw(), in radians
x    += d * cos(θmid)
y    += d * sin(θmid)
```
- The heading comes from the gyro, not from the difference between the wheels,
  just as in `turn()`. XRP_TRACK_WIDTH_CM is not used.
- The frame: x is forward from the start, y is to the robot's left, and the
  heading is in degrees counter-clockwise from the start. These are the same
  signs as `yaw()`.
- `odometry_reset()` sets x, y and yaw to 0. `prog.c` calls it when a program
  starts (after the countdown or the button), so the position is "from where
  this robot started".
- `drivetrain_reset_encoder_position()` must not throw the position off.
  Odometry keeps its own last count for each wheel. If a count jumps back to 0
  (a reset), it counts that step as no movement.
- The values are guarded by the striped lock in `xrp_board.c`, or kept as
  volatile floats copied out in a short critical section. No new hardware
  spinlock, as CLAUDE.md requires.
- Tests:
  - `xrp pos`: a probe that prints x, y and the heading.
  - An `xrptest` case: drive 50 cm and check that x ≈ 50 and y ≈ 0, within
    3 cm. Then turn 90° left, drive 30 cm, and check that y ≈ 30.

### New student functions
Ids 18 to 31 are free in `studio/xrpstudio/lang.py`.

| id | function | meaning |
|---|---|---|
| 18 | `x()` | cm forward of the start point, along the start heading |
| 19 | `y()` | cm to the left of the start point |
| 20 | `reset_position()` | make this spot (0, 0), facing 0 |
| 21 | `send(n)` | phase 3: give Fleet Studio a number for the other robots |
| 22 | `receive()` | phase 3: the newest number from another robot, or -1 if none has come since the last call |
| 23 | `robot_number()` | phase 3: this robot's number in the fleet (1, 2, ...), or 0 outside a fleet |

Each one has to be added in all of these places together:
- `lang.py`;
- the `XVM_*` ids in `src/vm/xvm.h`;
- the function switch in `src/apps/prog.c` (`case XVM_DRIVE:` and the cases
  after it);
- `studio/xrpstudio/vm.py`;
- `studio/xrpstudio/sim.py`, which already knows the simulated robot's x, y
  and heading.

Then run `cd studio && python3 -m unittest` and `studio/robot_check.py`. The
Help window and the student book get the new functions too, with index entries
such as `\index{x@\code{x()}}`.

## 6. Position reports
- `prog watch on|off` turns on a report line, 5 times a second while a program
  runs. It goes over the robot's existing shell connection:
  ```
  @pos <ms> <x> <y> <heading> <distance>
  ```
  - `ms`: time since the program started.
  - `x`, `y`: in cm, with one decimal.
  - `heading`: in degrees.
  - `distance`: the rangefinder reading in cm (999 = nothing).
- The line comes from its own low-priority thread, or from the VM between
  instructions, and never from xrp-ctl, so printing cannot slow the control
  loop. netcon never waits to print: if the link is slow, it drops lines and
  the robot is not held up.
- Size: about 40 bytes, 5 times a second, or 200 bytes a second per robot.
  That is nothing, even for 10 robots.
- Watch is off unless turned on, so XRP Studio, and the book's
  screenshots, do not change.
- An older XRPOS answers `@prog err` to `watch`. Fleet Studio then lists that robot
  without a position.

## 7. XRP Fleet Studio: the window
Fleet Studio is its own main window, `studio/xrpstudio/fleet_app.py`. It
holds one `RobotLink` per robot, each with its own reader thread, as XRP Studio
does now.

- **Layout:**
  - Left: the shared editor, with one program for the whole fleet.
    `robot_number()` lets that one program do something different on each
    robot. A program per robot could be added later.
  - Right: the map, simulated or live, with the start spots.
  - Bottom: the robot list and the shared output pane.
- **Buttons:** Find robots, Send to all, Start all, Stop all, Simulate,
  Save map.
- **The robot list** shows each robot's name, address, battery and state, and
  its colour on the map.
- **What the buttons do:**
  - **Send to all**: `link.send()` to each robot. Each one first gets the
    existing `info()` check, and robots whose motor power is off are marked.
  - **Start all**: `prog run <name> now` to each robot, sent at the same time
    from separate threads. The starts differ by tens of ms.
  - **Stop all**: `link.stop()` to each robot, in parallel. Each robot's own
    button still stops it.
- **Start spots:** each robot's X and Y (cm) and its heading on the shared
  map. Type them in, or drag the robot's arrow on the map and turn it with
  the mouse wheel. The fleet setup is saved in `fleet.json` beside the
  program.
- **Live map:** it uses the shared canvas `View` (`ui.py`) and `world.py`. A robot reports (x, y, h). With its start spot (sx, sy, sh),
  Fleet Studio places it on the map at:
  ```
  X = sx + x·cos(sh) − y·sin(sh)
  Y = sy + x·sin(sh) + y·cos(sh)
  H = sh + h
  ```
  Each robot is drawn as an arrow with a fading trail.
- **Output:** one pane for all the robots, with each line starting with the
  robot's name.

## 8. Coordination through the computer (phase 3)
- At Start all, Fleet Studio numbers the robots 1 to N, in the list's order, and
  tells each one its number with `prog fleet <k>`. `robot_number()` returns
  it, so one shared program can, for example, send robot 1 left and robot 2
  right.
- `send(n)` prints `@msg <n>`. Fleet Studio passes it to every other running robot
  as `prog msg <from> <n>`. A robot keeps only the newest number, and
  `receive()` returns it once.
- The output pane shows each message, such as `XRP-3F7A → all: 5`.
- Messages are numbers only, because the VM has only numbers. That is enough
  for "I'm done", "I found it in row 3", taking turns, and the like.
- Speed: a message goes through the computer, so expect 20 to 100 ms. That is
  too slow for steering one robot from another; the book should say so.
- Possible later, not planned: rules in Fleet Studio, such as "when robot 1 sends 9,
  start robot 2".

### Simulate: several robots in the simulator (phase 3)
This is Fleet Studio's **Simulate** button. It uses the same `sim.py`, `vm.py`
and `world.py` as XRP Studio. `sim.World` holds a list of robots. Each runs its own `vm.py` interpreter, and
all of them take a step on each tick. `send()` and `receive()` go through the
same relay code that the real robots use. Each robot's `distance()` sees the
other robots as obstacles. With that, students can try a fleet program without
any robots.

## 9. Mapping obstacles (phase 4)
- For each `@pos` line with a distance below 80 cm, Fleet Studio puts an obstacle
  dot, in the robot's colour, at `(X, Y) + distance·(cos H, sin H)`. Readings
  beyond 80 cm are unreliable.
- Fleet Studio also keeps a coarse grid of 5 cm cells and counts how often each cell
  is seen. The map shades a cell by its count, so a single false echo stays
  faint.
- **Save map** writes a CSV of the dots (robot, t, X, Y) and a PNG of the map.
- How accurate to expect it to be, which is worth teaching:
  - The gyro drifts by a few degrees a minute (see the robot-test notes).
  - Wheels slip, more on textured tile.
  - The rangefinder's beam is about 15° wide, so a dot can be off to the side
    by about 0.13 × the distance.
  - Each start spot is measured by hand.

  Expect errors of a few percent of the distance driven. Two robots that see
  the same wall will draw it a few cm apart.
- A student exercise: the robots sweep strips of a room ("robot k drives the
  strip at y = k × 40 cm"), and the map builds up on the screen.

## 10. Phases
Each phase is useful by itself.

| Phase | Work | Done when |
|---|---|---|
| P0 Two apps | Move the shared window parts from `app.py` to `ui.py`, with no change in behaviour. Add Fleet Studio's empty window, `--fleet`, `studio/xrpfleet.py`, and the second launchers, menu entries, icons and shortcuts in both installers. | XRP Studio behaves as before (unit tests and `docs/book/build screenshots` pass), and both apps start from the menu on Linux and Windows. |
| P1 Shared network | picoOS: the WiFi shell on a joined network, rejoining, broadcast. XRPOS: `net join` and the beacon. Fleet Studio: the list of robots found, Add by address, connecting by name. | One Fleet Studio on the laptop hotspot sends programs to 2 robots and runs them, one after the other. |
| P2 Position | `odometry.c`; `x()`, `y()`, `reset_position()`; `prog watch` and `@pos`; Fleet Studio's start spots and live map; Send to all, Start all, Stop all. | 2 robots drive squares from different start spots, and the map shows both, within a few cm of a tape measure. |
| P3 Coordination | `send()`, `receive()`, `robot_number()`; `prog msg` and `prog fleet`; Simulate in Fleet Studio; a book chapter. | Two robots take turns crossing a line, using messages, both in the simulator and on the floor. |
| P4 Mapping | Obstacle dots, the grid, Save map. | Two robots sweep a room with boxes in it, and the saved map shows the boxes. |

XRP Studio itself changes only by gaining the new student functions. Both
apps get them, because `lang.py` is shared.

Each phase:
- bumps VERSION;
- adds an `xrptest` case and an `xrp` probe for each new driver;
- keeps the Studio unit tests and `robot_check.py` passing.

## 11. Risks and open questions
- **Clients per hub.** A Pi hotspot probably takes about 8. Test it with real
  robots.
- **Blocked broadcast.** Some hubs block broadcast, or keep clients apart
  ("client isolation"). Add by address works around blocked broadcast. Client
  isolation would also stop robots reaching each other, but in this design all
  traffic goes through the computer.
- **Memory.** lwIP memory on the Pico with the joined network, netcon and the
  beacon all running at once.
- **Differences between robots.** Batteries and drift vary from robot to
  robot, and Start all leaves tens of ms between starts.
- **In class.** A laptop hotspot takes the laptop off the school WiFi; a
  router does not.
- **Several fleets in one room.** Give each fleet its own hub, SSID and
  channel (1, 6 or 11).
- **Testing at home.** Testing with this laptop's hotspot takes it off the home
  WiFi. Announce each test first, keep it to 10 minutes at most, and always
  rejoin home.
