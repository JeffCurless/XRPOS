# Ten squares, turning a little after each one.
for lap in range(10):
    for side in range(4):
        drive(25)
        turn(90)
    turn(36)
