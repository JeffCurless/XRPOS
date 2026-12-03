# Drive until something is close, then stop.
while distance() > 20:
    set_speed(20, 20)
    wait(0.02)
stop()
print("Stopped at", distance(), "cm")
