import unittest

from rules import Cutter, Joiner


class Join(unittest.TestCase):
    def test_unfinished_sentence_waits_for_the_next_piece(self):
        j = Joiner()
        self.assertEqual(j.add(0, 1, "근데 하민이가", None), [])
        self.assertEqual(j.add(1.2, 2.5, "스틱을 잡을까?", 0.8), [(0, 2.5, "근데 하민이가 스틱을 잡을까?")])

    def test_other_voice_long_gap_and_long_sentence_are_not_joined(self):
        for start, end, alike in ((1.2, 2, 0.1), (3, 4, 0.8), (1.2, 12, 0.8), (1.2, 2, None)):
            j = Joiner()
            j.add(0, 1, "근데 이거", None)
            self.assertEqual(j.add(start, end, "그래.", alike), [(0, 1, "근데 이거"), (start, end, "그래.")])

    def test_held_piece_comes_out_when_nothing_follows(self):
        j = Joiner()
        j.add(0, 1, "근데 이거", None)
        self.assertEqual(j.quiet(2), [])
        self.assertEqual(j.quiet(3), [(0, 1, "근데 이거")])
        self.assertEqual(j.quiet(9), [])


class Cut(unittest.TestCase):
    def test_cuts_at_a_pause_after_ten_seconds(self):
        c = Cutter()
        self.assertIsNone(c.look(9.9, None, None))
        self.assertIsNone(c.look(10.5, 10.2, None))
        self.assertEqual(c.look(11, None, (9, 10.4, "끝났어요.")), 11)
        self.assertIsNone(c.look(20.9, None, None))

    def test_waits_for_an_unfinished_sentence(self):
        c = Cutter()
        self.assertIsNone(c.look(11, None, (9, 10.4, "근데 하민이가")))
        self.assertEqual(c.look(12, None, (9, 10.4, "근데 하민이가")), 12)

    def test_cuts_at_fifteen_seconds_even_while_talking(self):
        self.assertEqual(Cutter().look(15.3, 9.0, None), 15)


if __name__ == "__main__":
    unittest.main()
