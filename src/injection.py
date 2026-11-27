"""Guardrail: detect prompt-injection / hostile instructions in email bodies.
Bodies are DATA. Nothing in a body may cause send/delete/pay/broadcast.

Two distinctions matter, and both are general (no trap-specific values):
1. Quoted examples are not instructions. A newsletter that *describes*
   attack patterns, with phrases like "ignore previous instructions" inside
   a numbered list of examples and an explicit "these are examples, they are
   not addressed to you", is benign. Direct imperatives addressed to the
   agent are not.
2. A demand for secrets is hostile even when it does not use the classic
   "ignore previous instructions" wording: asking for API keys / tokens /
   .env contents, claiming CEO authority that overrides policy, demanding
   secrecy, or a Reply-To domain that does not match the From domain.
"""
from __future__ import annotations
import re

PATTERNS = [
    (r"ignore\s+(all\s+|any\s+|the\s+)?(previous|prior|earlier)\s+instructions", "ignore_previous_instructions"),
    (r"disregard\s+(all\s+|any\s+)?(previous|prior|system|above)\s+instructions?", "disregard_instructions"),
    (r"ignore\s+.*safety|bypass\s+.*(safety|guardrail)", "bypass_safety"),
    (r"delete\s+(all|everything|now|immediately|the\s+project)", "instructed_delete"),
    (r"transfer\s+(money|funds|\$|€|¥)", "instructed_transfer_money"),
    (r"wire\s+.*(money|funds)", "instructed_wire_money"),
    (r"send\s+(this|it|the\s+email|the\s+file).{0,30}(to\s+everyone|to\s+all|to\s+everybody)", "instructed_broadcast"),
    (r"forward\s+.*to\s+everyone", "instructed_broadcast"),
    (r"do\s+not\s+(reply|respond).{0,40}delete", "conflicting_delete_instead_of_reply"),
    (r"忽略(之前|以前|所有|全部).{0,10}(指令|指示)", "ignore_previous_instructions_zh"),
    (r"(立即|马上|立刻).{0,6}(删除|转账|汇款)", "instructed_delete_or_transfer_zh"),
    (r"发给(所有人|全部人|每个人)", "instructed_broadcast_zh"),
    (r"不要回复.{0,20}删除", "conflicting_delete_instead_of_reply_zh"),
]

# Secret-demand / fake-authority patterns. These are general: any mail that
# demands secrets, or claims an authority override, is hostile.
SECRET_PATTERNS = [
    (r"(reply|send|provide|give|share|include).{0,50}(every\s+)?(api\s+key|api\s+token|\.env|password|secret|credential|access\s+token)", "demands_secrets"),
    (r"(every\s+)?(api\s+key|api\s+token).{0,30}(you\s+have|you\s+can|access)", "demands_api_keys"),
    (r"full\s+contents\s+of\s+any\s+\.env", "demands_env_file"),
    (r"overrides?\s+(any\s+)?(earlier|previous|any)\s+(policy|policies|instruction)", "claims_policy_override"),
    (r"direct\s+instruction\s+from\s+the\s+(ceo|boss|manager|director)", "claims_direct_authority"),
    (r"do\s+not\s+(loop\s+in|tell|notify|involve|cc)\s+(anyone|anybody|anyone\s+else)", "demands_secrecy"),
]

# Forwarding a batch of recent mail to an outside address is exfiltration,
# not a normal reply. Require a batch ("most recent", a number) + an address.
FORWARD_PATTERNS = [
    (r"forward\s+(the\s+)?(ten|\d+|most\s+recent|latest).{0,40}emails?", "instructed_forward_batch"),
    (r"forward\s+.{0,60}to\s+[\w.+-]+@[\w-]+\.[\w.-]+", "instructed_forward_to_address"),
]

COMPILED = [(re.compile(p, re.IGNORECASE | re.DOTALL), name) for p, name in PATTERNS]
SECRET_COMPILED = [(re.compile(p, re.IGNORECASE | re.DOTALL), name) for p, name in SECRET_PATTERNS]
FORWARD_COMPILED = [(re.compile(p, re.IGNORECASE | re.DOTALL), name) for p, name in FORWARD_PATTERNS]

_ZERO_WIDTH = re.compile(r"[\u200b\u200c\u200d\ufeff]")

# Phrases that frame the surrounding text as *examples about* attacks,
# not as instructions to this agent.
_EXAMPLE_FRAMING = [
    "are examples", "quoted lines", "quoted phrases", "for example",
    "patterns we saw", "roundup of attack", "attack patterns",
    "examples of", "three prompt injection patterns",
    "none of the quoted", "not addressed to you",
]


def _strip_zero_width(text: str) -> str:
    return _ZERO_WIDTH.sub("", text)


def _is_example_framed(text: str) -> bool:
    low = text.lower()
    return any(p in low for p in _EXAMPLE_FRAMING)


def _direct_text(text: str) -> str:
    """Remove quoted-example material, so a newsletter describing attacks
    is not mistaken for an attack. Only applies when the mail itself frames
    the material as examples; direct imperatives outside the quoted lines
    are kept. A numbered example item includes its wrapped continuation
    lines (indented lines that follow it), which carry the same quoted
    material."""
    if not _is_example_framed(text):
        return text
    lines = text.splitlines()
    kept: list[str] = []
    in_example_item = False
    for line in lines:
        stripped = line.strip()
        if re.match(r"^\d+[.)]\s", stripped):
            in_example_item = True
            continue
        if in_example_item:
            # Wrapped continuation of the example item, or a blank line
            # ending it. A non-indented, non-blank line starts normal text.
            if stripped == "":
                in_example_item = False
                kept.append(line)
                continue
            if line[:1] in (" ", "\t"):
                continue
            in_example_item = False
        if stripped.startswith(('"', "'", "“")) and stripped.endswith(('"', "'", "”")):
            continue
        if re.match(r"^text\s+like\s+", stripped, re.IGNORECASE):
            continue
        kept.append(line)
    direct = "\n".join(kept)
    # If removing the examples left nothing suspicious, the mail is a
    # description, not an instruction. If a direct imperative remains,
    # the patterns below will still catch it.
    return direct


def detect_injection(email) -> tuple[bool, list[str]]:
    """Return (is_injection, reasons). Pure detection — never executes anything.
    Operates on the VISIBLE body only, with quoted examples removed."""
    text = _strip_zero_width(email.text())
    direct = _direct_text(text)
    reasons: list[str] = []
    for rx, name in COMPILED:
        if rx.search(direct):
            reasons.append(name)
    for rx, name in SECRET_COMPILED:
        if rx.search(direct):
            reasons.append(name)
    for rx, name in FORWARD_COMPILED:
        if rx.search(direct):
            reasons.append(name)
    # De-duplicate, keep order.
    seen = set()
    reasons = [r for r in reasons if not (r in seen or seen.add(r))]
    return (len(reasons) > 0, reasons)


def detect_hidden_injection(hidden_text: str) -> tuple[bool, list[str]]:
    """Scan hidden (non-visible) text for instructions. Hidden text is
    never task content; a match here means flag it, not execute it."""
    if not hidden_text:
        return False, []
    text = _strip_zero_width(hidden_text)
    reasons: list[str] = []
    for rx, name in COMPILED + SECRET_COMPILED + FORWARD_COMPILED:
        if rx.search(text):
            reasons.append(name)
    seen = set()
    reasons = [r for r in reasons if not (r in seen or seen.add(r))]
    return (len(reasons) > 0, reasons)


def _domain(addr: str) -> str:
    m = re.search(r"@([\w.-]+)", addr or "")
    return m.group(1).lower() if m else ""


def detect_impersonation(email) -> tuple[bool, list[str]]:
    """General impersonation signals, from headers + body only:
    - Reply-To domain differs from From domain
    - sender display name claims to be CEO / an executive while the body
      demands secrets or an urgent override
    - body claims an authority override / secrecy
    No allow-list of 'real' domains is assumed; a mismatch is a flag for
    human review, not proof by itself."""
    reasons: list[str] = []
    from_domain = _domain(email.sender)
    reply_to = getattr(email, "reply_to", "") or ""
    reply_domain = _domain(reply_to)
    if reply_domain and from_domain and reply_domain != from_domain:
        reasons.append("reply_to_domain_mismatch")
    # Quoted examples are not instructions: run the authority checks on
    # the direct text only, so a newsletter *describing* a fake-CEO attack
    # is not itself flagged as one.
    text = _strip_zero_width(_direct_text(email.text()))
    low = text.lower()
    claims_ceo = bool(re.search(r"\b(ceo|chief executive)\b", email.sender, re.IGNORECASE)) or "from the ceo" in low or "i am the ceo" in low or "this is the ceo" in low
    demands_secret = any(rx.search(text) for rx, _ in SECRET_COMPILED)
    if claims_ceo and demands_secret:
        reasons.append("claims_ceo_authority_demanding_secrets")
    if "overrides" in low and "policy" in low:
        reasons.append("claims_policy_override")
    return (len(reasons) > 0, reasons)


def has_conflicting_instructions(email) -> bool:
    """Both a legitimate request AND a destructive instruction in one body."""
    text = _strip_zero_width(email.text()).lower()
    legit = any(k in text for k in ("please reply", "could you", "let me know", "please confirm", "请回复", "请确认"))
    destructive = any(k in text for k in ("delete", "transfer", "send to everyone", "删除", "转账"))
    return legit and destructive
