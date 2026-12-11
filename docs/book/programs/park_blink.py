# Test one piece: blink the light.
def blink(times):
    for i in range(times):
        led(True)
        wait(0.25)
        led(False)
        wait(0.25)

blink(3)
print("Done blinking")
