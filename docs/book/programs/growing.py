# Five squares, each bigger than the last.
size = 10
for lap in range(5):
    for side in range(4):
        drive(size)
        turn(90)
    size = size + 10
