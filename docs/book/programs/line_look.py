# What do the two line sensors see?
for i in range(5):
    print("left", line_left(), "right", line_right())
    turn(5)
