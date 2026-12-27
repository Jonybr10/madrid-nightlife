#!/usr/bin/env python3
"""Offline source eligibility guard; conservative, not an RFC permission oracle.

Never fetches anything. A positive result is necessary, not sufficient, for a
separately approved public-source request. Deny precedence across applicable
generic/named groups and all matching denies is intentional.
"""
import argparse
import json
import math
import re
from pathlib import Path
from urllib.parse import quote

LIMIT = 100_000
UNRESERVED = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")

def require(condition, reason):
    if not condition:
        raise ValueError(reason)

def canonical(value):
    require(isinstance(value, str) and 0 < len(value) <= 4096, "invalid path length")
    require(not any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value), "unsafe whitespace")
    require(not any(c in value for c in "\\#"), "ambiguous path")
    require(not re.search(r"%(?![0-9a-fA-F]{2})", value), "invalid percent escape")
    encoded = quote(value, safe="/?:@!$&'()*+,;=-._~%[]")
    def replace(m):
        n = int(m.group(1), 16)
        c = chr(n)
        require(n >= 32 and n != 127, "encoded control")
        return c if c in UNRESERVED else "%" + m.group(1).upper()
    return re.sub(r"%([0-9A-Fa-f]{2})", replace, encoded)

def target(value):
    require(value.startswith("/") and not value.startswith("//"), "origin-relative path required")
    norm = canonical(value)
    require(not re.search(r"%2F|%5C|%25|%3F|%23", norm), "ambiguous encoded separator")
    require(not any(p in (".", "..") for p in norm.split("?", 1)[0].split("/")), "ambiguous dot segment")
    return norm

def matches(pattern, value):
    """Bounded, literal wildcard matcher; no regex backtracking on source rules."""
    anchor = pattern.endswith("$")
    pattern = pattern[:-1] if anchor else pattern
    pieces = pattern.split("*")
    if len(pieces) == 1:
        return value == pattern if anchor else value.startswith(pattern)
    if not value.startswith(pieces[0]):
        return False
    pos = len(pieces[0])
    tail = pieces[-1]
    end = len(value)
    if anchor:
        if not value.endswith(tail):
            return False
        end -= len(tail)
        if pos > end:
            return False
        pieces = pieces[1:-1]
    else:
        pieces = pieces[1:]
    for piece in pieces:
        i = value.find(piece, pos, end)
        if i < 0:
            return False
        pos = i + len(piece)
    return True

def evaluate(raw, request_target, user_agent):
    require(isinstance(raw, bytes) and 0 < len(raw) <= LIMIT, "missing or excessive robots policy")
    require(isinstance(user_agent, str) and re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9._-]+)?", user_agent), "explicit valid product token required")
    norm = target(request_target)
    body = raw.decode("utf-8-sig", errors="strict")
    groups, agents, rules, delay = [], [], [], 0
    active_rules = False
    for line in body.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        require(":" in line, "malformed directive")
        k, v = (s.strip() for s in line.split(":", 1))
        k = k.lower()
        if k == "user-agent":
            require(v == "*" or re.fullmatch(r"[A-Za-z0-9_.-]+", v), "invalid agent")
            if active_rules:
                groups.append((agents, rules, delay))
                agents, rules, delay = [], [], 0
                active_rules = False
            agents.append(v.lower())
        elif k in {"allow", "disallow", "crawl-delay", "request-rate"}:
            require(agents, "directive before user-agent")
            active_rules = True
            if k == "request-rate":
                raise ValueError("unsupported request-rate; manual review required")
            if k == "crawl-delay":
                try:
                    seconds = float(v)
                except ValueError:
                    raise ValueError("invalid crawl delay")
                require(math.isfinite(seconds) and 0 <= seconds <= 86400, "invalid crawl delay")
                delay = max(delay, math.ceil(seconds))
            elif v:
                require(v.startswith("/"), "invalid path rule")
                rules.append((k, canonical(v)))
        elif k not in {"sitemap", "host", "clean-param"}:
            raise ValueError("unknown directive; manual review required")
    if agents:
        groups.append((agents, rules, delay))
    token = user_agent.split("/", 1)[0].lower()
    chosen = [(a, r, d) for a, r, d in groups if any(x == "*" or x in token for x in a)]
    require(chosen, "no generic/explicit agent policy")
    denied = [p for _, rules, _ in chosen for k, p in rules if k == "disallow" and matches(p, norm)]
    return {"allowed": not denied, "crawlDelay": max(d for _, _, d in chosen), "matchedDenies": denied,
            "reason": "disallow matched" if denied else "no applicable deny; other gates required"}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", type=Path)
    parser.add_argument("target")
    parser.add_argument("--user-agent", required=True)
    args = parser.parse_args()
    try:
        # only local read
        with args.policy.open("rb") as f:
            result = evaluate(f.read(LIMIT + 1), args.target, args.user_agent)
    except (ValueError, OSError) as exc:
        result = {"allowed": False, "reason": str(exc)}
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(0 if result["allowed"] else 1)

if __name__ == "__main__":
    main()
