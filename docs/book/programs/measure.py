# How far does the robot really turn?
for side in range(4):
    drive(40)
    turn(90)
    print("Turned", yaw())
