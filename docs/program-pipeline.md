# From a Studio program to a running robot

This document follows one student program from the XRP Studio editor to the
motors. It covers:

1. [The big picture](#1-the-big-picture)
2. [Compiling: Python source to pcode](#2-compiling-python-source-to-pcode)
3. [The `.xpc` file format](#3-the-xpc-file-format), and how big a program can be
4. [The instruction set](#4-the-instruction-set)
5. [A worked example](#5-a-worked-example)
6. [Sending the file to the robot](#6-sending-the-file-to-the-robot)
7. [Storing it on the robot](#7-storing-it-on-the-robot)
8. [Loading and starting a program](#8-loading-and-starting-a-program)
9. [The interpreter loop](#9-the-interpreter-loop)
10. [Robot functions, time and stopping](#10-robot-functions-time-and-stopping)
11. [Output and errors back to Studio](#11-output-and-errors-back-to-studio)
12. [The simulator runs the same file](#12-the-simulator-runs-the-same-file)
13. [Limits](#13-limits)
14. [Changing any of this](#14-changing-any-of-this)

For how to *use* Studio, see [`studio.md`](studio.md).

## 1. The big picture

```
 XRP Studio (PC)                                   XRP robot (Pico W, XRPOS)
 ─────────────────                                 ───────────────────────────
 editor text (.py)
   │  ast.parse()            compiler.py
   ▼
 Python syntax tree
   │  _Compiler              compiler.py
   ▼
 pcode.Program
   │  to_bytes()             pcode.py
   ▼
 .xpc bytes (≤ 32 KB)
   │  prog put / data / end  link.py ── USB serial or ──▶ shell: prog command    prog.c
   │                                    WiFi TCP 7777        │ rx_begin/rx_data/rx_finish
   │                                                         │ xvm_load() checks it
   │                                                         ▼
   │                                                    <name>.xpc in flash  (picoOS fs)
   │  prog run <name>        link.py ─────────────────▶    │ prog_start(): load()
   │                                                         ▼
   │                                                    "prog" process, prio 4
   │                                                         │ wait for button,
   │                                                         │ calibrate gyro
   │                                                         ▼
   │                                                    xvm_run()             xvm.c
   │                                                         │ SYS → vm_call() prog.c
   │                                                         ▼
   │                                                    drivetrain, sensors   src/xrp/
   ◀── "@prog ..." and "| text" lines ──────────────────────┘
```

Studio never sends Python to the robot. It sends a small compiled program,
the *pcode*, in a file format called `.xpc`. The robot has no compiler. It
has an interpreter, `src/vm/xvm.c`, that runs `.xpc` files. Studio has the
same interpreter written in Python, `studio/xrpstudio/vm.py`, for its
simulator. Both run the same bytes and must give the same results.

| Step | Where | Code |
|---|---|---|
| Parse and compile | PC | `studio/xrpstudio/compiler.py` |
| Robot function table (ids, limits, help) | PC | `studio/xrpstudio/lang.py` |
| File format, opcodes | PC | `studio/xrpstudio/pcode.py` |
| Send, run, stop, read replies | PC | `studio/xrpstudio/link.py` |
| Buttons and menus that start it | PC | `studio/xrpstudio/app.py` (`send()`) |
| `prog` shell command, receiving, storing, starting | Robot | `src/apps/prog.c` |
| Start `main` at power-on | Robot | `src/apps/app_table.c` → `prog_init()` |
| Check and run `.xpc` | Robot | `src/vm/xvm.c`, `src/vm/xvm.h` |
| Motors, sensors, gyro | Robot | `src/xrp/` |

## 2. Compiling: Python source to pcode

`compile_source(text)` in `compiler.py` turns the editor's text into a
`pcode.Program`, or raises `CompileError(line, message)` with a message
written for a student. Studio calls it both for **Run** (the simulator) and for
**Send** / **Send and run** (the robot), so the robot gets exactly what the
simulator ran.

### 2.1 Parsing

The compiler does not have its own parser. It calls Python's `ast.parse()`,
so the student's program must be valid Python. Syntax errors come back
from Python with their line number, with a little rewording
("perhaps you forgot" becomes "did you forget"). A NUL character, or a
program nested so deeply that Python's parser runs out of recursion, is
refused with its own message.

`compile_tree()` takes the syntax tree rather than text, so another front end
could build the same tree and share the rest of the compiler.

### 2.2 What is allowed

The student language is a small part of Python:

- numbers (every value is a 32-bit float), variables, `+ - * / // % **`,
  comparisons (including chains like `0 < x < 10`), `and`, `or`, `not`,
  `x if c else y`
- `if` / `elif` / `else`, `while`, `for i in range(...)`, `break`, `continue`
- `def` with plain parameters, default values that are plain numbers,
  `return`, `global`
- `print()` with text and numbers, `str()`, f-strings with `{x}` or `{x:.Nf}`
- the robot functions in `lang.py`, plus `abs`, `min`, `max`, `int`, `round`

Everything else is refused by name: `NOT_SUPPORTED` in `compiler.py` maps
each unsupported kind of syntax (lists, classes, imports, `try`, `with`,
`lambda`, attribute access such as `robot.drive()`, and so on) to a message.
There are no text variables: text exists only inside `print()`.

### 2.3 Two passes over the program

`_Compiler.compile()` works in this order:

1. **Split the top level.** Each top-level `def` is *declared*
   (`declare()`): its name, parameters and defaults are checked, and it gets a
   function number, 1 upwards in the order written. Function 0 is always the
   main program. Every other top-level statement is part of the main program.
2. **Find the global variables.** Every name the main program assigns
   (`_assigned()`), and every name a function declares `global`, gets a global
   slot, 0 upwards. Names of robot functions, `print`, `range`, `str` and the
   student's own functions cannot be variables.
3. **Compile the main program,** then a `HALT`.
4. **Compile each function** after it (`function()`). Its parameters take local
   slots 0, 1, ...; every other name it assigns, unless declared `global`, gets
   the next local slot. A function ends with `INT 0`, `RET`, so one that falls
   off its end returns 0.
5. **Build the `Program`** and refuse it if its bytes would pass 32768
   (`MAX_FILE` in `pcode.py`; see [section 3.1](#31-how-big-a-program-can-be)).

Because globals are found before any code is generated, a function can use a
global that the main program sets later in the file. A *call* to a function
from the main program must come after its `def` (the compiler checks the line
numbers), as it would in Python.

### 2.4 A stack machine

The pcode is for a stack machine. An expression pushes its value on the
stack; an operator pops its operands and pushes the answer. `x = a + 2`
becomes:

```
LDG a     push a
INT 2     push 2
ADD       pop both, push a + 2
STG x     pop into x
```

Variables are slots. Globals are in their own table (`LDG`/`STG`). A
function's locals live at the bottom of its part of the stack (`LDL`/`STL`),
so each call gets fresh ones.

### 2.5 Numbers

`number()` rounds every literal to a 32-bit float first, as the robot will.
A whole number from -128 to 127 is coded in the instruction itself
(`INT n`, two bytes). Any other number goes into the constant table once
and is pushed with `CONST k`. There can be 255 different constants.
`True` and `False` are just 1 and 0.

### 2.6 Control flow and jumps

Jumps use absolute 16-bit addresses in the code. When the compiler does not
yet know a target, `jump()` writes 0 and remembers where; `patch()` fills it
in later.

- **`if`/`elif`/`else`:** the test, then `JZ` past the body; with an `else`, a
  `JMP` at the end of the body skips over it.
- **`while`:** the test and `JZ` to the end, the body, then `JMP` back to the
  top. `while True:` (any non-zero constant) has no test at all.
- **`break`** is a `JMP` to the end, patched when the loop closes.
  **`continue`** is a `JMP` to the loop's top.
- **`and` / `or`** short-circuit with `JZK` / `JNZK`: if the left side
  decides the answer, jump to the end and keep it on the stack, otherwise pop
  it and work out the right side. As in Python, `a and b` gives `a` or `b`,
  not just 1 or 0.
- **`for i in range(start, stop, step)`** reserves three hidden local slots
  for the counter, the stop and the step. It stores the three values, runs
  `FORPREP` once (which checks they are whole numbers and the step is not 0),
  then at the top of each pass `FORNEXT`, which either pushes the counter and
  adds the step, or jumps out. The pushed counter is stored into `i`. This is
  why `range()` is only allowed in a `for` loop.

### 2.7 Calls

- **Robot functions and `abs`/`min`/`max`/`int`/`round`:** the arguments
  are pushed in parameter order, with keyword arguments put in place and
  missing ones filled from the defaults in `lang.py`. Then `SYS id`, where
  `id` is the function's number in `lang.py`. `SYS` always pushes a result;
  for a call used as a statement, such as `drive(30)`, the compiler adds a
  `POP`. `min`/`max` with more than two arguments become a chain of two-argument
  `SYS` calls.
- **The student's functions:** the same argument handling, then `CALL n`.
- A program that calls `button()` gets flag bit 0 set in the file header.
  The robot uses it to change how its button stops the program
  ([section 10.3](#103-stopping)).

### 2.8 print()

`print()` is not a function call in pcode. The compiler splits its arguments
into pieces of text and numbers, puts a space between arguments, joins
neighbouring text, and emits:

- `PSTR s` for each piece of text (from the string table, at most 255 bytes
  each; longer text is split),
- the expression, then `PNUM` (up to 6 significant digits, like `%.6g`) or
  `PFIX n` (for `{x:.nf}`, `n` from 0 to 6),
- `PNL` to end the line. A `\n` inside the text is also turned into `PNL`,
  so each printed line travels on its own.

### 2.9 The line table

Every time `emit()` writes an instruction for a new source line, it records
`(code address, source line)`. The interpreters use this table to say which
line a run-time error happened on, and the simulator uses it to highlight the
line being run. It costs 4 bytes per entry in the file.

## 3. The `.xpc` file format

`pcode.Program.to_bytes()` writes it and `Program.from_bytes()` reads it; on
the robot, `xvm_load()` reads it. All numbers are little-endian.

```
offset size  field
  0     4    magic "XVM1"
  4     1    format version, 1
  5     1    flags: bit 0 = the program calls button()
  6     2    size of the whole file in bytes
  8     4    CRC-32 (zlib) of bytes 12 .. end
 12     1    number of global variables
 13     1    number of functions (function 0 = main program)
 14     1    number of constants
 15     1    number of strings
 16     2    bytes of code
 18     2    entries in the line table
 20          constants:  float32 each
             functions:  u16 code address, u8 parameters, u8 local slots
                         (parameters included); 4 bytes each
             strings:    u8 length, then that many UTF-8 bytes; one after another
             code:       one-byte opcode, then its operands
             lines:      u16 code address, u16 source line; sorted by address
```

The function table has no names; the compiler keeps them only for itself.
Neither does the file keep the source: only the compiled program is stored on
the robot, so the student keeps the `.py` file.

### 3.1 How big a program can be

A program can be up to **32768 bytes** (32 KB): `MAX_FILE` in `pcode.py` and
`XVM_MAX_FILE` in `src/vm/xvm.h`, which must be the same number.

- **The format** would allow 65535 bytes. The size, the code length, every
  jump and function address, and line numbers are all 16-bit. Raising the
  limit up to there needs no new format version.
- **The file system** is no longer a limit. Up to picoOS 0.7, a file was one
  4 KB flash sector, so programs were limited to 4096 bytes. From picoOS 0.8 a
  file is a chain of 4 KB clusters, and `vfs_read` / `vfs_write` cross from one
  cluster to the next by themselves.
- **RAM** is what sets the limit. The robot keeps the whole program in RAM
  while it receives it and while it runs, because the interpreter reads it
  through plain pointers (section 8.2). The Pico W's picoOS heap is 104 KB.
  About 100 KB of it is free at start-up, and about 67 KB is still free with
  a 31.5 KB program loaded and the robot library running. 32 KB leaves room
  for WiFi and the rest. To keep a big program from needing twice its size,
  the robot holds only one program in memory at a time (section 7).
- **Sending time** grows with size: 48 bytes per command, so a 31.5 KB
  program takes about 5.5 s over USB.
- **Other limits** are usually reached long before 32 KB: 32 functions,
  64 globals, 255 different constants (section 13).

XRPOS before 0.5.2 refuses programs over 4096 bytes with "bad program size".
Studio then tells the student to update XRPOS.

## 4. The instruction set

`OPS` in `pcode.py` and the `enum` at the top of `xvm.c` list the same
opcodes in the same order. Operands follow the opcode: `B` is a u8, `b` an
i8, `H` a u16.

| # | Name | Operands | What it does |
|---|---|---|---|
| 0 | `HALT` | | End the program (normal end) |
| 1 | `CONST` | B k | Push constant k |
| 2 | `INT` | b n | Push the whole number n (-128..127) |
| 3 | `LDG` | B g | Push global g |
| 4 | `STG` | B g | Pop into global g |
| 5 | `LDL` | B l | Push local l of this function |
| 6 | `STL` | B l | Pop into local l |
| 7 | `POP` | | Drop the top value |
| 8–14 | `ADD SUB MUL DIV FDIV MOD POW` | | Pop b, pop a, push a ∘ b |
| 15 | `NEG` | | Negate the top value |
| 16 | `NOT` | | 1 if the top is 0, else 0 |
| 17–22 | `EQ NE LT LE GT GE` | | Pop b, pop a, push 1 or 0 |
| 23 | `JMP` | H addr | Jump |
| 24 | `JZ` | H addr | Pop; jump if it was 0 |
| 25 | `JZK` | H addr | If the top is 0, jump and keep it; else pop it |
| 26 | `JNZK` | H addr | If the top is not 0, jump and keep it; else pop it |
| 27 | `CALL` | B f | Call function f; its arguments are on the stack |
| 28 | `RET` | | Pop the result, leave the function, push the result |
| 29 | `SYS` | B id | Call robot function `id` (`lang.py`); always pushes a result |
| 30 | `FORPREP` | B l | Check locals l, l+1, l+2 (counter, stop, step) |
| 31 | `FORNEXT` | B l, H addr | If not done, push the counter and add the step; else jump |
| 32 | `PSTR` | B s | Print string s |
| 33 | `PNUM` | | Pop and print a number (`%.6g`) |
| 34 | `PFIX` | B n | Pop and print with n decimals |
| 35 | `PNL` | | End the printed line |

## 5. A worked example

This program:

```python
def side(cm):
    drive(cm)
    turn(90)

for i in range(4):
    side(30)
print("done", yaw())
```

compiles to a 118-byte file. One global (`i`), two functions (main and
`side`), one constant (`0.5`, the default effort; 30 and 90 fit in `INT`),
one string (`"done "`). `pcode.Program.disassemble()` shows the code:

```
addr  line  instruction
   0     5  INT     0        range(4) is range(0, 4, 1)
   2     5  INT     4
   4     5  INT     1
   6     5  STL     2        step  → hidden local 2
   8     5  STL     1        stop  → hidden local 1
  10     5  STL     0        start → hidden local 0
  12     5  FORPREP 0        check them
  14     5  FORNEXT 0 28     done? jump to 28; else push the counter
  18     5  STG     0        ... into i
  20     6  INT     30
  22     6  CALL    1        side(30)
  24     6  POP              throw away what side() returned
  25     5  JMP     14
  28     7  PSTR    0        "done "
  30     7  SYS     8        yaw()
  32     7  PNUM
  33     7  PNL
  34     7  HALT
  35     2  LDL     0        side: cm is local 0
  37     2  CONST   0        effort=0.5 filled in from lang.py
  39     2  SYS     0        drive
  41     2  POP
  42     3  INT     90
  44     3  CONST   0
  46     3  SYS     1        turn
  48     3  POP
  49     3  INT     0        fell off the end: return 0
  51     3  RET
```

Main has 3 local slots (the hidden `for` slots); `i` is a global because the
main program assigns it. The file starts:

```
0000 58 56 4d 31 01 00 76 00 81 4e 27 ba 01 02 01 01   "XVM1" v1 flags=0 size=118 crc  1 global 2 funcs 1 const 1 string
0010 34 00 07 00 00 00 00 3f 00 00 00 03 23 00 01 01   52 code bytes, 7 lines | 0.5f | main@0 0p 3l | side@35 1p 1l
0020 05 64 6f 6e 65 20 02 00 02 04 02 01 06 02 ...     len 5 "done " | code ...
```

To see any program this way, from `studio/`:

```bash
python3 -c "from xrpstudio.compiler import compile_source; \
print(compile_source(open('my.py').read()).disassemble())"
```

## 6. Sending the file to the robot

### 6.1 The connection

`link.open_link()` uses USB if a Pico is plugged in (`SerialLink`, matched
by USB vendor 0x2E8A, 115200 baud), otherwise the robot's own WiFi network
(`TcpLink`, TCP to 192.168.77.1 port 7777). Either way Studio talks to the
same picoOS shell a person would type at: the TCP connection is the shell
console carried over WiFi (picoOS `netcon`). `RobotLink` sits on top and
works the same for both.

### 6.2 The protocol

Studio types ordinary shell commands, one per line ending in `\r`, and
waits for the answer. Every `prog` command ends with exactly one line that
Studio looks for:

```
@prog ok <command> ...      it worked
@prog err <why>             it did not; <why> is shown to the student
```

A background thread (`RobotLink._reader`) splits everything the robot sends
into lines. It strips the `pico> ` prompt, ignores the shell's echo and any
other text, and sorts the rest: `@prog ok` / `@prog err` replies go to the
command waiting for them, `| ` lines are program output, and other
`@prog ...` lines are events (section 11). A command waits up to 3 seconds
for its reply.

### 6.3 Send

`app.py` `send()` compiles the program and picks a name: `main` for
**Run at power-on**, otherwise the file name cut to 11 characters of
`A-Z a-z 0-9 _ -` (`program_name()`). For **Send and run** it first asks the
robot `prog info` and warns if the battery switch looks off. Then, on a worker
thread, `RobotLink.send()` does:

```
prog put square 118                       start; the robot reserves 118 bytes
prog data 0 58564d310100760081...         48 bytes as 96 hex digits
prog data 48 ...                          the next 48, at offset 48
prog data 96 ...                          the last 22
prog end ba274e81                         the CRC-32 of all 118 bytes, in hex
```

Each line waits for its `@prog ok`. 48 bytes per line keeps each command
line short for the shell. If a `data` line gets no answer, Studio sends it
again: the robot accepts a repeat of the last piece, because the first one may
have arrived and only its reply been lost. Before **Send and run** and
**Run at power-on**, `make_idle()` stops any running program first (with
`prog status` / `prog stop`), because the robot will not replace a program
while one runs.

For **Send and run**, Studio then sends `prog run <name>`.

## 7. Storing it on the robot

`cmd_prog()` in `prog.c` handles the three steps:

- **`put <name> <size>`** → `rx_begin()`: checks the name (1–11 characters
  of `A-Z a-z 0-9 _ -`) and the size (20 to 32768 bytes), and refuses while a
  program is running ("a program is running: stop it first"). It then frees
  the program kept from the last run (section 8.2), so that only one program
  is in memory at a time, and `kmalloc`s a receive buffer of exactly that
  size. A new `put` throws away an unfinished one.
- **`data <offset> <hex>`** → `rx_data()`: the offset must be the end of what
  has arrived so far, or the start of the last piece again (a repeat). The
  hex is decoded into the buffer. Pieces cannot skip ahead or run past the
  size.
- **`end <crc>`** → `rx_finish()`, then the buffer is freed:
  1. all the bytes must have arrived;
  2. their CRC-32 must equal the one Studio sent ("the program was damaged on
     the way" otherwise);
  3. no program may be running;
  4. **the robot never stores something that could not run:** it calls
     `xvm_load()` on the bytes (section 8.2) and refuses the file if that
     fails;
  5. there must be room for the whole file: `fs_free_bytes()` must be at
     least its size, even when it replaces a file of the same name, because
     picoOS writes the new file beside the old one (copy on write) and only
     then lets go of the old one. Otherwise: "the robot's storage is full:
     remove a program with prog rm";
  6. it writes `<name>.xpc` to the picoOS flash file system
     (`vfs_open(... O_CREAT | O_TRUNC)`, `vfs_write`, `vfs_close`). The close
     makes the new file the real one, all at once: a power cut before then
     leaves the old file whole. If `vfs_write` takes fewer bytes than it was
     given, the close would keep the part written, so the robot deletes the
     file instead and reports the storage as full.

The file is now an ordinary picoOS file and survives power-off. `prog list`
shows the `.xpc` files, `prog rm <name>` deletes one, and `ls` in the shell
shows them with every other file.

## 8. Loading and starting a program

### 8.1 Three ways to start

`prog_start(name, when)` is the one way a program starts. It is reached from:

| Trigger | `when` | What happens before the program runs |
|---|---|---|
| `prog run <name>` (Studio's **Send and run**, or typed) | `PROG_ON_BUTTON` | `@prog button`; waits up to 2 minutes for the XRP button to be pressed and let go, then 0.4 s |
| `prog run <name> now` | `PROG_NOW` | nothing |
| Power-on, if `main.xpc` exists | `PROG_POWER_ON` | `@prog countdown`; the LED blinks for 3 s; a button press or `stop` cancels |

The power-on path: picoOS calls `picoos_project_init()` in
`src/apps/app_table.c` once at boot, before it waits for USB. That calls
`prog_init()`, which registers the `prog` command and, if `main.xpc` can be
opened, calls `prog_start("main", PROG_POWER_ON)`. If it cannot start, the
reason is kept for `prog status`, because nobody may be watching.

### 8.2 Loading

`prog_start()` refuses if a program is already running, then `load()`:

1. Opens `<name>.xpc` with `vfs_open`.
2. Frees the previous program.
3. Reads the 20-byte header and takes the file's size from it. A size under
   20 or over 32768 is refused as damaged.
4. `kmalloc`s an `xvm_t` (the interpreter's state: stack, globals, call
   frames, output buffer, about 1.1 KB) and a buffer of exactly that size, so a
   small program takes little memory.
5. Copies the header in and reads the rest of the file after it. The file
   must end exactly there: if it is shorter or longer than its header says,
   it is damaged.
6. Calls `xvm_load(vm, data, size)`.

The program and its state are kept in these two blocks until the next
program is loaded, rather than freed when it ends. That way nothing is left
pointing at freed memory if the process is killed.

`xvm_load()` does not copy anything. It checks the file and sets pointers into
the buffer for the constants, function table, strings, code and line table.
It refuses the file, with a message, if:

- it is smaller than the 20-byte header or the magic is not `XVM1`
  ("not an XRP program");
- the format version is not 1 ("made by a different version of XRP Studio");
- it is larger than 32768 bytes, its size field is not its real size, or its
  CRC-32 is wrong ("the program file is damaged");
- the sections do not add up exactly to the file size, there is no function
  0, or there are more than 64 globals;
- a constant is not a finite number;
- a function starts outside the code, has more parameters than local slots,
  or more than 128 local slots;
- function 0 (the main program) takes parameters.

What it does *not* check up front, it checks at run time, instruction by
instruction (section 9.2). The file is checked twice in all: when it is
stored (`rx_finish`) and every time it is loaded, which also catches flash
that has changed since.

### 8.3 The program's process

`prog_start()` then creates a picoOS process named `prog` with one thread,
`prog_thread`, at priority 4 with a 3 KB stack. It records the process id and
its serial number, so `prog_is_running()` can tell later whether *that* process
is still alive, and returns at once: the shell answers `@prog ok run` while the
program waits for its button.

`prog_thread()`:

1. `xrp_init()`: starts the robot library if this is its first use (motors,
   encoders, the `xrp-ctl` control thread, ...).
2. Waits for the button or counts down, as in the table above.
3. `settle_gyro()`: calibrates the gyro for 0.6 s, checks the yaw has not
   drifted more than 0.3° in 0.2 s, and repeats (up to 10 times) if the robot
   was still being moved. Then it sets yaw to 0. This is why the robot must
   be kept still for a second after its button is pressed.
4. Notes the start time for `time()`, prints `@prog start <name>`, and gives
   the drivetrain its cancel hook, `drivetrain_set_cancel(should_stop)`.
5. **`xvm_run(s_vm, &host)`** runs the program (section 9).
6. Afterwards, however it ended: clears the cancel hook, `xrp_stop_all()`
   (motors off) and turns the LED off.
7. Records the result ("done", "stopped", or "error <line> <why>") for
   `prog status`, clears the running pid, and prints `@prog <result>`.

## 9. The interpreter loop

### 9.1 State

`xvm_run()` starts from scratch on every run:

- `pc`: the address of function 0.
- The value stack, `float stack[129]`. A function's locals are at the bottom
  of its part of the stack, from `bp`; its working values are above them, from
  `floor_`. Main's locals start at 0.
- `globals[64]`.
- Up to 16 call frames, each the return address, the caller's `bp` and the
  caller's function number.

Every variable starts as NaN. NaN means "no value yet": no calculation can
produce one (they fail with "the answer is too big" first), so reading a NaN
gives "a variable is used here before it has a value".

### 9.2 One instruction

Each pass of the loop:

1. Remembers `at = pc` for error messages.
2. Checks that `pc` and the whole instruction, operands included, are inside
   the code, and that the opcode exists.
3. Moves `pc` past it.
4. Counts it. Every 200 instructions it calls `host->tick(1)`: 1 ms passes.
5. Does it, with checks: every constant, global, local, string and function
   number is checked against its table; every pop is checked against the
   function's working values (`NEED`), so a program cannot pop its own locals
   or its caller's; every push is checked against the stack's size.

A damaged program therefore ends with "the program file is damaged" and never
reads or writes memory it does not own. A real program from the compiler
never hits these checks; they are there for files that are damaged or not
made by Studio.

### 9.3 Arithmetic

All values are 32-bit floats. After every operation, `finish()` turns an
infinite result into the error "the answer is too big", and rounds a result
too small for a normal float to 0, because the RP2040 has no denormals and the
PC version must give the same answer. Division and `%` by 0 are errors. `%`
and `//` follow Python's signs (the result of `%` has the sign of the divisor).
`**` only takes whole powers from -32 to 32, done by repeated multiplication so
that both interpreters round the same way.

### 9.4 Calls and returns

`CALL f` checks there are at least as many working values as `f` has
parameters, and that the call depth is under 16. Those top values become the
callee's first locals (its `bp` is placed under them). The rest of its local
slots are pushed as NaN, and a frame records where to come back to. `RET`
takes the top value, drops everything from `bp` up, restores the caller's
`pc`, `bp` and function, and pushes the value.

### 9.5 Robot functions

`SYS id`:

1. finds `id` in the interpreter's own function table (`s_funcs` in
   `xvm.c`), which has the same names, argument counts and limits as `lang.py`;
2. pops the arguments and checks each against its limits, for example
   "drive(): cm must be between -1000 and 1000, not 2000" or
   "servo(): number must be a whole number";
3. does `abs`, `min`, `max`, `int` and `round` itself;
4. passes anything else to `host->call(id, args, &result)` (section 10);
5. checks and pushes the result.

### 9.6 Printing

`PSTR`, `PNUM` and `PFIX` add text to a 96-byte output buffer; if it fills,
it is sent as a part-line. `PNL` sends the rest as the end of a line and
also lets 1 ms pass. Numbers are formatted by the interpreter's own code, not
`printf`, which differs between the Pico and a PC: `PNUM` matches Python's
`%.6g` and `PFIX n` matches `%.nf`, rounding halves to even as Python does.

### 9.7 How it ends

- `HALT` → `XVM_DONE`.
- A host function returns false (asked to stop) → `XVM_STOPPED`.
- Any error → `XVM_ERROR`, with the message in `vm->error` and the source line
  in `vm->error_line`, found by looking up `at` in the line table.

## 10. Robot functions, time and stopping

The interpreter is portable C with no Pico SDK or picoOS calls. It reaches the
robot only through three functions that `prog.c` gives it in an
`xvm_host_t`:

| Host function | In `prog.c` | Called |
|---|---|---|
| `call(id, args, &result)` | `vm_call()` | for each robot function |
| `tick(ms)` | `vm_tick()` | every 200 instructions, after each printed line, and for `wait()` |
| `print(text, len, eol)` | `vm_print()` | for each finished or full output buffer |

### 10.1 vm_call

`vm_call()` maps each id to the XRPOS library in `src/xrp/`:

| Function | Calls |
|---|---|
| `drive(cm, effort)` | `drivetrain_straight(cm, effort, 3000 + 200·|cm| ms)`; 1 if it got there |
| `turn(deg, effort)` | `drivetrain_turn(deg, effort, 3000 + 30·|deg| ms, true)` (gyro); 1 if it got there |
| `set_speed`, `set_effort`, `stop` | `drivetrain_set_speed/effort`, `drivetrain_stop` |
| `distance()` | `rangefinder_distance_cm()`; no echo gives 999 |
| `line_left()`, `line_right()` | `reflectance_get_left/right()` |
| `yaw()`, `heading()`, `reset_yaw()` | `imu_get_yaw/heading`, `imu_reset_yaw` |
| `servo(n, deg)` | `servo_set_angle(XRP_SERVO_1 or _2, deg)` |
| `led(on)`, `button()` | `board_led_set`, `board_is_button_pressed` |
| `wait_button()` | `wait_press()`: a press and release |
| `wait(s)` | `vm_tick(s · 1000 ms)` |
| `time()` | seconds since the program started |
| `battery()` | `board_get_battery_voltage()` |

`drive()` and `turn()` block the program's thread until the move is done, times
out, or is cancelled. The timeouts are `xvm_drive_timeout_ms()` and
`xvm_turn_timeout_ms()` in `xvm.h`, the same as in `lang.py`, so the simulator
gives up at the same moment. After every call, `vm_call()` returns
`!should_stop()`, so a stop request during a call ends the program as soon as
the call returns.

### 10.2 Time and the motor watchdog

The control thread, `xrp-ctl`, stops all motors if nobody has called
`xrp_feed()` for 500 ms while a motor is on. A student program that sets the
wheels going with `set_speed()` and then calculates for a while must not trip
it, so `vm_tick()` feeds the watchdog as time passes. `vm_tick()` sleeps in
steps of at most 10 ms (`sys_sleep`), checking `should_stop()` and feeding the
watchdog each step. Since the interpreter calls it every 200 instructions,
even a busy loop like `while True: x = x + 1` sleeps 1 ms in every 200
instructions. That keeps the watchdog fed, gives lower-priority threads time
to run, and lets the program be stopped. If the program's thread dies, the
feeding stops and the watchdog stops the wheels.

### 10.3 Stopping

`should_stop()` is the one place that decides. It is called from `vm_tick()`,
after every robot function, from the button waits, and, through
`drivetrain_set_cancel()`, every loop of `drivetrain_straight()` and
`drivetrain_turn()`, so even a long drive stops at once. It returns true if:

- `prog stop` was sent (Studio's **Stop robot**), which sets `s_stop`;
- the shell's `stop` command was typed: `xrp_request_stop()` increases
  `xrp_stop_count()`, which no longer matches the count `prog_start()` recorded;
- the XRP button is held, once the program has started: 30 ms (just longer
  than contact bounce) for most programs, but 1 second for a program whose
  header has the "calls `button()`" flag, so that the program itself can use
  short presses. `wait_button()` also takes short presses for itself, and a
  1 second hold stops the program.

The interpreter then returns `XVM_STOPPED`, and `prog_thread()` turns the
motors off.

## 11. Output and errors back to Studio

`vm_print()` sends each line the program prints as:

```
\r| text\r\n        a whole line, or the last part of one
\r|+text\r\n        part of a line longer than 96 bytes; more follows
```

`prog_thread()` reports what the program is doing:

```
@prog button <name>          waiting for the XRP button
@prog countdown <name>       main is about to run at power-on
@prog start <name>           running
@prog done                   reached its end
@prog stopped                stopped by the button, prog stop or stop
@prog stopped before it started
@prog error <line> <why>     a run-time error
```

The leading `\r` makes each line start fresh even when the shell's prompt is
on the screen. Over USB or WiFi, `RobotLink._line()` joins `|+` parts into
whole lines and queues them as events: `("output", text)`, `("start", "")`,
`("error", "<line> <why>")`, and so on. `app.py` `_robot_event()` shows them in
the output pane, sets the status bar, and for an error highlights the line in
the editor if the editor still holds the program that was sent.

The result also stays on the robot until the next program or power-off. When
Studio connects, it asks `prog status` (`@prog ok status idle main: done`) so
it can show how a power-on program went while nobody was watching.

## 12. The simulator runs the same file

**Run** (F5) in Studio compiles the same way, then runs the `Program` in
`vm.py`, not the bytes on a robot. `vm.py` is a line-for-line copy of
`xvm.c` in Python: the same opcodes and checks, the same 32-bit rounding after
every operation (`f32()`), the same error messages, the same 200 instructions
per millisecond, and the same argument limits from `lang.py`. Instead of a
host that sleeps, its `run()` is a generator that yields how many milliseconds
should pass, so the simulator (`sim.py`) owns the clock and can run the
program slower or faster than real time. The robot functions are carried out
by the simulated robot in `sim.py`, which uses the same control loops and
constants as the firmware (`model.py`).

The tests keep the two interpreters the same. `studio/tests/test_cvm.py`
builds `xvm.c` on the PC with gcc, together with `src/vm/test/xvm_run.c` (a
pretend robot that logs every call), runs many programs through both, and
fails if any call, argument (compared bit for bit), printed line or result
differs. `studio/robot_check.py` does the same against a real robot over USB
or WiFi with programs that only calculate and print, so nothing moves.

## 13. Limits

| Limit | Value | Enforced by |
|---|---|---|
| File size | 32768 bytes (4096 before XRPOS 0.5.2) | compiler, `rx_begin`, `load`, `xvm_load` |
| Global variables | 64 | compiler, `xvm_load` |
| Functions, besides main | 32 | compiler |
| Parameters per function | 8 | compiler |
| Local slots per function, and main's hidden slots | 48 | compiler (`xvm_load` allows 128) |
| Different constants / text pieces | 255 each | compiler |
| Text in one `PSTR` | 255 bytes | compiler (splits longer text) |
| Value stack (locals + working values) | 128 | `xvm_run` ("the program needs too much memory here") |
| Calls inside calls | 16 | `xvm_run` ("too many functions inside functions") |
| Program name | 11 characters, so that `name.xpc` fits picoOS's 15 | `program_name()`, `name_ok()` |
| Whole numbers exact up to | 16,777,216 | the float32 format; `range()` refuses larger |
| Speed | 200 instructions per ms, about 2 ms of real time | both interpreters |
| One program at a time | | `prog_start()` |

## 14. Changing any of this

- **The interpreter:** change `src/vm/xvm.c` and `studio/xrpstudio/vm.py`
  together, then run `cd studio && python3 -m unittest`.
- **A robot function:** add it to `lang.py`, `sim.py`, the enum in
  `src/vm/xvm.h` and `s_funcs` in `src/vm/xvm.c`, and `vm_call()` in
  `src/apps/prog.c`. Never renumber an existing one: programs stored on robots
  use the numbers.
- **An opcode:** add it at the end of `OPS` in `pcode.py` and of the `enum` in
  `xvm.c`, with its operand bytes in `s_operands`.
- **The largest program:** change `MAX_FILE` in `pcode.py` and `XVM_MAX_FILE`
  in `xvm.h` together. Up to 65535 needs nothing else; check the heap on the
  robot with the shell's `mem` command after running a program that big.
- **The file format:** change `pcode.py` and `xvm_load()`, and raise the
  format version so that each side refuses files from the other instead of
  misreading them.
- **The `prog` protocol:** change `prog.c` and `link.py` together. Studio
  finds its replies by their `@prog` prefix, so keep that.
