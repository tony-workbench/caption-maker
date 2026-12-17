import unittest

import engine


class RegressionTests(unittest.TestCase):
    def test_bom(self):
        self.assertEqual(
            engine.parse("\ufeffWEBVTT\r\n\r\n00:01.000 --> 00:02.500\r\nTea"),
            [[1000, 2500, "Tea"]],
        )

    def test_no_silent_cue_loss(self):
        stamp = "00:01.000 --> 00:02.500\n"
        for text in (
            stamp + stamp + "Tea",
            "1\n" + stamp + "Tea\n2\n" + stamp + "Cup",
            "",
        ):
            with self.assertRaises(ValueError):
                engine.parse(text)
