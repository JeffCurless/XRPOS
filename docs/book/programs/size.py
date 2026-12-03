# Change one number to change the whole square.
size = 40
for side in range(4):
    drive(size)
    turn(90)
print("Each side was", size, "cm")
