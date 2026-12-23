# XRP Beta hardware map

The XRP Beta controller is a SparkFun board with a **Raspberry Pi Pico W**
(RP2040 + CYW43 WiFi) soldered on.  The later "XRP Controller" (RP2350)
uses different pins: do not mix the two. Its map is
[below](#sparkfun-xrp-controller-rp2350).

XRPOS supports only the Beta controller for now. It builds for the SparkFun
XRP Controller, but has not run on one: see [`sparkfun-xrp.md`](sparkfun-xrp.md).

All of these numbers live in one place in code: `src/xrp/xrp_board.h`.

| Function | GPIO | Notes |
|---|---|---|
| Left motor PHASE / ENABLE | 6 / 7 | DRV8835, PHASE/ENABLE mode; direction flipped |
| Right motor PHASE / ENABLE | 14 / 15 | |
| Motor 3 PHASE / ENABLE | 2 / 3 | direction flipped |
| Motor 4 PHASE / ENABLE | 10 / 11 | |
| Left encoder A / B | 4 / 5 | PIO quadrature |
| Right encoder A / B | 12 / 13 | |
| Motor 3 encoder A / B | 0 / 1 | |
| Motor 4 encoder A / B | 8 / 9 | |
| Servo 1 / Servo 2 | 16 / 17 | PWM slice 0, 50 Hz; kit servo (lever) on **Servo 2** |
| I2C1 SDA / SCL | 18 / 19 | LSM6DSO IMU at 0x6B (WHO_AM_I 0x6C); Qwiic port |
| Rangefinder TRIG / ECHO | 20 / 21 | HC-SR04 |
| Line sensor L / R | 26 / 27 | ADC0 / ADC1 |
| User button | 22 | active low, pull-up |
| Battery voltage | 28 | ADC2, V = raw12 x 14 / 4096 |
| LED | CYW43 WL_GPIO0 | via the WiFi chip |

## Drive train
- Encoders: 12 counts per motor revolution, 48.75:1 gearbox
  ((30/14)(28/16)(36/9)(26/8)), so **585 counts per wheel revolution**.
- Wheel diameter 6.0 cm (circumference 18.85 cm, 0.032 cm per count).
- Track width 15.5 cm.

## DRV8835 notes
- The board's MODE jumper is closed by default, which selects PHASE/ENABLE
  mode: PHASE is direction, ENABLE is the PWM.
- In this mode, ENABLE low **brakes** (both low-side FETs on). There is no
  coast state, so `motor_coast()` brakes too.
- XRPLib drives the motors at 50 Hz. XRPOS uses 20 kHz, which is silent;
  the DRV8835 accepts up to 250 kHz. The value is `XRP_MOTOR_PWM_HZ`.

## SparkFun XRP Controller (RP2350)
**Not tested on a robot yet.** From MicroPython's pin table and SparkFun's hardware overview.

| Function | GPIO | Notes |
|---|---|---|
| Left motor IN1 / IN2 | 34 / 35 | DRV8411A, PWM on both inputs; direction flipped |
| Right motor IN1 / IN2 | 32 / 33 | |
| Motor 3 IN1 / IN2 | 20 / 21 | direction flipped |
| Motor 4 IN1 / IN2 | 10 / 11 | |
| Left / right encoder A, B | 30, 31 / 24, 25 | PIO quadrature |
| Motor 3 / 4 encoder A, B | 22, 23 / 2, 3 | |
| Servo 1 / 2 / 3 / 4 | 6 / 9 / 7 / 8 | kit servo on **Servo 2**; 3 and 4 not used |
| I2C1 SDA / SCL | 38 / 39 | LSM6DSO IMU (bus from XRPLib); Qwiic 1 |
| I2C0 SDA / SCL | 4 / 5 | Qwiic 0; not used |
| Rangefinder TRIG / ECHO | 0 / 1 | |
| Line sensor L / R | 44 / 45 | ADC4 / ADC5 |
| User button | 36 | active low, pull-up |
| Battery voltage | 46 | ADC6, same scale as the Beta |
| Motor current L / R / 3 / 4 | 40 / 43 / 41 / 42 | not used |
| RGB LED (WS2812) | 37 | not used |
| LED | radio WL_GPIO0 | as on the Beta |
| Radio (RM2) | 26-29 | WiFi and Bluetooth |
| PSRAM chip select | 47 | 8 MB, not used |

The DRV8411A brakes with both inputs high and coasts with both low. XRPOS holds the
driving input high and pulses the other low, so the motor brakes between pulses, as in the
Beta's PHASE/ENABLE mode. XRPLib coasts between pulses instead.

## Resource use (Beta)
| Resource | User |
|---|---|
| PIO | The CYW43 driver claims one state machine at boot. The encoders load one copy of `quadrature.pio` (28 instructions, must sit at offset 0) into whichever PIO block still has room, and use 4 state machines. |
| PWM | Slices 1, 3, 5, 7 (motors) and slice 0 (servos). |
| IRQ | IO_IRQ_BANK0 raw handler on GPIO21 (rangefinder echo). |
| Spinlocks | None claimed. Short critical sections use the SDK's shared *striped* lock. |
| Threads | `xrp-ctl` at priority 1 in the kernel process, period 10 ms. |

## Sources
- MicroPython `ports/rp2/boards/SPARKFUN_XRP_CONTROLLER_BETA/pins.csv` and
  `SPARKFUN_XRP_CONTROLLER/pins.csv`
- https://docs.sparkfun.com/SparkFun_XRP_Controller/hardware_overview/
- https://docs.sparkfun.com/SparkFun_XRP_Controller/hardware_overview_beta/
- https://github.com/Open-STEM/XRP_MicroPython (`XRPLib/`)
