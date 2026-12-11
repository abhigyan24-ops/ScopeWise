"""Conversation memory: structured slots (grade, city tier...) plus recent turns."""
import re
from . import config


class Conversation:
    def __init__(self, conv_id, role=None, tenant_id=None):
        self.id, self.turns, self.slots, self.category = conv_id, [], {}, None
        self.role, self.tenant_id = role, tenant_id
        self.cfg = config.load("slots")

    def update_slots(self, msg):
        low = msg.lower()
        for name, spec in self.cfg["slots"].items():
            for pat in spec["patterns"]:
                m = re.search(pat, low)
                if m:
                    self.slots[name] = m.group(1)
        for cat, spec in self.cfg["categories"].items():
            if any(k in low for k in spec["keywords"]):
                self.category = cat
                break

    def required(self):
        return self.cfg["categories"][self.category]["requires"] if self.category else []

    def missing(self):
        return [s for s in self.required() if s not in self.slots]

    def clarify_text(self):
        return " ".join(self.cfg["slots"][s]["ask"] for s in self.missing())

    def signature(self):
        """Cache key part: category, slot values, and optional tenant/role scope."""
        base = (self.category,) + tuple(self.slots.get(s) for s in self.required())
        if self.role is None and self.tenant_id is None:
            return base
        return (self.tenant_id or "northwind", self.role or "all") + base

    def known_facts(self):
        return ", ".join(f"{k}={v}" for k, v in self.slots.items())

    def add(self, role, content):
        self.turns.append({"role": role, "content": content})

    def history(self, compress, last_pairs=2):
        return list(self.turns[-2 * last_pairs:] if compress else self.turns)
