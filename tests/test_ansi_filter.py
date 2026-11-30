import unittest

from bouncer.ansi_filter import (
    classify_burst,
    is_single_line_art,
    strip_irc,
)


class TestAnsiFilter(unittest.TestCase):
    def test_strip_irc(self):
        text = "\x02Bold\x0F \x0304,01RedOnBlack\x03 \x1FUnderline\x1F"
        cleaned = strip_irc(text)
        self.assertEqual(cleaned, "Bold RedOnBlack Underline")

    def test_single_line_art(self):
        # Block characters
        self.assertTrue(is_single_line_art("████████████"))
        self.assertTrue(is_single_line_art("┌──────────┐"))

        # Dense color codes
        rainbow = "\x0304R\x0307A\x0308I\x0309N\x0312B\x0313O\x0306W"
        self.assertTrue(is_single_line_art(rainbow))

        # Repeated divider bar
        self.assertTrue(is_single_line_art("----------------------------------------"))
        self.assertTrue(is_single_line_art("========================================"))
        self.assertTrue(is_single_line_art("////////////////////////////////////////"))

        # Low alpha ASCII line
        self.assertTrue(is_single_line_art(".:*~*:._.:*~*:._.:*~*:._.:*~*:."))

        # Normal chat
        self.assertFalse(is_single_line_art("Hey what's up everyone?"))
        self.assertFalse(is_single_line_art("Check out this link: https://example.com"))

    def test_classify_burst_block_art(self):
        art_lines = [
            "██████╗  ██████╗ ██╗   ██╗███╗   ██╗███████╗",
            "██╔══██╗██╔═══██╗██║   ██║████╗  ██║██╔════╝",
            "██████╔╝██║   ██║██║   ██║██╔██╗ ██║███████╗",
            "██╔══██╗██║   ██║██║   ██║██║╚██╗██║╚════██║",
            "██████╔╝╚██████╔╝╚██████╔╝██║ ╚████║███████║",
        ]
        is_art, reason, conf = classify_burst(art_lines)
        self.assertTrue(is_art)
        self.assertIn(reason, ("block_art", "mixed_art"))
        self.assertGreaterEqual(conf, 0.8)

    def test_classify_burst_ascii_art(self):
        ascii_art = [
            "  /\\_/\\  ",
            " ( o.o ) ",
            "  > ^ <  ",
        ]
        is_art, reason, conf = classify_burst(ascii_art)
        self.assertTrue(is_art)
        self.assertEqual(reason, "ascii_art")

    def test_classify_burst_normal_chat(self):
        normal_lines = [
            "hey guys",
            "did you see that release yesterday?",
            "i was testing it out on windows and it worked great",
        ]
        is_art, reason, conf = classify_burst(normal_lines)
        self.assertFalse(is_art)
        self.assertEqual(reason, "normal_text")


if __name__ == "__main__":
    unittest.main()
