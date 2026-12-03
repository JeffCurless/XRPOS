# One function that can draw many shapes.
def shape(sides, size):
    for side in range(sides):
        drive(size)
        turn(360 / sides)

shape(3, 50)
shape(4, 40)
shape(6, 25)
