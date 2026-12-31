# Driving the XRP with a game controller

XRPOS can drive the robot from a Bluetooth game controller. No laptop is
needed, and nothing on the controller has to change.

## Which controllers work

| Controller | Works? | How it connects |
|---|---|---|
| Xbox Wireless Controller: Series X\|S, or Xbox One S/X (model 1708 and later) | Yes | Bluetooth LE. Use current controller firmware (update with the Xbox Accessories app if it is old) |
| Nintendo Switch Pro Controller | Yes | Bluetooth Classic |
| Wireless third-party Switch controllers (PowerA, 8BitDo in Switch mode, ...) | Usually | Bluetooth Classic. They copy the Pro Controller; some cheap ones differ |
| Original Xbox One controller (model 1537, no Bluetooth) | No | Uses Microsoft's own radio |
| Third-party "for Xbox" controllers that need a USB dongle | No | Same |
| Wired-only controllers | No | The Pico's one USB port is taken by the shell and XRP Studio |

The Xbox One S controller has Bluetooth if the plastic around the Xbox button
is part of the face (model 1708); on the 1537 it is part of the top edge.

## Pairing

The robot remembers **one** controller. Pairing a new one forgets the old one.

1. Switch the robot on.
2. Hold the **XRP button** for 3 seconds. The green LED on the Pico starts
   blinking. The robot looks for a controller for 30 seconds.
3. Put the controller in pairing mode:
   - **Xbox:** switch it on with the Xbox button, then hold the small
     pair button on its top edge until the Xbox button flashes quickly.
   - **Switch Pro and look-alikes:** hold the small sync button on the top
     edge until the player lights run back and forth.
4. When they find each other, the LED stays on. Switch controllers show
   player light 1.

A short press of the XRP button while the LED blinks stops looking.

From a computer, `drive pair` does the same as the 3-second hold, and
`drive forget` forgets the controller.

After pairing, just switch the controller on (the Xbox button, or any
button on a Switch controller) and it reconnects to its robot by itself.

### In a classroom

Pairing takes the first controller in pairing mode that the robot finds.
With many robots and controllers in one room:

- Pair **one robot at a time**. Keep every other controller out of pairing
  mode (an ordinary switched-on controller is fine).
- Label each controller with its robot's name, for example with tape.
- If a controller ends up with the wrong robot, pair it again with the
  right one.

## Driving

| Control | Does |
|---|---|
| Left stick up / down | Forward / back |
| Right stick left / right | Turn (the left stick's left/right also turns while the right stick is centred) |
| RB (right shoulder) | 10% faster, up to 100% |
| LB (left shoulder) | 10% slower, down to 20% |
| Right face button: **B** on Xbox, **A** on Switch | Stop. The robot stays stopped until both sticks are let go |

The speed starts at 60% each time the robot is switched on. Small stick
movements are ignored (a dead zone), and the response is gentle near the
centre so slow, careful driving is easy.

The controller does **not** drive while a student program runs: the program
has the wheels, the XRP button and the LED. When the program ends, the
controller works again once its sticks are centred. The controller also stays
quiet while its sticks are centred, so shell commands like `xrp motor` and
`run xrptest` still work with a controller switched on.

## Safety

The robot stops:

- when the controller is switched off, goes out of range or its batteries
  die. This is noticed within 1 second (Switch controllers) or 0.5 seconds
  (Xbox);
- when a Switch controller, which sends its state every 15 ms, goes quiet
  for 250 ms;
- when the right face button is pressed, or `stop` is typed;
- if the drive code itself stops: the 500 ms motor watchdog cuts the motors.

## Shell commands

| Command | Does |
|---|---|
| `drive` | The controller, its state and the speed limit |
| `drive pair [s]` | Pair a new controller (default 30 s) |
| `drive cancel` | Stop looking |
| `drive forget` | Forget the controller |
| `drive on` / `drive off` | Let the controller drive, or not (on after every start) |
| `xrp gamepad [n]` | Print the sticks and buttons n times, 5 a second |
| `gamepad [status\|pair\|cancel\|forget\|watch [s]]` | The Bluetooth side, with more detail |
| `run xrptest gamepad` | Test the controller (see `docs/testing.md`) |

## How it works

- `src/xrp/gamepad.c` does the Bluetooth part, on top of picoOS (it was in
  picoOS itself until XRPOS 0.6.5):
  - pairing, keeping the bond in the flash bank, and reconnecting;
  - decoding every controller into the same stick, trigger and button layout.
  The buttons are named by position, as on an Xbox controller, so "A" is
  always the bottom face button.
- `src/xrp/xrp_btstack_config.h` gives BTstack room for the connection. picoOS
  alone only scans.
- While a controller is being paired, `bt scan` refuses. `bt off` turns the
  controller off too; after `bt on` it reconnects.
- `/dev/gamepad`: one read gives one `gamepad_state_t`.
- `src/apps/drive.c` turns the sticks into wheel efforts with
  `drivetrain_arcade()`. It runs as the `drive` thread from boot.
  - It reads the XRP button with `board_button_peek()`, which does not start
    the XRP library.
  - The library (and its 1 s gyro calibration) starts only when the
    controller first drives.
- Bluetooth runs alongside the robot's WiFi network: the CYW43 chip shares
  its antenna between them.
- Cost: about 60 KB of flash and 6 KB of RAM.
