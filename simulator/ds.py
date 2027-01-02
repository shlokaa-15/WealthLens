"""Data structures and algorithms written by hand: stack, merge sort, binary search."""


class UndoStack:
    """Last in, first out: the newest state is the first one undone.

    Capped at max_size so repeated actions cannot grow server memory without limit.
    """

    def __init__(self, max_size=20):
        self._states = []
        self._max_size = max_size

    def push(self, state):
        """Put a state on top of the stack, dropping the oldest if full. O(1) typical."""
        if len(self._states) >= self._max_size:
            self._states.pop(0)
        self._states.append(state)

    def pop(self):
        """Remove and return the top state, or None if the stack is empty. O(1)."""
        if not self._states:
            return None
        return self._states.pop()


def merge_sort(items, key, reverse=False):
    """Return a new sorted list. key(item) gives the value to sort by.

    Time O(n log n), extra space O(n). Items with equal keys keep their order.
    """
    if len(items) <= 1:
        return list(items)

    middle = len(items) // 2
    left = merge_sort(items[:middle], key, reverse)
    right = merge_sort(items[middle:], key, reverse)
    return _merge(left, right, key, reverse)


def _merge(left, right, key, reverse):
    """Join two sorted lists into one sorted list."""
    merged = []
    i = 0
    j = 0
    while i < len(left) and j < len(right):
        left_key = key(left[i])
        right_key = key(right[j])
        # On a tie the left item goes first, which keeps the original order.
        if reverse:
            take_left = left_key >= right_key
        else:
            take_left = left_key <= right_key

        if take_left:
            merged.append(left[i])
            i += 1
        else:
            merged.append(right[j])
            j += 1

    # One list is finished, so the rest of the other is already in order.
    merged.extend(left[i:])
    merged.extend(right[j:])
    return merged


def binary_search(sorted_values, target):
    """Return the index of the first value >= target, or -1 if there is none.

    Time O(log n). The values must be in ascending order. The fixed projection
    always rises, so it works there. Random paths can fall, so it does not.
    """
    low = 0
    high = len(sorted_values) - 1
    answer = -1
    while low <= high:
        middle = (low + high) // 2
        if sorted_values[middle] >= target:
            answer = middle  # Big enough, but an earlier one may be too.
            high = middle - 1
        else:
            low = middle + 1
    return answer
