# Find the way through the maze.
# Turning is never perfect, so use the gyro to keep straight.
def go(angle):
    turn(angle - yaw())
    while distance() > 12:
        error = angle - yaw()
        set_speed(25 - error, 25 + error)
        wait(0.01)
    stop()

def next_row():
    turn(90 - yaw())
    drive(40)

go(0)
next_row()
go(180)
next_row()
go(0)
next_row()
go(180)
print("Finished in", round(time()), "seconds")
