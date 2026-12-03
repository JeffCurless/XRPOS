target = 0

def square(size):
    global target
    for side in range(4):
        drive(size)
        target = target + 90
        turn(target - yaw())

while True:
    print("Press the button for a square")
    wait_button()
    wait(1)
    square(40)
