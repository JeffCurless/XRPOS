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

"""Studio finds its version in a git checkout and once installed."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from xrpstudio import dialogs


class Version(unittest.TestCase):
    def test_checkout(self):
        self.assertRegex(dialogs.studio_version(), r"^\d+\.\d+\.\d+$")

    def test_installed_copy_first(self):
        with tempfile.TemporaryDirectory() as d:
            beside, top = Path(d, "pkg"), Path(d, "top")
            top.write_text("1.2.3\n", encoding="utf-8")
            with mock.patch.object(dialogs, "VERSION_FILES", (beside, top)):
                self.assertEqual(dialogs.studio_version(), "1.2.3")     # only the checkout's
                beside.write_text("4.5.6\n", encoding="utf-8")
                self.assertEqual(dialogs.studio_version(), "4.5.6")     # the installed one wins

    def test_none(self):
        with mock.patch.object(dialogs, "VERSION_FILES", (Path("/nonexistent/VERSION"),)):
            self.assertEqual(dialogs.studio_version(), "unknown")


if __name__ == "__main__":
    unittest.main()
