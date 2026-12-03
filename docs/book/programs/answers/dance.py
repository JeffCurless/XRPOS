def wiggle(times):
    for i in range(times):
        turn(30)
        turn(-30)

print("Press the button to dance")
wait_button()
for verse in range(3):
    led(True)
    wiggle(2)
    led(False)
    drive(15)
    drive(-15)
turn(360)
print("Thank you!")
