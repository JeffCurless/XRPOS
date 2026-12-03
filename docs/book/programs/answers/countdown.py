for lap in range(10):
    for side in range(4):
        drive(40)
        turn(90)
    print("Laps left:", 9 - lap)
