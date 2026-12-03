# Teach the robot a new word: square.
def square(size):
    for side in range(4):
        drive(size)
        turn(90)

square(20)
square(40)
