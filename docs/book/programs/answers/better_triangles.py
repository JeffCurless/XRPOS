target = 0
for lap in range(10):
    for side in range(3):
        drive(40)
        target = target + 120
        turn(target - yaw())
    print("Lap", lap + 1)
