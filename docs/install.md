# Installing XRP Studio

One download sets up a computer for the XRP: **XRP Studio**, the **XRPOS firmware**
for the robot, and the **student book**. Get it from the
[Releases page](https://github.com/JeffCurless/XRPOS/releases).

| Computer | File | Needs admin? |
|---|---|---|
| Windows 10 or 11 | `xrpos-<version>-windows-setup.exe` | No |
| Linux, for one user | `xrpos-<version>-linux.tar.gz` | No |
| Debian, Ubuntu, Raspberry Pi OS, for everyone | `xrpos_<version>_all.deb` | Yes (sudo) |

## Windows
1. Download `xrpos-<version>-windows-setup.exe` and open it.
2. The installer is not signed, so Windows may say **"Windows protected your PC"**.
   Choose **More info**, then **Run anyway**.
3. Follow the steps. It installs for the person who is logged in, in
   `%LOCALAPPDATA%\Programs\XRPOS`, and never asks for an administrator password.
   Python is included: nothing else needs to be installed.

The Start menu gets an **XRP Studio** folder with **XRP Studio**, **XRP Student Book**
and **XRPOS firmware** (the folder with the robot's firmware). To upgrade, run a newer
installer. To remove it, use **Settings > Apps** and pick **XRP Studio**.

### "Smart App Control blocked an app that may be unsafe"
Some Windows 11 computers have **Smart App Control** turned on, usually ones where
Windows was newly installed or reset; computers a school manages usually have it off.
It blocks programs that are not signed, and unlike the message above it has no
**Run anyway** button. XRP Studio is not signed, because a signing certificate costs
money every year.

To install it on such a computer, someone who may change its settings turns Smart App
Control off: **Windows Security > App & browser control > Smart App Control settings > Off**.
Microsoft says recent Windows updates allow turning it back on later; on older versions,
turning it on again needs Windows to be reset. Decide whether that is acceptable for the
computer before you turn it off.

## Linux, one user (no sudo)
```bash
tar xzf xrpos-<version>-linux.tar.gz
xrpos-<version>/install.sh
```
It puts everything in `~/.local/share/xrpos`, adds **XRP Studio** to the menu
(under Education) and the command `xrpstudio`. It needs Python 3.10 or newer with
Tkinter (`sudo apt install python3-tk`). It says what else is missing for the real
robot: pyserial (`python3-serial`) and membership of the `dialout` group. Run
`install.sh` from a newer version to upgrade; `~/.local/share/xrpos/uninstall.sh` removes it.

## Debian, Ubuntu, Raspberry Pi OS
```bash
sudo apt install ./xrpos_<version>_all.deb
```
apt installs Tkinter and pyserial too. The firmware is in `/usr/share/xrpos/firmware`
and the book in `/usr/share/xrpos/book`. Remove it with `sudo apt remove xrpos`.
Users need to be in the `dialout` group to use the robot's USB port
(`sudo usermod -aG dialout <user>`, then log out and in).

## Load XRPOS onto a robot
The firmware folder has `xrpos-picow-<version>.uf2` and *How to load XRPOS.txt*:
hold the Pico W's BOOTSEL button while plugging in the USB cable, then copy the `.uf2`
onto the **RPI-RP2** drive that appears. The robot restarts with XRPOS. Programs stored
on the robot are kept. Help > Robot info in Studio shows whether the robot's XRPOS
matches the Studio version.

## Making a release (maintainers)
1. Bump `VERSION`, then `./build` (firmware into `kits/`).
2. `./package` makes `kits/xrpos-<V>-linux.tar.gz` and `kits/xrpos_<V>_all.deb`.
   It needs `kits/xrpos-picow-<V>.uf2` and `docs/book/xrp-student-book.pdf`.
3. Commit and push, then `./package release`. It publishes GitHub release `v<V>` with
   the `.uf2`, both Linux packages and the book.
4. The **Windows installer** workflow (`.github/workflows/windows-installer.yml`) starts
   by itself. On a Windows runner it downloads the `.uf2` and book from the release,
   runs the Studio tests, freezes Studio with PyInstaller, builds the installer with
   Inno Setup (`packaging/windows/xrpos.iss`) and adds it to the release, after a few
   minutes. To run it again: Actions > Windows installer > Run workflow, with the tag.

The firmware is built on the Pi, not by GitHub: the picoOS submodule and the Pico SDK
are not set up there.
