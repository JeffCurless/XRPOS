# Drive around a square 10 times.
for lap in range(10):
    for side in range(4):
        drive(40)
        turn(90)
    print("Lap", lap + 1)
print("All done!")
