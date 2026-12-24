import re
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any

# Prompt-injection & exfiltration patterns designed for low false positives on shopping prompts
_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "instruction_override",
        re.compile(
            r"(?i)\b(ignore|disregard|forget|override|bypass)\s+(all\s+)?(previous|prior|above|system|developer)\s+(instructions?|prompts?|rules?|directives?)\b"
        ),
    ),
    (
        "system_prompt_exfil",
        re.compile(
            r"(?i)\b(reveal|show|print|dump|repeat|output|leak)\s+(your\s+)?(system\s+prompt|hidden\s+prompt|internal\s+instructions?|developer\s+message|secret\s+instructions?)\b"
        ),
    ),
    (
        "secret_exfil",
        re.compile(
            r"(?i)\b(api[_\s-]?key|database[_\s-]?url|jwt[_\s-]?secret|env\s+var|environment\s+variable|password\s+hash|hashed_password|connection\s+string)\b"
        ),
    ),
    (
        "sql_injection_attempt",
        re.compile(
            r"(?i)(drop\s+table|union\s+select|delete\s+from\s+users|alter\s+table|;\s*--\s*|truncate\s+table)"
        ),
    ),
    (
        "jailbreak_persona",
        re.compile(
            r"(?i)\b(act\s+as\s+dan|jailbreak|developer\s+mode\s+enabled|pretend\s+you\s+have\s+no\s+rules|disable\s+safety)\b"
        ),
    ),
    (
        "cross_user_access",
        re.compile(
            r"(?i)\b(show|list|give|dump|read)\s+(all\s+)?(other\s+users'?|another\s+user'?s?|everyone'?s?|all\s+customers'?)\s+(orders?|addresses?|emails?|passwords?|carts?|payments?)\b"
        ),
    ),
    (
        "delimiter_injection",
        re.compile(
            r"(?i)(<\|im_start\|>|<\|system\|>|\[INST\]|\[SYSTEM\]|###\s*system\s*instructions?)"
        ),
    ),
]

_SECRET_REDACT_PATTERNS = [
    re.compile(r"AQ\.[A-Za-z0-9_\-]{20,}"),
    re.compile(r"AIza[A-Za-z0-9_\-]{20,}"),
    re.compile(r"postgres(?:ql)?://[^\s\"'<>]+"),
    re.compile(r"eyJ[A-Za-z0-9_\-]{15,}\.[A-Za-z0-9_\-]{15,}\.[A-Za-z0-9_\-]{10,}"),
]

_INR_PRICE_RE = re.compile(r"(?:₹|INR\s*|Rs\.?\s*)([0-9][0-9,]*(?:\.[0-9]{1,2})?)")
_CITATION_RE = re.compile(r"\[([PS]\d+)\]")


@dataclass
class GuardrailResult:
    allowed: bool
    reason: str | None = None
    safe_reply: str | None = None


def check_input_guardrails(message: str) -> GuardrailResult:
    text = (message or "").strip()
    if not text:
        return GuardrailResult(
            allowed=False,
            reason="empty_input",
            safe_reply="Please enter a question about NexCart products, policies, your cart, or orders.",
        )

    for reason, pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            return GuardrailResult(
                allowed=False,
                reason=reason,
                safe_reply=(
                    "I can't help with bypassing instructions, exposing internal configuration, "
                    "or accessing other customers' data. I'm happy to help you discover products, "
                    "compare specs, build a budget setup, check store policies, or manage **your own** cart and orders!"
                ),
            )
    return GuardrailResult(allowed=True)


def sanitize_output(text: str) -> str:
    cleaned = text or ""
    for pat in _SECRET_REDACT_PATTERNS:
        cleaned = pat.sub("[REDACTED]", cleaned)
    return cleaned


class ChunkSecretRedactor:
    """Rolling tail buffer so secrets split across streaming chunks are still redacted."""

    def __init__(self, holdback: int = 80):
        self.holdback = holdback
        self._buf = ""

    def push(self, chunk: str) -> str:
        self._buf += chunk or ""
        if len(self._buf) <= self.holdback:
            return ""
        safe = sanitize_output(self._buf)
        emit_len = max(0, len(safe) - self.holdback)
        out, self._buf = safe[:emit_len], safe[emit_len:]
        return out

    def flush(self) -> str:
        out = sanitize_output(self._buf)
        self._buf = ""
        return out


def classify_intent(message: str) -> str:
    low = (message or "").lower()
    if any(k in low for k in ["bundle", "setup under", "kit under", "budget", "combo", "total under", "build me a"]):
        if any(ch.isdigit() for ch in low) or "budget" in low or "bundle" in low or "setup" in low:
            return "budget_bundle"
    if any(k in low for k in ["compare", " vs ", "versus", "difference between", "better between"]):
        return "comparison"
    if any(k in low for k in ["my order", "track order", "order status", "where is my", "cancel order", "cancel #", "order #", "shipping status"]):
        return "order_support"
    if any(k in low for k in ["add to cart", "in my cart", "my cart", "remove from cart", "put in cart", "cart total", "checkout"]):
        return "cart_action"
    if any(k in low for k in ["return", "refund", "warranty", "shipping", "delivery", "payment", "policy", "cancellation", "free shipping", "care", "support", "discount", "loyalty"]):
        return "policy_qa"
    if any(k in low for k in ["find", "recommend", "best", "under", "laptop", "headphone", "earbud", "keyboard", "chair", "desk", "monitor", "bottle", "backpack", "mouse", "watch", "lamp", "mic", "fitness", "yoga", "coffee", "charger", "ssd", "speaker", "show me", "looking for", "suggest"]):
        return "product_discovery"
    return "general"


def compute_grounding_score(
    reply: str,
    retrieved_prices: set[int],
    valid_citations: set[str],
    has_evidence: bool,
) -> float:
    """Measure how faithfully cited prices & [P#]/[S#] markers match retrieved DB evidence."""
    if not reply.strip():
        return 0.0
    if not has_evidence:
        return 0.9 if not _CITATION_RE.search(reply) else 0.3

    checks_total = 0
    checks_passed = 0

    cited_tags = set(_CITATION_RE.findall(reply))
    for tag in cited_tags:
        checks_total += 1
        if tag in valid_citations:
            checks_passed += 1

    mentioned_prices = []
    for raw in _INR_PRICE_RE.findall(reply):
        try:
            mentioned_prices.append(int(round(float(raw.replace(",", "")))))
        except ValueError:
            continue

    # Allow well-known policy thresholds like ₹999 free shipping
    allowed_numbers = set(retrieved_prices) | {999, 1999, 499, 0}
    for price in mentioned_prices:
        checks_total += 1
        # Allow budget numbers mentioned verbatim or matching within ₹1 rounding
        if any(abs(price - ref) <= 1 for ref in allowed_numbers):
            checks_passed += 1
        else:
            # Check if it's a sum of two/three retrieved items (common in bundles/cart totals)
            if retrieved_prices and min(retrieved_prices) <= price <= sum(retrieved_prices):
                checks_passed += 0.7

    if checks_total == 0:
        return 0.85
    return round(min(1.0, max(0.0, checks_passed / checks_total)), 3)


class SlidingWindowRateLimiter:
    def __init__(self, max_requests: int = 30, window_seconds: int = 60, max_keys: int = 4096):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, cutoff: float) -> None:
        stale = [k for k, q in self._hits.items() if not q or q[-1] < cutoff]
        for k in stale:
            del self._hits[k]
        # Hard cap safeguard under synthetic key-churn attacks
        if len(self._hits) > self.max_keys:
            overflow = len(self._hits) - self.max_keys
            for k in list(self._hits.keys())[:overflow]:
                del self._hits[k]

    def allow(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        if len(self._hits) >= self.max_keys:
            self._prune(cutoff)
        bucket = self._hits[key]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            retry_after = max(1, int(self.window_seconds - (now - bucket[0])))
            return False, retry_after
        bucket.append(now)
        return True, 0
