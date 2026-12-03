def rectangle(length, width):
    for half in range(2):
        drive(length)
        turn(90)
        drive(width)
        turn(90)

rectangle(60, 30)
