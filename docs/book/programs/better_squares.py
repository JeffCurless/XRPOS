# Ten squares, using the gyro to fix every turn.
target = 0
for lap in range(10):
    for side in range(4):
        drive(40)
        target = target + 90
        turn(target - yaw())
    print("Lap", lap + 1)
print("All done!")
