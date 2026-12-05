import os

RETAIN_EARLIER = "retain_earlier"
RESOLVE_PAIR = "resolve_pair"
POLICIES = (RETAIN_EARLIER, RESOLVE_PAIR)
POLICY_ENV = "QINGXI_CORRECTION_POLICY"


def current_policy() -> str:
    """The service announces one correction policy; it is uniform per run."""
    chosen = os.environ.get(POLICY_ENV, RETAIN_EARLIER)
    if chosen not in POLICIES:
        raise RuntimeError(f"Unknown correction policy: {chosen!r}")
    return chosen
