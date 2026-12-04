# Compare robots: press the button once for each run.
# Runs 1 to 3 drive 100 cm. Runs 4 to 6 drive a 40 cm square, turning left.
# Hold the button for a second to stop. See results-sheet.pdf.
print("Battery", battery())
for run in range(3):
    print("Ready: drive", run + 1)
    wait_button()
    wait(2)
    reset_yaw()
    ok = drive(100)
    wait(1)
    print("Drive", run + 1, "finished", ok, "yaw", yaw())
for run in range(3):
    print("Ready: square", run + 1)
    wait_button()
    wait(2)
    reset_yaw()
    good = 0
    for side in range(4):
        good = good + drive(40)
        good = good + turn(90)
    wait(1)
    print("Square", run + 1, "moves", good, "of 8, yaw", yaw())
print("All done!")
