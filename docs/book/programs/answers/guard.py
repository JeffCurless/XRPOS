print("On guard")
while True:
    if distance() < 30:
        print("Who goes there?")
        led(True)
        drive(-10)
        wait(1)
    else:
        led(False)
    wait(0.1)
