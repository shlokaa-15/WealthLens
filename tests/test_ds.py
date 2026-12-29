"""Tests for simulator/ds.py. Run: python -m unittest tests.test_ds"""

import unittest

from simulator.ds import UndoStack, binary_search, merge_sort


def get_score(item):
    """Items in these tests are (name, score) pairs."""
    return item[1]


class TestUndoStack(unittest.TestCase):
    def test_last_in_is_first_out(self):
        stack = UndoStack()
        stack.push({"sip": 1000})
        stack.push({"sip": 2000})
        self.assertEqual(stack.pop(), {"sip": 2000})
        self.assertEqual(stack.pop(), {"sip": 1000})

    def test_pop_empty_gives_none(self):
        self.assertIsNone(UndoStack().pop())


class TestMergeSort(unittest.TestCase):
    def setUp(self):
        # a and c have the same score, so they show what happens on a tie.
        self.items = [("a", 2), ("b", 3), ("c", 2), ("d", 1), ("e", 5)]

    def test_ascending_keeps_tie_order(self):
        expected = [("d", 1), ("a", 2), ("c", 2), ("b", 3), ("e", 5)]
        self.assertEqual(merge_sort(self.items, get_score), expected)

    def test_descending_keeps_tie_order(self):
        expected = [("e", 5), ("b", 3), ("a", 2), ("c", 2), ("d", 1)]
        self.assertEqual(merge_sort(self.items, get_score, reverse=True), expected)

    def test_empty_and_single_item(self):
        self.assertEqual(merge_sort([], get_score), [])
        self.assertEqual(merge_sort([("a", 1)], get_score), [("a", 1)])

    def test_input_is_not_changed(self):
        before = list(self.items)
        merge_sort(self.items, get_score)
        self.assertEqual(self.items, before)


class TestBinarySearch(unittest.TestCase):
    def setUp(self):
        self.values = [10, 20, 20, 20, 30, 40]

    def test_exact_match(self):
        self.assertEqual(binary_search(self.values, 30), 4)

    def test_between_two_values(self):
        self.assertEqual(binary_search(self.values, 25), 4)

    def test_duplicates_give_first_index(self):
        self.assertEqual(binary_search(self.values, 20), 1)

    def test_target_below_all_values(self):
        self.assertEqual(binary_search(self.values, 5), 0)

    def test_not_found(self):
        self.assertEqual(binary_search(self.values, 41), -1)
        self.assertEqual(binary_search([], 10), -1)

    def test_matches_a_simple_loop(self):
        for target in range(0, 50):
            expected = -1
            for index, value in enumerate(self.values):
                if value >= target:
                    expected = index
                    break
            self.assertEqual(binary_search(self.values, target), expected)


if __name__ == "__main__":
    unittest.main()
