# Follow a line by asking two questions.
while True:
    if line_left() > 0.5:
        set_speed(5, 20)
    elif line_right() > 0.5:
        set_speed(20, 5)
    else:
        set_speed(15, 15)
    wait(0.01)
