"""Turn the tournament's current legal options into numbered VGC choices."""

from __future__ import annotations

import json

from altruagent import GameState, LegalAction


def draft_actions(state: GameState) -> list[tuple[str, LegalAction]]:
    """Pair every offered draft action with its public set from the shared pool."""
    observation = state.raw.get("observation")
    cards = observation.get("available_cards", []) if isinstance(observation, dict) else []
    cards_by_id = {
        card["card_id"]: card for card in cards if isinstance(card, dict) and card.get("card_id")
    }
    choices = []
    for action in state.legal_actions:
        if not action.action_id.startswith("draft_pick:"):
            continue
        card_id = action.action_id.removeprefix("draft_pick:")
        details = cards_by_id.get(card_id)
        description = action.label or card_id
        if details:
            description = json.dumps(details, ensure_ascii=False, separators=(",", ":"))
        choices.append((f"{action.action_id} | {description}", action))
    return choices


def _species_id(species: str) -> str:
    # GameAPI treats punctuation and case as equivalent when comparing species.
    return "".join(c for c in species.casefold() if c.isalnum())


def roster_species(template: dict) -> list[str]:
    roster = template.get("roster")
    if not isinstance(roster, list) or not all(isinstance(name, str) and name for name in roster):
        raise ValueError("Team Preview needs a roster of species IDs.")
    unique = {}
    for name in roster:
        unique.setdefault(_species_id(name), name)
    if len(unique) < 4 or "" in unique:
        raise ValueError("Team Preview needs at least four distinct species.")
    return list(unique.values())


def _target_description(option: dict, target: int, slot_number: int) -> str:
    named = next((item for item in (option.get("target_options") or [])
                  if isinstance(item, dict) and item.get("target") == target), {})
    if target == 0:
        return "automatic target (0)"
    if target > 0:
        side = "opponent"
    elif target == -(slot_number + 1):
        side = "self"
    else:
        side = "ally"
    side = named.get("side") or side
    species = named.get("species") or ""
    return " ".join(part for part in (side, species, f"({target})") if part)


def _slot_choices(number: int, slot: dict) -> list[tuple[str, dict]]:
    active = slot.get("active")
    species = active.get("species") if isinstance(active, dict) else active
    subject = species or f"slot {number}"
    choices = []
    for option in slot.get("options") or []:
        kind = option["type"]
        if kind == "pass":
            choices.append((f"{subject}: pass", {"type": "pass"}))
        elif kind == "switch":
            reserve = option.get("species")
            if not isinstance(reserve, str) or not reserve:
                raise ValueError(f"Switch option for slot {number} is missing a species.")
            choices.append((f"{subject}: switch to {reserve}", {"type": "switch", "species": reserve}))
        elif kind == "move":
            move = option.get("move_id")
            if not isinstance(move, str) or not move:
                raise ValueError(f"Move option for slot {number} is missing its ID.")
            command = {"type": "move", "move_id": move}
            details = ", ".join(f"{key}={option[key]}" for key in
                                ("move_type", "category", "base_power", "accuracy", "current_pp")
                                if option.get(key) is not None)
            label = f"{subject}: use {move}" + (f" [{details}]" if details else "")
            targets = option.get("targets", [])
            if not isinstance(targets, list) or not all(type(t) is int for t in targets):
                raise ValueError(f"Invalid targets for {move} in slot {number}.")
            if not targets:
                choices.append((label, command))
            for target in dict.fromkeys(targets):
                description = _target_description(option, target, number)
                choices.append((f"{label} on {description}", {**command, "target": target}))
        else:
            raise ValueError(f"Unsupported doubles action {kind!r} in slot {number}.")
    if not choices:
        raise ValueError(f"Doubles slot {number} has no legal options.")
    return choices


def doubles_options(template: dict) -> tuple[list[tuple[str, dict]], list[tuple[str, dict]]]:
    """Expand only offered moves, targets, switches and passes, in board order."""
    slots = template.get("slots")
    if not isinstance(slots, list) or len(slots) != 2 or not all(isinstance(s, dict) for s in slots):
        raise ValueError("A doubles turn must specify both board slots.")
    by_number = {slot.get("slot", i): slot for i, slot in enumerate(slots)}
    if set(by_number) != {0, 1}:
        raise ValueError("Doubles slots must be numbered 0 and 1.")
    return _slot_choices(0, by_number[0]), _slot_choices(1, by_number[1])


def compatible(first: dict, second: dict) -> bool:
    """Check a joint play. The caller can separately recognize a compulsory double pass."""
    if first["type"] == second["type"] == "pass":
        return False
    if first["type"] == second["type"] == "switch":
        return _species_id(first["species"]) != _species_id(second["species"])
    return True
