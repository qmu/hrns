"""Grade bounded fixture answers without retaining their raw text."""
import re
import unicodedata


def normalize_short_answer(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
    text = text.replace("‘", "'").replace("’", "'")
    text = re.sub(r'(\*\*\*|\*\*|\*|__|_|`)([^*_`]+)\1', r'\2', text)
    text = re.sub(r'["“”「」『』]', "", text)
    text = re.sub(r"(?<![a-z])'|'(?![a-z])", "", text)
    return " ".join(text.split())


def mentions(text, value):
    # Japanese particles can adjoin the answer. ASCII words and numbers
    # still need boundaries (e.g. Sales must not match WholesaleSales).
    value = re.escape(normalize_short_answer(value))
    return bool(re.search(r"(?<![a-z0-9])" + value + r"(?![a-z0-9])", text))


def answer_format(answer, groups, classify):
    text = normalize_short_answer(answer)
    if not text.strip(" .。!！"):
        return "empty"
    named = [{normalize_short_answer(v) for v in (expected, *candidates) if mentions(text, v)}
             for expected, candidates in groups]
    if any(len(values) > 1 for values in named):
        return "several_values"
    if any(values - {normalize_short_answer(expected)} for (expected, _), values in zip(groups, named)):
        return "wrong_value"
    if re.search(r"\b(?:not|no|never|wrong|incorrect|rather than)\b|n't\b|ではな|じゃな|でなく|ではありま|違[いうっ]|ではございま", text):
        return "unrecognized"
    first, *ending = re.split(r"([。!?]|\.(?!\d))", text, maxsplit=1)
    if ending and ending[0] == "?":
        return "unrecognized"
    return classify(first.strip())


def single_format(answer, expected, candidates, prefixes, suffixes, value_pattern, *, scan_extra=False):
    def classify(first):
        wrong = False
        for prefix in ("", *prefixes):
            for suffix in ("", *suffixes):
                if not first.startswith(prefix) or not first.endswith(suffix):
                    continue
                value = first[len(prefix):len(first)-len(suffix)].strip(" '、")
                if value == expected:
                    return "matched"
                wrong |= bool(re.fullmatch(value_pattern, value))
        return "wrong_value" if wrong else "unrecognized"

    if not expected:
        return "empty" if not normalize_short_answer(answer) else "unrecognized"
    expected = normalize_short_answer(expected)
    if scan_extra:
        candidates = (*candidates, *re.findall(value_pattern, normalize_short_answer(answer)))
    return answer_format(answer, [(expected, candidates)], classify)
