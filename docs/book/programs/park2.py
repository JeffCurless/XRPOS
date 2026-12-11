# Park the robot. Version 2: all the pieces.
def drive_to_wall(gap, speed):
    while distance() > gap:
        set_speed(speed, speed)
        wait(0.02)
    stop()

def blink(times):
    for i in range(times):
        led(True)
        wait(0.25)
        led(False)
        wait(0.25)

wait_button()
drive_to_wall(10, 40)
blink(3)
print(f"Parked {distance():.1f} cm from the wall")
