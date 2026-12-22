# XRP Studio

XRP Studio is a desktop app for students. They write a program in a small part
of Python, watch it run on a simulated XRP, then send it to the real robot over
USB or WiFi.

Students who are new to programming can start with the book,
[`book/xrp-student-book.pdf`](book/xrp-student-book.pdf). After changing Studio's window,
messages or simulator, run `docs/book/build screenshots`: it stops if a program or a
main result in the book is no longer right. Read the rest of the numbers yourself.

The book has an index. Its entries are `\index{...}` commands in the chapters, placed
where a term is explained, not at every mention. When you add a section, add entries
for its new words. `\index{drive@\code{drive()}}` sorts as "drive" and prints in code type.

`docs/book/build print` makes the 6 x 9 inch edition for a perfect-bound book:
`xrp-student-book-6x9.pdf` (the inside pages, each centered on 8.5 x 11 inch paper) and
`xrp-student-book-6x9-cover.pdf` (back, spine and front in one piece with 1/8 inch bleed,
on 11 x 17 inch paper, because it is too wide for 8.5 x 11). Every sheet has crop marks
at the cutting lines and dashed bleed marks 1/8 inch outside them. The cover also has
fold marks at the edges of the spine. The PDFs carry a TrimBox and BleedBox for a print
shop. Print at 100% ("actual size"), not "fit to page". The spine's width depends on the paper.
If the printer gives a page thickness, add it: `docs/book/build print 0.0025`. Run it again
after any change to the book.

## Start it
Schools install it with the Windows or Linux installer: see [install.md](install.md).
From a git checkout:
```bash
python3 studio/xrpstudio.py
```
It needs Python 3.10 or newer with Tkinter. On Debian or Raspberry Pi OS,
Tkinter is the `python3-tk` package. Using a real robot also needs pyserial
(`pip install pyserial`) and XRPOS 0.2.0 or later on the robot. WiFi needs 0.4.0.

## Use it
1. Write a program, or pick one from **Examples**.
2. Press **Run** (F5). The robot goes back to its start and runs the program.
3. Press **Stop** (Esc) to end it early.

The simulator's controls are above its world. The **Speed** slider sets how fast the
program runs. You can move it while the program is running:

| Slider | What happens |
|---|---|
| Left of the middle | Each line is highlighted and held before it runs, for up to 1 second at the far left |
| Middle | The speed of the real robot. Only lines that take a while, such as `drive()`, are highlighted |
| Right of the middle | Up to 5 times faster, with no highlight |

Double-click the slider's handle to go back to the middle. The robot and its clock stand
still while a line is held, so a program does the same at every speed.

The **XRP button** is the robot's button: hold the mouse down to hold it. At a slow
speed, hold it until the program gets to the line that reads it. **Slippery floor** makes the wheels slip when the robot spins, as they
did on textured tile. Turns with `turn()` use the gyro, so they still come out
right.

## Run it on the robot
The buttons for the real robot are at the top of the window. The **Robot** menu has the
rest: **Send** (store the program without running it), **Run at power-on**,
**Remove start-up** and **WiFi...**

1. Plug in the USB cable and press **Connect**. Close `console.py` first: only
   one program can use the cable.
2. Press **Send and run**. The program is stored on the robot, which then waits.
3. Put the robot on the floor and press **its own button**. Keep it still for a
   second while the gyro gets ready, then it goes.
4. To stop it, press its button again, or **Stop robot** in the app.

- The motors need the battery switched on. On USB power alone, the sensors work
  but the wheels do not turn. **Send and run** checks first: if the power is off,
  it asks whether to run anyway (XRPOS 0.4.18 or later).
- A program that calls `button()` uses the button itself, so hold the button for
  a second to stop it. The same goes for one waiting in `wait_button()`.
- What the program prints, and any error, appears in the output pane.
- **Unplug the cable before a program drives on the floor.** It can pull the robot
  off course or stop a turn from finishing. After **Send and run** you have 2
  minutes to unplug it and press the robot's button. The program runs without it.
  Or use WiFi, with no cable at all.

Programs stay on the robot after it is switched off. They are ordinary picoOS
files, such as `square.xpc`, named after your file and cut to 11 characters. In
the shell, `prog list` shows them, `prog run square` runs one and `prog rm square`
removes it. Only the compiled program is stored, so keep your `.py` file. A compiled
program can be up to 32 KB (XRPOS 0.5.2 or later; 4 KB before). The robot does not
take a new program while one is running: **Send and run** stops it first, and
**Send** says to stop it.

**Help > Robot info...** asks the connected robot which XRPOS and picoOS it runs,
which board and chip it has, and its battery voltage. If the battery is too low to
drive the motors, most often because the power switch is off, it says so: on USB
power alone the robot runs programs, but its motors and servos do not move. In the
shell, `prog info` gives the same. XRPOS before 0.4.17 cannot say, and 0.4.17 does
not report the battery. If the robot's XRPOS differs from the one this copy of Studio
came with, the window says so. **Help > About XRP Studio** shows Studio's version,
which is the version of the XRPOS project it came with, and a link to the project.

## Use WiFi instead of the cable
The robot makes its own WiFi network. It does not join the school's, and never knows
the school's password.

Once for each robot:
1. Connect with the USB cable and choose **Robot > WiFi...**
2. Write the network name (such as `XRP-3F7A`) and the password on the robot.

The network is now there whenever the robot is on. Each session:
1. Unplug the cable and switch the robot on.
2. Join the robot's network in the computer's WiFi menu.
3. Press **Connect**. Everything works as it does over USB.

- **There is no internet** on the robot's network. A computer that also has a network
  cable keeps its internet.
- The computer may say "No internet", or go back to the school's WiFi. Turn off
  automatic connection for that network during the session.
- One computer can use a robot at a time.
- If the connection is lost, a running program carries on. The robot's button always
  stops it.
- If you press the robot's reset button by mistake, the robot restarts and its network
  goes away for a moment. Turn the computer's WiFi off and on, join the robot's network
  again and press **Connect**.
- If a USB cable is plugged in, **Connect** uses that.
- Anyone with the password can use the robot. **New password** in **Robot > WiFi...** changes it.
  **Turn WiFi off** turns it off until you turn it on again over USB.
- Many robots in one room share the air. Each picks channel 1, 6 or 11. If one is slow,
  try another with `net channel <1-11>` in the shell.

The shell command is `net` (`net help`). The settings are in `net.txt` on the robot, as
plain text.

One computer works with one robot at a time. XRP Fleet Studio ([fleet.md](fleet.md)), a
design, not built yet, is for several robots on one computer.

**Robot > Run at power-on** stores the program on the robot as `main`. From then on the
robot runs it by itself every time it is switched on or restarted, with or without
a computer, as MicroPython does with `main.py`. A file named `main.py` sent with
**Send** does the same.

1. Switch the robot on and put it down.
2. About 3 seconds later its light blinks for 3 seconds: it is about to move.
3. Keep it still. The light goes out, the gyro gets ready, and the program starts
   about a second later. If the robot is still being moved, it waits a little longer.

- **To cancel,** press the robot's button while the light blinks, or type `stop` in
  the shell.
- It runs once. If it ends or has a problem, it does not start again until the
  next power-on.
- The app shows how it went when you next connect. In the shell, use `prog status`.
  Switching the robot off forgets it.
- **Robot > Remove start-up** deletes it from the robot. So does `prog rm main`.
- For a robot that waits to be told, put `wait_button()` on the first line.
- Restarting or updating the robot on a desk starts the program too. Keep the
  battery off there, or cancel it.

## The language
- Numbers, variables, `+ - * / // % **`, comparisons, `and`, `or`, `not`
- `if` / `elif` / `else`, `while`, `for i in range(...)`, `break`, `continue`
- `def` with parameters, default values and `return`; `global`
- `print()` with text and numbers, including `f"{x:.1f}"`

There are no lists, classes, imports or text variables. **Help > Robot
functions** lists everything the robot can do.

Differences from real Python:
- Every number is a 32-bit float, as on the robot. `True` is 1 and `False` is 0,
  and they print that way. Whole numbers are exact up to 16,777,216.
- `print()` shows up to 6 digits.
- `distance()` gives 999 when nothing is in range, so `distance() < 20` is safe.

## How close is the simulator?
It runs the same control loops as the firmware, with the same constants. A test
fails if they ever differ. These parts are measured or estimated, in `xrpstudio/model.py`:
- how fast programs run: 2 ms for 200 instructions or one `print()`, as measured
- how quickly the motors respond and how much the tyres drag in a turn, fitted
  to the turn times that `xrptest turncal` measured
- where the sensors sit on the robot, and what the line sensors read on white
  and black. Check line-following numbers on the real floor.

## Worlds
Each file in `studio/xrpstudio/worlds/` is one world. Copy one to add your own;
the format is described at the top of `world.py`. Give it its own `name`. If a file
cannot be used, Studio leaves it out and says why in the output pane when it starts.

## Code
| File | What it does |
|---|---|
| `lang.py` | The robot functions, their limits and help text |
| `compiler.py` | Student program to pcode, with the error messages |
| `pcode.py` | The `.xpc` file format and instruction set |
| `vm.py` | Runs pcode in the simulator |
| `model.py`, `sim.py`, `world.py` | The simulated robot and its floor |
| `link.py` | The connection to the robot, by USB or WiFi |
| `app.py` | The window |
| `dialogs.py` | The Help menu's windows: Robot functions, Robot info and About |
| `icon.svg` | The icon. `icon.png` and `icon.ico` are made from it |
| `../src/vm/xvm.c` | The interpreter on the robot; must match `vm.py` exactly |
| `../src/xrp/net.c` | The robot's WiFi network and the `net` shell command |
| `../src/apps/prog.c` | The `prog` shell command and the robot functions |

[`program-pipeline.md`](program-pipeline.md) explains how a program is compiled, sent,
stored, loaded and run, step by step.

Run the tests. With gcc installed, they also build the robot's interpreter on
the PC and compare it with `vm.py`:
```bash
cd studio && python3 -m unittest
```
Check the types and the style too (on Debian or Raspberry Pi OS, the `mypy` and
`pylint` packages). Both should find nothing. The settings are in `studio/pyproject.toml`.
```bash
cd studio && python3 -m mypy && python3 -m pylint xrpstudio tests robot_check.py
```
Everything needs type hints except `app.py` and the tests.

With a robot on USB, this sends it programs that only calculate and print, and
checks the results. Nothing moves:
```bash
python3 studio/robot_check.py          # over USB
python3 studio/robot_check.py --wifi   # after joining the robot's network
```

After changing `icon.svg`, make the other two again with ImageMagick:
```bash
cd studio/xrpstudio
convert -background none -density 384 icon.svg -resize 256x256 -strip PNG32:icon.png
convert -background none -density 384 icon.svg -define icon:auto-resize=256,64,48,32,16 icon.ico
```

To add a robot function, change `lang.py`, `sim.py`, `src/vm/xvm.[ch]` and
`src/apps/prog.c`. Never renumber existing ones: stored programs use the numbers.
