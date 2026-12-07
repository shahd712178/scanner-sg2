"""
Scanner - SG2 - Compilation (Univ. Guelma 2026/2027)

Tokens (SG2):
  L-Identifier : letters/digits, starts with a letter AND ends with a letter
  C-Identifier : letters/digits, starts with a digit AND ends with a digit, contains >= 1 letter
  Constant     : digits only
  Keywords     : for begin end program do variable constant real integer boolean char and or not
  Special char : + - * / < > = ( ) ; . , '

The automaton uses the state numbers of the Figma board ("DFS automaton"):
  q0            start
  q1 .. q57     letters of the keyword chains (every prefix is also an L-Identifier)
  q76 .. q82    extra chain for "constant" (c-o-n-s-t-a-n-t)
  q58           Constant                                  (final)
  q59           digit ... letter                          (NOT final -> error)
  q60           L-Identifier                              (final)
  q61           letter ... digit                          (NOT final -> error)
  q62           C-Identifier                              (final)
  q63 .. q75    special characters                        (final)

Usage:  python scanner.py program.txt
Output: <program>_tokens.txt  (always)  and  <program>_errors.txt  (only if errors)
"""
import sys
import os

# ----------------------------------------------------------------------------
# 1. Automaton
# ----------------------------------------------------------------------------

# keyword chains: (state, letter) -> next state
CHAIN = {
    # for
    (0, "f"): 1, (1, "o"): 2, (2, "r"): 3,
    # begin / boolean
    (0, "b"): 4, (4, "e"): 5, (5, "g"): 6, (6, "i"): 7, (7, "n"): 8,
    (4, "o"): 40, (40, "o"): 41, (41, "l"): 42, (42, "e"): 43, (43, "a"): 44, (44, "n"): 45,
    # end
    (0, "e"): 9, (9, "n"): 10, (10, "d"): 11,
    # program
    (0, "p"): 12, (12, "r"): 13, (13, "o"): 14, (14, "g"): 15, (15, "r"): 16,
    (16, "a"): 17, (17, "m"): 18,
    # do
    (0, "d"): 19, (19, "o"): 20,
    # variable
    (0, "v"): 21, (21, "a"): 22, (22, "r"): 23, (23, "i"): 24, (24, "a"): 25,
    (25, "b"): 26, (26, "l"): 27, (27, "e"): 28,
    # real
    (0, "r"): 29, (29, "e"): 30, (30, "a"): 31, (31, "l"): 32,
    # integer
    (0, "i"): 33, (33, "n"): 34, (34, "t"): 35, (35, "e"): 36, (36, "g"): 37,
    (37, "e"): 38, (38, "r"): 39,
    # char / constant
    (0, "c"): 46, (46, "h"): 47, (47, "a"): 48, (48, "r"): 49,
    (46, "o"): 76, (76, "n"): 77, (77, "s"): 78, (78, "t"): 79, (79, "a"): 80,
    (80, "n"): 81, (81, "t"): 82,
    # and
    (0, "a"): 50, (50, "n"): 51, (51, "d"): 52,
    # or
    (0, "o"): 53, (53, "r"): 54,
    # not
    (0, "n"): 55, (55, "o"): 56, (56, "t"): 57,
}

# final states that are complete keywords
KEYWORD_STATES = {
    3: "for", 8: "begin", 11: "end", 18: "program", 20: "do", 28: "variable",
    32: "real", 39: "integer", 45: "boolean", 49: "char", 52: "and", 54: "or",
    57: "not", 82: "constant",
}

# special characters -> final states q63..q75
SPECIAL = {
    "+": 63, "-": 64, "*": 65, "/": 66, "<": 67, ">": 68, "=": 69,
    "(": 70, ")": 71, ";": 72, ".": 73, ",": 74, "'": 75,
}

# states that are a keyword prefix (they are also L-Identifiers)
PREFIX_STATES = set(range(1, 58)) | set(range(76, 83))

# states that are not final: the lexeme read so far is not a valid token
ERROR_STATES = {
    59: "invalid identifier: it starts with a digit and ends with a letter",
    61: "invalid identifier: it starts with a letter and ends with a digit",
}


def is_letter(c):
    return c.isascii() and c.isalpha()


def is_digit(c):
    return c.isascii() and c.isdigit()


def transition(state, c):
    """Return the next state, or False if there is no transition."""
    low = c.lower()                      # keywords are case-insensitive

    if state == 0:
        if (0, low) in CHAIN:
            return CHAIN[(0, low)]
        if is_letter(c):
            return 60                    # L-Identifier
        if is_digit(c):
            return 58                    # Constant
        if c in SPECIAL:
            return SPECIAL[c]

    elif state in PREFIX_STATES:         # inside a keyword chain
        if (state, low) in CHAIN:
            return CHAIN[(state, low)]
        if is_letter(c):
            return 60                    # not the keyword -> L-Identifier
        if is_digit(c):
            return 61                    # letter ... digit

    elif state == 58:                    # digits only
        if is_digit(c):
            return 58
        if is_letter(c):
            return 59

    elif state == 59:                    # digit ... letter
        if is_letter(c):
            return 59
        if is_digit(c):
            return 62

    elif state == 60:                    # L-Identifier
        if is_letter(c):
            return 60
        if is_digit(c):
            return 61

    elif state == 61:                    # letter ... digit
        if is_digit(c):
            return 61
        if is_letter(c):
            return 60

    elif state == 62:                    # C-Identifier
        if is_digit(c):
            return 62
        if is_letter(c):
            return 59

    return False                         # q63..q75 have no outgoing transition


def token_type(state):
    if state in KEYWORD_STATES:
        return "keyword"
    if state in PREFIX_STATES or state == 60:
        return "L-Identifier"
    if state == 58:
        return "Constant"
    if state == 62:
        return "C-Identifier"
    if 63 <= state <= 75:
        return "Special character"
    return None


# ----------------------------------------------------------------------------
# 2. Scanner
# ----------------------------------------------------------------------------

def scan(text):
    """Return (tokens, errors). tokens: (line, lexeme, type); errors: (line, col, lexeme, message)."""
    tokens, errors = [], []
    line, line_start, i = 1, 0, 0

    while i < len(text):
        c = text[i]
        if c == "\n":
            line += 1
            i += 1
            line_start = i
            continue
        if c in " \t\r":
            i += 1
            continue

        # longest match: follow the automaton as far as possible
        start, state = i, 0
        while i < len(text) and transition(state, text[i]) is not False:
            state = transition(state, text[i])
            i += 1
        lexeme = text[start:i]
        col = start - line_start + 1

        if lexeme == "":                                   # no transition from q0
            errors.append((line, col, c, "unknown token"))
            i += 1
        elif state in ERROR_STATES:
            errors.append((line, col, lexeme, ERROR_STATES[state]))
        else:
            tokens.append((line, lexeme, token_type(state)))

    return tokens, errors


# ----------------------------------------------------------------------------
# 3. Main
# ----------------------------------------------------------------------------

def main():
    if len(sys.argv) < 2:
        print("Usage: python scanner.py program.txt")
        sys.exit(1)

    path = sys.argv[1]
    with open(path, encoding="utf-8") as f:
        text = f.read()

    base = os.path.splitext(path)[0]
    tokens, errors = scan(text)

    with open(base + "_tokens.txt", "w", encoding="utf-8") as f:
        f.write(f"{'LINE':<6}{'TOKEN':<14}TYPE\n")
        for line, lexeme, ttype in tokens:
            f.write(f"{line:<6}{lexeme:<14}{ttype}\n")

    if errors:
        with open(base + "_errors.txt", "w", encoding="utf-8") as f:
            for line, col, lexeme, msg in errors:
                f.write(f"line {line}, column {col} : {lexeme} : {msg}\n")
        for line, col, lexeme, msg in errors:
            print(f"The scanner found an error on line {line} (column {col}) : {lexeme} : {msg}")
        print(f"{len(errors)} lexical error(s). See {os.path.basename(base)}_errors.txt")
    else:
        print("Everything is correct: no lexical error.")
        print(f"{len(tokens)} tokens written to {os.path.basename(base)}_tokens.txt")


if __name__ == "__main__":
    main()
