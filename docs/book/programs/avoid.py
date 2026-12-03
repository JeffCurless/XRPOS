# Drive around without bumping into things.
while True:
    if distance() < 20:
        print("Something is in the way")
        drive(-5)
        turn(-90)
    else:
        set_speed(20, 20)
    wait(0.02)
