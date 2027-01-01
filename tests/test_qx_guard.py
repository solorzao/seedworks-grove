"""Who decides: how the story goes and which version of a model goes into the game are the person's alone (C3, C19)."""
import unittest
from unittest import mock

import test_qr_rounds
import worktree


class WhatGoesIntoTheGame(test_qr_rounds.Rounds):
    def test_a_version_that_nobody_took_has_no_yes_and_does_not_land(self):
        copy = self.two()
        test_qr_rounds.test_a_worktree.write(copy, {"Assets/Game/Hanne.cs": test_qr_rounds.LOOK.replace("long", "short")})
        self.yes("save", "T-0003", "-m", "the best one", role="builder")
        self.move("T-0003", "qa")
        self.no("verify", "T-0003", role="qa", says=("BLOCKED [C19]", "the person has taken no version yet", "models.py ask"))
        with mock.patch.object(worktree, "taken_by_them"):
            self.yes("verify", "T-0003", role="qa")  # a yes from before there was this rule
        self.no("land", "T-0003", says=("BLOCKED [C19]",))


if __name__ == "__main__":
    unittest.main()
