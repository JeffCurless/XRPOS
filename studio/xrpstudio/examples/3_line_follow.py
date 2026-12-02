# Follow a black line with one sensor on each side of it.
# If the left sensor sees more black, turn left.
while True:
    error = line_left() - line_right()
    set_speed(15 - 12 * error, 15 + 12 * error)
    wait(0.01)
