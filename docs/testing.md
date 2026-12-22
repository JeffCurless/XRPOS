# XRPOS test bed

The test bed is the `xrptest` app. It runs on the robot and you drive it
over the USB serial shell:

```
run xrptest            # list tests
run xrptest <name>     # one test
run xrptest bench      # every test that does not need the floor
run xrptest all        # bench tests, then floor tests
```

Each test prints what it measured and ends with `=== <name>: PASS`,
`FAIL <reason>` or `SKIP`. `bench` and `all` end with a summary table.

Some tests need a person (holding an object, pushing the robot, watching
the servo). These print `>> ...` and wait up to 30 s for the **XRP user
button**. If nobody presses it, the test is skipped.

The shell stays usable while tests run, so `stop` (all motors off) or
`kill <pid>` work at any time.

| Test | Setup | What it checks | Pass criterion |
|---|---|---|---|
| board | — | Battery voltage, LED blink, button, control-loop timing | 4.3–12 V; button pressed; worst loop < 3× 10 ms |
| imu | Still, then turned by hand | WHO_AM_I, gravity, gyro bias, drift, +90° turn | 0x6C; \|a\| 0.9–1.1 g; bias < 5 dps; drift < 1°/3 s; turn reads 60–120° |
| line | White, then black | Reflectance contrast; applies calibration | black − white > 0.3 on each side |
| range | Object at 10 cm, then 30 cm | HC-SR04 distance (median of 7) | within ±3 cm |
| vm | — | The student program interpreter runs a built-in program | printed text matches |
| net | — | The robot's own WiFi network starts; it is turned off again if it was off | the network is up |
| gamepad | A paired controller (not run by `all`) | Connects; both sticks rolled round their edges for 5 s; bottom and right face buttons; then switched off. Driving is turned off during the test, so the wheels stay still | every axis reaches ±0.8; ≥ 25 reports in 5 s; both buttons seen; switch-off noticed within 1.5 s of the last report |
| servo | — | Servo 2 (the lever) sweeps 0/90/180/90 | person confirms with the button |
| servo1 | — | Same for Servo 1 (not run by `all`) | person confirms |
| encoders | Pushed 20 cm by hand | Counts and sign for each side | both sides > +5 cm |
| motors | On blocks | ±30 % effort on each side, 1 s each | correct sign, > 50 counts; L/R within 20 % |
| watchdog | On blocks | An unfed motor stops | effort is 0 after 800 ms |
| speed | On blocks | Fits kS/kV (prints suggested values); `set_speed` 20 cm/s | within 10 % |
| drive | Floor, 50 cm clear | straight 30 cm, turn +90 (IMU), turn −90 (encoders) | distance ±1 cm; IMU turn ±5° |
| turncal | Floor, **USB unplugged** (not run by `all`) | 12 encoder-only ±90° turns at efforts 0.5 and 0.3, compared with the gyro | at one speed or more, all 6 turns usable and track width spread ≤ 10 % |
| turnlog | After `turncal`, USB back in | Prints the stored results again | same as `turncal` |

## Calibrating the track width
1. `run xrptest turncal`, then unplug USB. The robot must be switched on and
   running from its battery.
2. Put it on a flat, smooth floor and press the XRP button within 2 minutes.
   The LED blinks for 2 s, then the gyro calibrates and is checked for drift
   (2 s, repeated up to 4 times if the robot was moved): hands off.
3. The robot makes 12 turns with the LED on. Hold the button to stop between
   turns. Ten quick blinks mean it has finished.
4. Plug USB back in **without switching the robot off** (the results are in
   RAM) and run `run xrptest turnlog`.

If the turns are repeatable, it prints a suggested `XRP_TRACK_WIDTH_CM` for
`src/xrp/xrp_board.h`. If not, the wheels are probably slipping: do not
calibrate from that run. `missed` counts failed gyro reads; those turns are
left out, because the gyro angle is too small. The result depends on the
wheel diameter and the gyro scale being right, so check a straight drive
with a tape measure and a gyro turn against a marked 90° first.

`stop` ends a `drivetrain_straight()` or `drivetrain_turn()` in progress, the
demos, `turncal` and student programs.

## Start-up program
Check these after changing `prog_init()` or the start of `prog_thread()` in
`src/apps/prog.c`. Use programs that only print, and `reboot` in the shell.

| `main.xpc` | After a reboot |
|---|---|
| none | nothing runs; `prog status` says nothing has run yet |
| prints something | countdown, then it runs once |
| has an error | `prog status` gives the line and the message |
| never ends | `prog stop`, then `prog rm main` work |
| not a program (`fs write main.xpc junk`) | not run; `prog status` says why |
| any, with the button pressed or `stop` typed during the countdown | does not run |

## WiFi
Check these after changing `src/xrp/net.c`, `link.py`, or picoOS `wifi_ap.c`, `netcon.c` or
`dhcpd.c`. The computer has to join the robot's network, so it loses its internet unless
it is also wired.

| Check | Expect |
|---|---|
| Join with the wrong password, then the right one | refused, then an address from 192.168.77.10 up |
| `python3 studio/robot_check.py --wifi` | all pass |
| Connect from a second computer | it is told the robot is in use; the first is not disturbed |
| Turn the computer's WiFi off while a program prints without stopping | the robot still answers over USB, and another computer can connect after about 15 s |
| Run `docs/robot-tests/wifi_soak.py` from Studio over WiFi; disconnect and reconnect while it prints | last line `Done: 45 ok, 0 bad` |
| `xrp status` after sending a program | worst loop period near 11 ms, or 45-60 ms once it has been saved |
| `net on`, then `reboot` | the network comes back with the same password |

## Manual probing
The `xrp` shell command reads or drives any single part directly:

```
xrp status
xrp motor l 0.3 1000     # left motor, 30 % for 1 s; prints counts and rpm
xrp enc reset | xrp enc
xrp range 10             # ten readings
xrp echo                 # rangefinder wiring diagnostic
xrp line 10
xrp servo 2 90 | xrp servo 2 free
xrp imu | xrp imu cal
xrp speed 20 2000
xrp drive 30 | xrp turn 90 | xrp turn 90 0.5 enc
net status                                   # the robot's WiFi network
prog list | prog status | prog run <name>    # student programs, docs/studio.md
prog info                                    # XRPOS and picoOS versions, board, chip, battery
stop
```

## When a test fails
- **motors/encoders** has the wrong sign: flip `XRP_MOTOR_*_FLIP` in
  `src/xrp/xrp_board.h`.
- **motors** shows no motion: check that the power switch is on and the
  battery is above 4.3 V.
- **speed** fails: copy the suggested `kS`/`kV` into `DEF_KS`/`DEF_KV`
  in `src/xrp/encoded_motor.c`.
- **imu** shows WHO_AM_I 0x00: nothing answered at 0x6B. Check the
  address jumper (0x6A) in `XRP_IMU_ADDR`.
- **range** gets no echo: run `xrp echo`. It shows the echo pin's idle level
  (should be 0) and times one pulse by polling, with no interrupt. If the idle
  level is 1, the echo line is stuck high: check the cable to the sensor
  (TRIG GPIO20 / ECHO GPIO21).
