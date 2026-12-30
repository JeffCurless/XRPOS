# Compare robots: press the button once for each run.
# Runs 1 to 3 drive 100 cm. Runs 4 to 6 drive a 40 cm square, turning left.
#
# Start it over USB, unplug when the light is on, and do the runs.
# Light on: ready for a press. Light off: running, hands off.
# Light blinking: all done. Plug USB back in, press Connect in Studio, and
# the results appear every 10 seconds. Do not switch the robot off before
# that, and do not press the button: both lose the results.
# Hold the button for a second to stop early. See results-sheet.pdf.
volts = battery()
print("Battery", volts)
drive1 = 0
drive2 = 0
drive3 = 0
square1 = 0
square2 = 0
square3 = 0
finished = 0
for run in range(1, 7):
    if run < 4:
        print("Ready: drive", run)
    else:
        print("Ready: square", run - 3)
    led(True)
    wait_button()
    led(False)
    wait(2)
    reset_yaw()
    if run < 4:
        good = drive(100)
        wait(1)
        print("Drive", run, "finished", good, "yaw", yaw())
        finished = finished + good
    else:
        good = 0
        for side in range(4):
            good = good + drive(40)
            good = good + turn(90)
        wait(1)
        print("Square", run - 3, "moves", good, "of 8, yaw", yaw())
        finished = finished + good
    if run == 1:
        drive1 = yaw()
    elif run == 2:
        drive2 = yaw()
    elif run == 3:
        drive3 = yaw()
    elif run == 4:
        square1 = yaw()
    elif run == 5:
        square2 = yaw()
    else:
        square3 = yaw()
while True:
    print("Results. Battery at the start", volts)
    print("Drive yaw", drive1, drive2, drive3)
    print("Square yaw", square1, square2, square3)
    print("Moves finished", finished, "of 27")
    for blink in range(10):
        led(True)
        wait(0.5)
        led(False)
        wait(0.5)
