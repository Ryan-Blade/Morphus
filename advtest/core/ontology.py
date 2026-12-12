"""Seeded misconception catalog used by analysis, retrieval, and generation."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


def _item(
    id: str,
    topic: str,
    pattern: str,
    title: str,
    description: str,
    assumption: str,
    generator_hint: str,
    profile: str,
) -> dict[str, Any]:
    return {
        "id": id,
        "topic": topic,
        "pattern": pattern,
        "title": title,
        "description": description,
        "assumption": assumption,
        "generator_hint": generator_hint,
        "profile": profile,
    }


SEED_MISCONCEPTIONS: list[dict[str, Any]] = [
    _item("overflow_int_sum", "math", "integer sum large numbers overflow 32-bit long long", "32-bit sum overflow", "A signed 32-bit accumulator wraps or invokes undefined behavior when a valid sum exceeds its range.", "The result type must represent the sum of every allowed input value.", "Use several large same-sign values to exceed 2^31-1.", "all_max"),
    _item("overflow_mul", "math", "multiply product integer overflow large operands", "Intermediate multiplication overflow", "The product overflows before it is assigned to a wider destination type.", "Widen an operand before multiplication and bound intermediate values.", "Pair values near their allowed extremes.", "alternating_extremes"),
    _item("offbyone_binary", "binary_search", "binary search lower bound boundary off by one first last", "Binary-search boundary off by one", "The loop condition or interval update skips the first or last valid position.", "The search interval invariant covers every candidate index and terminates.", "Try singleton arrays and queries equal to or just outside an endpoint.", "min_size"),
    _item("greedy_not_optimal", "greedy", "greedy coin change locally optimal not globally optimal", "Greedy choice is not globally optimal", "Taking the locally largest or cheapest choice can block the globally optimal combination.", "A greedy-choice proof exists for this problem's exact structure.", "Prefer a supplied counterexample; otherwise mix small and large values.", "alternating_extremes"),
    _item("duplicate_not_handled", "sorting", "duplicate equal values dedup set unique repeated", "Duplicate values are mishandled", "The algorithm assumes all keys are unique and drops or double-counts equal elements.", "Correctness must hold when multiple values are equal.", "Make all repeated values identical, then add a second duplicate-heavy case.", "all_equal"),
    _item("mod_negative", "math", "negative modulo remainder normalize modular arithmetic", "Negative modulo normalization", "A language's remainder operator can return a negative value for a negative dividend.", "Normalize modulo results into the specified non-negative range.", "Use minimum allowed negative inputs and a positive modulus.", "negative"),
    _item("float_precision", "math", "floating point precision epsilon comparison decimal", "Floating-point precision loss", "Exact equality or premature rounding fails around close values or large magnitudes.", "The comparison tolerance and numeric representation match the required precision.", "Use decimal bounds and values close to a rounding boundary.", "float_precision"),
    _item("dijkstra_negative", "graph", "dijkstra negative edge weight shortest path invalid", "Dijkstra with a negative edge", "Dijkstra's finalization invariant is invalid when an edge can reduce a settled distance.", "All edge weights are non-negative, or a suitable alternative is used.", "Include a negative edge that improves a node after it is popped.", "negative"),
    _item("boundary_value_missed", "binary_search", "lower bound exact boundary equality first element", "Exact boundary is missed", "A strict comparison is used where an inclusive boundary is required.", "Equality belongs to the correct side of the partition.", "Query the first and last values exactly, then just below and above.", "min_size"),
    _item("empty_sequence_assumed_nonempty", "implementation", "empty array zero items empty input", "Empty sequence assumption", "The solution indexes the first item even though the valid input may be empty.", "Every indexed access is guarded or the constraints guarantee non-emptiness.", "Use the smallest allowed collection size.", "min_size"),
    _item("single_element_array", "implementation", "single element array n equals one edge case", "Singleton array edge case", "An initialization or loop update only works when at least two elements exist.", "The base case for one element is handled explicitly.", "Generate a one-element input at both numeric bounds.", "min_size"),
    _item("already_sorted", "sorting", "already sorted ascending order input", "Already-sorted input", "An algorithm relies on swaps or progress that does not occur on sorted data.", "The sorted case is a valid ordinary input, not a special failure state.", "Generate a monotonically increasing sequence.", "sorted_ascending"),
    _item("reverse_sorted", "sorting", "reverse sorted descending worst case input", "Reverse-sorted input", "A hidden ordering assumption or quadratic path is exposed by descending data.", "Input order is arbitrary and performance remains within limits.", "Generate a monotonically decreasing sequence.", "sorted_descending"),
    _item("unstable_duplicate_order", "sorting", "stable sort equal keys ordering duplicates", "Equal-key order is unstable", "The solution assumes equal-key elements retain their original order when the task requires stability.", "Equal keys preserve required associated data ordering.", "Use repeated keys with distinct positions or companion values.", "all_equal"),
    _item("zero_handling", "math", "zero values division empty sum product", "Zero value handling", "A special case incorrectly treats zero as absent, invalid, or an identity in the wrong operation.", "Zero follows the operation's identity and boundary semantics.", "Include zero among minimum-size and repeated-value cases.", "zeros"),
    _item("integer_division", "math", "integer division truncation floor ceil rounding", "Integer division rounding", "Integer truncation is mistaken for mathematical floor or exact division.", "The required rounding direction is explicit for positive and negative inputs.", "Use non-divisible values and a negative numerator if allowed.", "negative"),
    _item("modulo_overflow", "math", "modular multiplication overflow modulus", "Overflow before modulo", "Multiplication overflows before the modulo operation can reduce the result.", "Intermediate multiplication is widened or computed safely modulo m.", "Multiply large values before reducing.", "all_max"),
    _item("two_pointer_duplicate", "sorting", "two pointers duplicates equal sorted array", "Two-pointer duplicate skip error", "Pointer advancement skips valid pairs or repeats a pair when equal values occur.", "Both pointers make progress without losing valid equal-value combinations.", "Use a duplicate-heavy sorted list with a target at the boundary.", "all_equal"),
    _item("prefix_sum_index", "implementation", "prefix sum indexing range query off by one", "Prefix-sum indexing mismatch", "Inclusive and half-open interval conventions are mixed in prefix-sum queries.", "The prefix array definition and query endpoints use one consistent convention.", "Use a singleton range and ranges touching both ends.", "min_size"),
    _item("binary_search_unsorted", "binary_search", "binary search sorted precondition unsorted", "Sortedness precondition is violated", "Binary search is used on data that is not sorted or the sort is not applied.", "The searched sequence is ordered under the same comparator.", "Use an unsorted arrangement when the input contract permits it.", "alternating_extremes"),
    _item("dp_greedy_confusion", "dp", "dynamic programming optimal substructure greedy state", "Greedy shortcut misses DP state", "A locally plausible choice discards a state needed by an optimal substructure.", "The transition accounts for every state that can affect the optimum.", "Use a small counterexample or author-provided override.", "alternating_extremes"),
    _item("bfs_weighted_graph", "graph", "bfs weighted edges shortest path", "BFS used on weighted edges", "BFS minimizes edge count rather than total weight when edge weights differ.", "All edges have equal cost, or a weighted shortest-path algorithm is used.", "Mix a direct expensive edge with a cheaper multi-edge path.", "alternating_extremes"),
    _item("recursion_depth", "implementation", "recursion stack depth long chain", "Recursion depth exceeded", "A valid deep input exceeds the language's call-stack capacity.", "The maximum input depth is safe or an iterative traversal is used.", "Generate a long chain up to the configured stress cap.", "stress_max"),
    _item("string_case_sensitivity", "strings", "string case sensitive uppercase lowercase", "String case assumption", "The solution compares text with the wrong case-sensitivity or normalization rule.", "The comparison follows the statement's case and normalization semantics.", "Use mixed-case variants when permitted by the alphabet.", "case_variants"),
    _item("off_by_one_loop", "implementation", "loop bounds inclusive exclusive index", "Inclusive loop bound", "A loop includes one element too many or omits the final valid element.", "The loop covers precisely the specified closed or half-open interval.", "Use the smallest range and a range ending at the last element.", "min_size"),
    _item("negative_edge_shortest_path", "graph", "negative weight shortest path bellman ford", "Negative path weight assumption", "A shortest-path method that assumes non-negative weights is used despite allowed negative edges.", "The selected graph algorithm supports the stated weight domain.", "Provide a negative edge or cycle scenario within constraints.", "negative"),
    _item("division_by_zero", "implementation", "zero divisor guard division", "Zero divisor is not guarded", "A valid divisor can be zero but the solution divides without checking.", "The constraints exclude zero or the solution defines the zero case.", "Set a divisor-like variable to zero if allowed.", "zeros"),
    _item("integer_cast_truncation", "implementation", "integer cast truncation precision type conversion", "Premature integer cast", "A value is truncated before the algorithm's required precision is used.", "Conversions occur only after the required calculation is complete.", "Use values with a fractional or boundary result.", "float_precision"),
    _item("string_empty_case", "strings", "empty string length zero", "Empty string edge case", "The implementation assumes at least one character and indexes an empty string.", "Empty strings are excluded or handled safely.", "Use the minimum permitted string length.", "min_size"),
    _item("count_overflow", "math", "frequency count overflow large count", "Frequency counter overflow", "A count stored in a narrow type overflows on large valid inputs.", "Counters represent the maximum possible frequency or total.", "Use maximum repeated length with identical values.", "stress_max"),
]


def seed_misconceptions() -> list[dict[str, Any]]:
    """Return a defensive copy of the bundled misconception records."""
    return deepcopy(SEED_MISCONCEPTIONS)
