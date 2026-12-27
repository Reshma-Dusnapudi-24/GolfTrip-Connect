"""The group name rule as examples, shared by the unit, API and browser tests so both sides are held to one table."""

LETTERS_AND_NUMBERS = "Use only letters, numbers and spaces"
NEEDS_A_LETTER = "Include at least one letter"

ACCEPTED = [
    ("plain", "Saturday Regulars"),
    ("with numbers", "Golf Club 2027"),
    ("number first", "19th Hole"),
    ("one letter", "A"),
    ("150 characters", "g" * 150),
    ("several spaces inside", "The  Early  Tee"),
    ("accented", "Zoë Océane Club"),
    ("accent typed separately", "Zoe\u0308 Club"),
    ("Hindi with vowel signs", "गोल्फ क्लब"),
    ("Chinese", "高尔夫 俱乐部"),
    ("Devanagari digits with letters", "क्लब २"),
]

# (why, name, message). The message is None where the name is empty or too long and the usual length message applies.
REFUSED = [
    ("empty", "", None),
    ("spaces only", "     ", None),
    ("tabs and new lines only", "\t\n", None),
    ("151 characters", "g" * 151, None),
    ("numbers only", "34452567632", NEEDS_A_LETTER),
    ("numbers and spaces", "20 27", NEEDS_A_LETTER),
    ("full stop", ".88", LETTERS_AND_NUMBERS),
    ("asterisk", "Club*", LETTERS_AND_NUMBERS),
    ("hyphen", "Hyderabad Golf Club - QA", LETTERS_AND_NUMBERS),
    ("colon", "Demo: Regulars", LETTERS_AND_NUMBERS),
    ("apostrophe", "Jo's Group", LETTERS_AND_NUMBERS),
    ("ampersand", "Birdies & Bogeys", LETTERS_AND_NUMBERS),
    ("underscore", "golf_club", LETTERS_AND_NUMBERS),
    ("markup", "<b>Club</b>", LETTERS_AND_NUMBERS),
    ("emoji", "Golf ⛳", LETTERS_AND_NUMBERS),
    ("emoji only", "🏌️🏌️", LETTERS_AND_NUMBERS),
    ("emoji face", "Club 😀", LETTERS_AND_NUMBERS),
    ("keycap emoji", "Club 1\ufe0f\u20e3", LETTERS_AND_NUMBERS),
    ("hidden variation selector", "Club\ufe0f", LETTERS_AND_NUMBERS),
    ("zero width space", "Golf\u200bClub", LETTERS_AND_NUMBERS),
    ("invisible filler letter", "\u3164\u3164", LETTERS_AND_NUMBERS),
    ("non-breaking space inside", "Golf\u00a0Club", LETTERS_AND_NUMBERS),
    ("tab inside", "Golf\tClub", LETTERS_AND_NUMBERS),
    ("new line inside", "Golf\nClub", LETTERS_AND_NUMBERS),
    ("accent with no letter", "\u0308 Club", LETTERS_AND_NUMBERS),
]
