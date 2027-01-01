"""Lab 8: speculative decoding. A small model guesses, the large one checks.

Part 1 shows that the answers keep the large model's probabilities.
Part 2 shows why it helps a quiet server and can slow a busy one.
"""
import random

random.seed(1)
WORDS = "ABCD"
LARGE = [0.50, 0.30, 0.15, 0.05]   # how often the large model picks each word
SMALL = [0.35, 0.30, 0.20, 0.15]   # the small model is similar, not equal
GUESSES = 3


def pick(chances):
    return random.choices(range(4), chances)[0]


def one_check():
    """One pass of the large model: returns the 1 to 4 words it produced."""
    out = []
    for _ in range(GUESSES):
        word = pick(SMALL)
        if random.random() < min(1, LARGE[word] / SMALL[word]):
            out.append(word)                       # guess accepted
        else:                                      # rejected: large model corrects it, stop
            out.append(pick([max(0, l - s) for l, s in zip(LARGE, SMALL)]))
            return out
    out.append(pick(LARGE))                        # all accepted: one extra word free
    return out


passes, words = 100_000, []
for _ in range(passes):
    words += one_check()

print("Part 1: does guessing change the answers?\n")
print(f"{'Word':<6}{'Large model':>12}{'With guessing':>15}{'Small model':>13}")
for i, word in enumerate(WORDS):
    print(f"{word:<6}{LARGE[i]:>12.3f}{words.count(i) / len(words):>15.3f}{SMALL[i]:>13.3f}")

accept = sum(min(l, s) for l, s in zip(LARGE, SMALL))
expected = sum(accept ** n for n in range(GUESSES + 1))
print(f"\nGuesses accepted: {accept:.0%}. Words per pass: {len(words) / passes:.2f} (formula: {expected:.2f})")

# A pass takes as long as the slower of two things: reading the weights (fixed)
# or calculating (grows with the number of words checked). Times are invented.
READ_WEIGHTS, PER_WORD, PER_GUESS = 10, 0.1, 0.5   # ms


def pass_time(words_checked):
    return max(READ_WEIGHTS, words_checked * PER_WORD)


print("\nPart 2: speed compared with no guessing (above 1 is faster)\n")
print(f"{'People at once':<16}" + "".join(f"{f'{a:.0%} accepted':>15}" for a in (0.3, 0.6, 0.9)))
for people in (1, 8, 32, 64, 128):
    row = f"{people:<16}"
    for a in (0.3, 0.6, 0.9):
        gained = sum(a ** n for n in range(GUESSES + 1))
        time = pass_time(people * (GUESSES + 1)) + GUESSES * PER_GUESS
        row += f"{gained * pass_time(people) / time:>14.2f}x"
    print(row)
