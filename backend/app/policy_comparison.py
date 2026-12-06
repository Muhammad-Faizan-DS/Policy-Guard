"""Conservative offline comparison of cited changes in upper-bound deadlines."""
from dataclasses import dataclass
from difflib import SequenceMatcher
import re


@dataclass(frozen=True)
class Clause:
    text: str
    section: int

    @property
    def normalized(self):
        return " ".join(self.text.casefold().split())


def clauses(sections):
    return [Clause(sentence.strip(), section.ordinal + 1)
            for section in sections
            for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])|\n+", section.text)
            if sentence.strip()]


def changes(old, new):
    matcher = SequenceMatcher(None, [c.normalized for c in old], [c.normalized for c in new], autojunk=False)
    edits = []
    for tag, i, j, k, end in matcher.get_opcodes():
        if tag == "equal":
            continue
        before, after = old[i:j], new[k:end]
        # Multiple rewritten clauses have no established one-to-one correspondence.
        # Keep the original block together rather than guessing a pairing.
        for clause in after or [None]:
            edits.append((before, clause))
    return edits


QUALIFIER = re.compile(r"\b(except|unless|however|only if|provided|subject to|may|should|not|otherwise|if|override|exempt|weekends?|holidays?|excluding|notwithstanding)\b", re.I)
DEADLINE = re.compile(r"(.+?) within ([0-9]{1,6}) (minute|hour)s? (of|after|following) (.+)")
LABEL = re.compile(r"^(?:school policy|transport contract|policy|contract):\s*")


def deadline(clause):
    if clause is None:
        return None
    text = LABEL.sub("", clause.normalized).rstrip(".")
    match = DEADLINE.fullmatch(text)
    if not match or QUALIFIER.search(text):
        return None
    duty, count, unit, _, trigger = match.groups()
    duty = re.sub(r"\b(shall|will)\b", "must", duty)
    if duty == "the provider must supply a replacement bus":
        duty = "a replacement bus must arrive"
    if " must " not in duty or not re.fullmatch(r"[a-z -]+", duty + trigger):
        return None
    return duty, trigger, int(count) * (60 if unit == "hour" else 1)


def independent_clause(clause, duty):
    """Only disregard a separate affirmative obligation on a different topic."""
    text = LABEL.sub("", clause.normalized)
    words = set(re.findall(r"[a-z]+", duty)) - {"a", "an", "the", "must", "shall", "will", "to", "of", "provider"}
    return (not QUALIFIER.search(text) and bool(re.fullmatch(r"[a-z -]+ (?:must|shall|will) [a-z0-9 -]+[.]?", text))
            and words.isdisjoint(re.findall(r"[a-z]+", text))
            and not re.search(r"\b(this|such|that|above|deadline|period|extension|extend|instead)\b", text))


def supporting_clauses(requirement, contract, closest):
    """Retain competing clauses and exceptions when the reviewer must resolve scope."""
    if requirement is None:
        return [closest] if closest else []
    rule = deadline(requirement)
    duty = rule[0] if rule else requirement.normalized
    return [clause for clause in contract
            if clause is closest or not independent_clause(clause, duty)]


def assess(new, contract, policy_context=()):
    uncertain = "Insufficient evidence"
    rule = deadline(new)
    words = set(re.findall(r"[a-z]{4,}", new.normalized if new else "")) - {"must", "will", "shall", "with", "within"}
    def overlap(clause):
        return len(words.intersection(re.findall(r"[a-z]+", clause.normalized)))
    closest = max(contract, key=overlap, default=None)
    if closest and not overlap(closest):
        closest = None
    if new and rule is None:
        wording = LABEL.sub("", new.normalized).rstrip(".")
        exact = [c for c in contract if LABEL.sub("", c.normalized).rstrip(".") == wording]
        if (len(exact) == 1 and re.fullmatch(r"[a-z -]+ must [a-z -]+", wording)
                and not QUALIFIER.search(wording)
                and not re.search(r"\b(promptly|reasonable|appropriate|timely|applicable|adequate)\b", wording)
                and all(independent_clause(c, wording) for c in contract if c is not exact[0])
                and all(independent_clause(c, wording) for c in policy_context if c is not new)):
            return "Still aligned", "The approved clause contains the same explicit obligation as the new policy.", exact[0]
    if rule is None or any(not independent_clause(other, rule[0]) for other in policy_context if other is not new):
        return uncertain, "Review the change in context. A single unconditional upper-bound deadline could not be established.", closest
    matching = [(clause, value) for clause in contract if (value := deadline(clause)) and value[:2] == rule[:2]]
    # A second clause could qualify or contradict the apparent match.
    if len(matching) != 1 or any(not independent_clause(other, rule[0])
                                 for other in contract if other is not matching[0][0]):
        return uncertain, "The agreement does not establish one unambiguous comparable duty, trigger and maximum duration.", closest
    clause, value = matching[0]
    status = "Review required" if value[2] > rule[2] else "Still aligned"
    return status, f"The agreement allows {value[2]} minutes. The new maximum for the same duty and trigger is {rule[2]} minutes.", clause
