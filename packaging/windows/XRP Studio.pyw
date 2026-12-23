# MIT License with Commons Clause
#
# Copyright (c) 2026 Jeff Curless
#
# Required Notice: Copyright (c) 2026 Jeff Curless.
#
# This software is licensed under the MIT License, subject to the Commons Clause
# License Condition v1.0. You may use, copy, modify, and distribute this software,
# but you may not sell the software itself, offer it as a paid service, or use it
# in a product or service whose value derives substantially from the software
# without prior written permission from the copyright holder.

"""Start XRP Studio on Windows with the computer's own Python: double-click this file.

It is in the .zip package, for computers that block the installer.  A .pyw file
runs without a console, so every problem has to be shown in a window.
"""

import sys
from tkinter import messagebox, Tk


def problem(text: str) -> None:
    """Show why XRP Studio cannot start, then end."""
    Tk().withdraw()
    messagebox.showerror("XRP Studio", text)
    sys.exit(1)


if sys.version_info < (3, 10):
    problem("XRP Studio needs Python 3.10 or newer. This is Python "
            + sys.version.split()[0] + ".")

try:
    from xrpstudio.app import main
except ModuleNotFoundError as e:
    if e.name != "xrpstudio":
        raise
    # Opened inside the .zip: Windows unpacks only the file that was clicked.
    problem("The xrpstudio folder is missing. Right-click the .zip file, choose "
            "Extract All, and open XRP Studio from the new folder.")

main()
