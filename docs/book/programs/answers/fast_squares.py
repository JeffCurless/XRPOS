for lap in range(10):
    for side in range(4):
        drive(40, 0.8)
        turn(90)
    print("Lap", lap + 1)
print("It took", time(), "seconds")
