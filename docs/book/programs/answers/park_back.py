def drive_to_wall(gap):
    while distance() < gap:
        set_speed(-10, -10)
        wait(0.02)
    while distance() > gap:
        speed = (distance() - gap) * 2
        speed = max(5, min(40, speed))
        set_speed(speed, speed)
        wait(0.02)
    stop()
