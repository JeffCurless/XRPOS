while time() < 30:
    error = line_left() - line_right()
    set_speed(15 - 12 * error, 15 + 12 * error)
    wait(0.01)
stop()
print("Time is up")
