count = 0
while count < 5:
    if distance() < 20:
        count = count + 1
        print("Turn number", count)
        drive(-5)
        turn(-90)
    else:
        set_speed(20, 20)
    wait(0.02)
stop()
print("Finished")
