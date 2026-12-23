# SparkFun XRP Controller (RP2350): first start

XRPOS builds for the SparkFun XRP Controller, but **no robot has run it yet**. This page
says what to check when one arrives, in an order that finds a wrong pin or direction
before the robot can drive away. The pins are in [`hardware.md`](hardware.md).

Until every check passes, the board stays "not supported" in the README, the book and
`packaging/common/How to load XRPOS.txt`, and `./package` leaves its image out.

## What differs from the Beta
| | XRP Beta | SparkFun XRP Controller |
|---|---|---|
| Chip | RP2040 | RP2350B, 48 GPIOs |
| Motor driver | DRV8835, PHASE/ENABLE | DRV8411A, two PWM inputs per motor |
| Motor at effort 0, and after a crash | brakes | brakes (both inputs high) |
| Servo connectors | 2 | 4 (XRPOS uses 1 and 2) |
| Flash for programs | 1 MB | 15 MB |
| Image | `xrpos-picow-<V>.uf2` | `xrpos-rp2350-<V>.uf2` |

`src/xrp/xrp_board.h` holds both pin maps; `XRP_BOARD_RP2350`, set by `CMakeLists.txt`,
picks one.

## Load it
1. `./build rp2350`
2. Hold **BOOT** while plugging in the USB-C cable (or while pressing RESET). A USB drive
   appears.
3. Save what is on the board first, so that it can be put back:
   `picotool save -a xrp-original.uf2`. XRPOS erases any programs stored there.
4. Copy `kits/xrpos-rp2350-<V>.uf2` onto the drive.

## Check it
Keep the robot **on blocks, wheels off the table**, until step 8. `stop` stops the motors.

| # | Do | Expect |
|---|---|---|
| 1 | USB only, power switch off. Open the shell | The XRPOS prompt |
| 2 | `prog info` | "SparkFun XRP Controller (RP2350)", power `off` |
| 3 | `xrp status`, `xrp imu`, `xrp range 5`, `xrp line 5`, `xrp button` | Believable values; about 1 g upwards |
| 4 | `run xrptest vm`, then `studio/robot_check.py` | Pass: the chip's float hardware gives the simulator's numbers |
| 5 | Power switch on. `xrp batt` | Within 0.2 V of a multimeter |
| 6 | `run xrptest encoders`, pushing by hand | Both sides count up going forwards |
| 7 | `xrp motor l 0.3`, then `r` | The wheel turns **forwards** and `xrp enc` goes up. Stop here if not |
| 8 | `run xrptest bench` | Pass. `speed` prints suggested kS and kV: compare with the Beta's |
| 9 | On the floor: `run xrptest drive`, then `turncal` | Pass |
| 10 | Studio over USB, then WiFi; a program at power-on | As on the Beta |

If step 6 or 7 goes the wrong way, change that motor's `XRP_MOTOR_x_FLIP`, which turns the
motor and its encoder together. If only one of the two is wrong, the pins or the motor
code are wrong, not the flip: speed control would run away, so do not go on.

## Not known until then
- Motor and encoder directions follow XRPLib; they have not been seen on a robot.
- The battery scale (14 V full scale) is XRPLib's for this board. SparkFun's page does not
  give the divider.
- Speed constants, track width and the 20 kHz motor PWM were measured on a Beta.
- The rangefinder's echo pin uses a pull-down. Some RP2350 chips (erratum E9) can hold
  such a pin at about 2 V. The sensor drives the pin, so this should only show with no
  sensor connected.

## Later, once it works
- Release it: put both images in `package`, the release and the Windows workflow, and say
  in "How to load XRPOS" which file is for which board.
- Studio could tell the student which image fits: `prog info` already names the board.
- Unused so far: servos 3 and 4, the RGB LED (GPIO 37), motor current (GPIO 40-43), the
  Qwiic 0 connector (GPIO 4/5) and 8 MB of PSRAM. `servo(3, ...)` needs the language
  changed in Studio and the interpreter together.
