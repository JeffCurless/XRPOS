# WiFi soak test: a program of about 4 KB (the robot's limit before XRPOS
# 0.5.2), which only calculates and prints. Nothing moves; the light blinks.
#
# 1. Join the robot's network, Connect, then Send and run (or Run in the
#    simulator to see the expected output first).
# 2. Part 1 checks the answers to 45 sums the robot works out itself.
# 3. Part 2 runs for 3 minutes: a status line every half second and a burst
#    of 25 lines every 20 seconds. Disconnect and Connect again during it:
#    the program carries on while nobody is connected.
# 4. The last line must say "45 ok, 0 bad". The numbers in part 2 are the same
#    on every run except the time and the battery.

good = 0
bad = 0


def report(n, got, want, close=0):
    global good, bad
    if abs(got - want) <= close:
        good = good + 1
        print(f"  check {n}: {got} ok")
    else:
        bad = bad + 1
        print(f"  check {n}: got {got}, wanted {want}  <-- BAD")


def is_prime(n):
    if n < 2:
        return False
    if n % 2 == 0:
        return n == 2
    d = 3
    while d * d <= n:
        if n % d == 0:
            return False
        d += 2
    return True


def prime_sum(limit):
    s = 0
    for i in range(limit):
        if is_prime(i):
            s += i
    return s


def prime_count(lo, hi):
    c = 0
    for i in range(lo, hi):
        if is_prime(i):
            c += 1
    return c


def fib(n):
    a = 0
    b = 1
    for _ in range(n):
        t = a + b
        a = b
        b = t
    return a


def fib_r(n):
    if n < 2:
        return n
    return fib_r(n - 1) + fib_r(n - 2)


def gcd(a, b):
    while b != 0:
        t = a % b
        a = b
        b = t
    return a


def lcm(a, b):
    return a // gcd(a, b) * b


def collatz(n):
    steps = 0
    while n != 1:
        if n % 2 == 0:
            n = n // 2
        else:
            n = 3 * n + 1
        steps += 1
    return steps


def longest_collatz(limit):
    best = 0
    at = 0
    for i in range(1, limit):
        c = collatz(i)
        if c > best:
            best = c
            at = i
    return at


def factorial(n):
    f = 1
    for i in range(2, n + 1):
        f *= i
    return f


def digit_sum(n):
    s = 0
    while n > 0:
        s += n % 10
        n = n // 10
    return s


def reverse(n):
    r = 0
    while n > 0:
        r = r * 10 + n % 10
        n = n // 10
    return r


def ones(n):
    c = 0
    while n > 0:
        c += n % 2
        n = n // 2
    return c


def power_mod(base, exp, m=1000):
    r = 1
    for _ in range(exp):
        r = r * base % m
    return r


def sqrt(x, rounds=20):
    g = x / 2
    for _ in range(rounds):
        g = (g + x / g) / 2
    return g


def leibniz(terms):
    s = 0
    sign = 1
    for k in range(terms):
        s += sign * 4 / (2 * k + 1)
        sign = -sign
    return s


def e_series(terms):
    s = 1
    t = 1
    for k in range(1, terms):
        t = t / k
        s += t
    return s


def is_leap(y):
    return (y % 4 == 0 and y % 100 != 0) or y % 400 == 0


def leap_count(a, b):
    c = 0
    for y in range(a, b + 1):
        if is_leap(y):
            c += 1
    return c


def weekday(y, m, d):           # 0 = Monday
    if m < 3:
        m += 12
        y -= 1
    k = y % 100
    j = y // 100
    h = (d + (13 * (m + 1)) // 5 + k + k // 4 + j // 4 + 5 * j) % 7
    return (h + 5) % 7


def perfect_sum(limit):
    s = 0
    for n in range(2, limit):
        t = 1
        d = 2
        while d * d <= n:
            if n % d == 0:
                t += d
                if d * d != n:
                    t += n // d
            d += 1
        if t == n:
            s += n
    return s


def fizzbuzz(limit):
    both = 0
    for i in range(1, limit + 1):
        if i % 15 == 0:
            both += 1
        elif i % 3 == 0:
            continue
        elif i % 5 == 0:
            continue
    return both


def triangle(n):
    return n * (n + 1) // 2


def first_over(limit):
    n = 1
    while True:
        if triangle(n) > limit:
            break
        n += 1
    return n


def count_digits(n):
    if n < 10:
        return 1
    return 1 + count_digits(n // 10)


def hanoi(n):
    if n == 0:
        return 0
    return 2 * hanoi(n - 1) + 1


def ackermann(m, n):
    if m == 0:
        return n + 1
    if n == 0:
        return ackermann(m - 1, 1)
    return ackermann(m - 1, ackermann(m, n - 1))


print("=== XRP WiFi soak test ===")
print("Part 1: the robot works out 45 answers")
led(True)
print("Primes")
report(1, prime_sum(1000), 76127)
report(2, prime_count(0, 1000), 168)
report(3, prime_count(1000, 2000), 135)
report(4, is_prime(7919), True)
report(5, is_prime(7917), False)
print("Fibonacci")
report(6, fib(25), 75025)
report(7, fib_r(12), 144)
report(8, fib(30) % 1000, 40)
print("Dividing")
report(9, gcd(1071, 462), 21)
report(10, lcm(21, 6), 42)
report(11, 17 // 5 + 17 % 5, 5)
report(12, -7 // 2, -4)
report(13, -7 % 3, 2)
print("Collatz")
report(14, collatz(27), 111)
report(15, longest_collatz(1000), 871)
print("Digits")
report(16, factorial(10), 3628800)
report(17, digit_sum(2 ** 20), 31)
report(18, reverse(12345), 54321)
report(19, ones(255) + ones(256), 9)
report(20, count_digits(1234567), 7)
report(21, power_mod(3, 200), 1)
print("Real numbers")
report(22, sqrt(2), 1.41421, 0.0001)
report(23, leibniz(1000), 3.14059, 0.001)
report(24, e_series(12), 2.71828, 0.0001)
report(25, round(2.5) + round(3.5), 6)
report(26, int(-2.7) + abs(-3), 1)
report(27, min(3, -4) * max(2, 9), -36)
report(28, 2 ** 10 + 10 ** 2, 1124)
print("Calendar")
report(29, leap_count(1900, 2100), 49)
report(30, weekday(2026, 12, 5), 5)
report(31, weekday(2000, 1, 1), 5)
report(32, is_leap(2000) and not is_leap(1900), True)
print("Counting")
report(33, perfect_sum(1000), 530)
report(34, fizzbuzz(100), 6)
report(35, first_over(1000), 45)
report(36, triangle(100), 5050)
report(37, hanoi(10), 1023)
report(38, ackermann(2, 3), 9)
report(39, (3 > 2) + (2 > 3) + (not 0), 2)
report(40, 1 if 5 > 4 else 0, 1)
report(41, gcd(fib(24), fib(18)), 8)
report(42, collatz(97), 118)
report(43, digit_sum(factorial(9)), 27)
report(44, ones(1023), 10)
report(45, hanoi(5) % 7, 3)
print(f"Part 1: {good} ok, {bad} bad")

print("Part 2: 3 minutes. Disconnect and Connect again while it runs.")
start = time()
n = 0
total = 0
next_burst = 20
while time() - start < 180:
    n += 1
    total = (total + n * n) % 100000
    led(n % 2)
    print(f"  {n:.0f}: t={time() - start:.1f} s, sum={total:.0f}, battery {battery():.2f} V")
    if time() - start >= next_burst:
        print(f"  burst at {next_burst} s:")
        for i in range(25):
            print(f"    {i:.0f}: fib {fib(i):.0f}, prime {is_prime(i)}, collatz {collatz(i + 1)}")
        next_burst += 20
    wait(0.5)
led(False)
print(f"Part 2: {n:.0f} lines, sum={total:.0f}")
print(f"Done: {good} ok, {bad} bad")
