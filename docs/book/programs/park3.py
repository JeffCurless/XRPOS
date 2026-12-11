# Park the robot. Version 3: slow down near the wall.
def drive_to_wall(gap):
    while distance() > gap:
        speed = (distance() - gap) * 2
        speed = max(5, min(40, speed))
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
drive_to_wall(10)
blink(3)
print(f"Parked {distance():.1f} cm from the wall")
