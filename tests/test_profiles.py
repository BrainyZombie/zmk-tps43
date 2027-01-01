"""Keep production separate from experiments and from the live installer."""

import os
import runpy
import unittest
from unittest.mock import patch

import control
import image_config
import install


def profile(**options):
    with patch.dict(
        os.environ, {"TPS43_" + k: v for k, v in options.items()}, clear=True
    ):
        return runpy.run_path(image_config.__file__)


class Profiles(unittest.TestCase):
    def test_distinct_output_and_role_defaults(self):
        outputs = set()
        for role in ("6BR", "6BL"):
            right = role == "6BR"
            experiment = profile(IMAGE=role)
            self.assertTrue(experiment["RECOVERY"])
            self.assertEqual(experiment["VARIANT"], "press1" if right else "mac2")
            outputs.add(experiment["Z"])
            daily = profile(IMAGE=role, PROFILE="daily")
            self.assertFalse(daily["RECOVERY"] or daily["PRESSURE"])
            self.assertEqual(daily["CDC"], ["studio"] if right else [])
            for recovery in ("0", "1"):
                for studio in ("0", "1") if right else ("0",):
                    build = profile(
                        IMAGE=role, PROFILE="daily", RECOVERY=recovery, STUDIO=studio
                    )
                    self.assertEqual(build["RECOVERY"], recovery == "1")
                    self.assertEqual(build["STUDIO"], studio == "1")
                    outputs.add(build["Z"])
        outputs.add(profile(PRESSURE="0")["Z"])
        self.assertEqual(len(outputs), 9)
        for output in outputs:
            self.assertTrue(output.is_relative_to(image_config.ROOT / "build/cleanup"))

    def test_rejected_combinations(self):
        for options in (
            dict(PROFILE="release"),
            dict(IMAGE="6B"),
            dict(RECOVERY="0"),
            dict(IMAGE="6BL", RECOVERY="0"),
            dict(STUDIO="0"),
            dict(IMAGE="6BL", STUDIO="1"),
            dict(IMAGE="6BL", PRESSURE="1"),
            dict(PROFILE="daily", PRESSURE="1", RECOVERY="1"),
            dict(PROFILE="daily", PRESSURE="1"),
            dict(PROFILE="daily", RECOVERY="yes"),
            dict(PROFILE="daily", STUDIO=""),
            dict(PRESSURE="true"),
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                profile(**options)

    def test_installer_refuses_production_before_hardware_access(self):
        with (
            patch.object(install, "DAILY", True),
            patch.object(install, "unlocked") as unlocked,
            patch.object(install, "verify") as verify,
            patch.object(install, "check_volume") as volume,
        ):
            for operation in (
                install.checked_build,
                install.resume,
                lambda: install.run(False, False, False),
                lambda: install.copy(b"", 0),
            ):
                with self.assertRaisesRegex(ValueError, "experiments"):
                    operation()
            unlocked.assert_not_called()
            verify.assert_not_called()
            volume.assert_not_called()

    def test_no_recovery_client_never_attempts_studio(self):
        with (
            patch.object(control, "RECOVERY", False),
            patch.object(control, "identify") as identify,
        ):
            with self.assertRaisesRegex(ValueError, "no recovery port"):
                control.request("restart")
            identify.assert_not_called()
