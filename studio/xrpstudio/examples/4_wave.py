# Press the XRP button, then watch the lever wave.
def wave(times):
    for i in range(times):
        servo(2, 120)
        wait(0.5)
        servo(2, 30)
        wait(0.5)

print("Press the button")
wait_button()
led(True)
wave(3)
led(False)
print("Goodbye")
