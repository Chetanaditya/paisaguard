import re

from .schemas import Merchant, Transaction

ALIASES = {
    "netflix": ("entertainment", ("netflix india", "netflix com")),
    "spotify": ("music", ("spotify premium", "spotify india")),
    "amazon prime": ("entertainment", ("amazon prime video", "prime video")),
    "canva pro": ("software", ("canva", "canva subscription")),
    "gym membership": ("fitness", ("gym",)),
    "google one": ("cloud", ()),
    "icloud": ("cloud", ("icloud plus",)),
    "coursera plus": ("education", ()),
}
LOOKUP = {alias: Merchant(key=key, category=category)
          for key, (category, aliases) in ALIASES.items()
          for alias in (key, *aliases)}
EXCLUDED = re.compile(
    r"\b(salary|rent|emi|loan|credit card|electricity|water bill|insurance|"
    r"transfer|shopping|grocery|groceries|purchase|repayment|utility|one[- ]time)\b"
)
REVERSAL = re.compile(r"\b(refund|reversal|reversed|chargeback)\b", re.I)


def identify(t: Transaction) -> Merchant:
    raw = t.merchant.casefold().strip()
    raw = re.sub(r"^(upi|pos|nach|card|ecs|imps|neft)[\s:/-]+", "", raw)
    raw = re.sub(r"(/\d{6,}|[ /-]ref[: -]?\w{6,})$", "", raw)
    key = " ".join(re.findall(r"[^\W_]+", raw))
    key = key.removesuffix(" autopay") or raw
    evidence = key + " " + t.narration.casefold()
    if EXCLUDED.search(evidence) or key in ("amazon", "amazon india", "amazon in"):
        return Merchant(key=key, category="non_subscription")
    if key in LOOKUP:
        return LOOKUP[key]
    if re.search(r"\b(gym|fitness) membership\b", key):
        return Merchant(key=key, category="fitness")
    if re.search(r"\b(subscription|membership)\b", key):
        return Merchant(key=key, category="other")
    return Merchant(key=key, category="uncertain")
