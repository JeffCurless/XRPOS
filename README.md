# XRPOS

XRPOS is a C operating system for the **XRP robot, Beta controller**
(SparkFun board with a Raspberry Pi Pico W). It is built on
[picoOS](https://github.com/JeffCurless/picoOS), which is included as a git
submodule.

XRPOS provides an XRPLib-style C API for:
- the two drive motors (plus motors 3 and 4), with PIO-decoded encoders
- closed-loop speed control
- `straight` and `turn` moves
- the forward HC-SR04 rangefinder
- the downward IR line sensor
- the servo-driven lever
- the LSM6DSO IMU (gyro heading)
- the user button, LED and battery monitor

It also includes an on-robot test bed (`xrptest`) that checks each part.

## Supported hardware
> **XRPOS runs only on the XRP Beta controller for now.**
> The newer SparkFun XRP Controller (RP2350) is **not supported yet**.
> Its pins and motor driver are different, so the Beta's image will not work
> on that board.
>
> `./build rp2350` makes an image for it, but no robot has run it yet: see
> [`docs/sparkfun-xrp.md`](docs/sparkfun-xrp.md).

| Controller | Chip | Status |
|---|---|---|
| XRP Beta controller (SparkFun board with a Pico W) | RP2040 + CYW43 | Supported |
| SparkFun XRP Controller | RP2350 | Not yet supported (builds, not tested) |

`docs/hardware.md` lists the pins of both.

## Install
To set up a computer for students (XRP Studio, the firmware and the book), download
the installer for Windows or Linux from the
[Releases page](https://github.com/JeffCurless/XRPOS/releases). See
[`docs/install.md`](docs/install.md).

## Build
Requirements: `gcc-arm-none-eabi`, `cmake` ≥ 3.18, and the Pico SDK at
`~/workspace/pico-sdk` (or set `PICO_SDK_PATH`).

```bash
git clone --recursive git@github.com:JeffCurless/XRPOS.git
cd XRPOS
./build            # -> kits/xrpos-picow-<VERSION>.uf2
./build rp2350     # -> kits/xrpos-rp2350-<VERSION>.uf2 (not tested yet)
./clean            # remove builds/
```

## Flash and connect
1. Hold BOOTSEL while plugging in USB, then copy `kits/xrpos-picow-*.uf2`
   to the RPI-RP2 drive. From a running XRPOS, the `update` command
   reboots into BOOTSEL.
2. Run `python3 picoOS/tools/console.py` to open the shell.

## Use
```
xrp status                 # every sensor at a glance
run xrptest bench          # hardware test bed (see docs/testing.md)
run square | run linefollow | run avoid | run lever
stop                       # all motors off
```

## XRP Studio
`python3 studio/xrpstudio.py` opens an app for students: write a program in a small
part of Python, run it on a simulated XRP, then send it to the robot
over USB or the robot's own WiFi network. See `docs/studio.md`.

`docs/book/xrp-student-book.pdf` is a book that teaches students to program the robot
with it, from a first program to a maze. `docs/book/build` makes it again (needs `xelatex` and `makeindex`).
`docs/book/build print` makes a 6 x 9 inch edition and its cover, to print as a bound book:
the pages are on 8.5 x 11 inch paper with crop and bleed marks.

## Layout
```
src/        everything that runs on the XRP:
  xrp/      hardware library ("XRPLib in C"); the only code that touches the Pico SDK
  apps/     app_table.c, xrptest.c (test bed), demos.c, prog.c
  vm/       interpreter for student programs (portable C)
docs/       hardware.md (pin map), api.md (XRPLib -> C), testing.md
docs/book/  the student book: text, programs, screenshots and PDF
studio/     XRP Studio: editor, compiler and simulator (Python)
picoOS/     kernel (submodule)
```
