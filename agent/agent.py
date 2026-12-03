"""Tournament port of the MIT-licensed VGC-Bench LLMPlayer.

Source: Cameron Angliss et al., vgc_bench/src/llm.py, d79f9532947a.
See third_party/vgc_bench/ for the unmodified policy and copyright notice.
"""

from __future__ import annotations

import json
import math
import time
from collections.abc import Callable
from datetime import datetime, timezone

from altruagent import DecisionContext, GameState, WithReasoning

from .options import compatible, doubles_options, draft_actions, roster_species
from .prompts import battle_prompt, preview_prompt
from .provider import Model, ModelError


def decision_budget(observation: dict, phase: str) -> float:
    # Leave time for the runtime to submit before the platform auto-selects.
    limit = {"draft": 9.0, "team_preview": 65.0, "moving": 32.0}[phase]
    clock = observation.get("clock") or {}
    for key in ("decision_seconds_left", "bank_seconds_left"):
        seconds = clock.get(key)
        if isinstance(seconds, (int, float)) and math.isfinite(seconds):
            limit = min(limit, seconds - 2)
    if phase == "draft" and observation.get("decision_deadline_at"):
        try:
            expiry = datetime.fromisoformat(observation["decision_deadline_at"])
            limit = min(limit, (expiry - datetime.now(timezone.utc)).total_seconds() - 1.5)
        except (ValueError, TypeError):
            pass
    return max(0.0, limit)


class VGCPlayer:
    def __init__(self, pick: Callable[[str, int, float], int]):
        self.pick = pick
        self.model_choices = 0
        self.last_error = None
        self.lineup = []  # Private memory for this match, as in LLMPlayer._teampreview_drafts.

    def choose_action(self, state: GameState, context: DecisionContext) -> WithReasoning:
        observation = state.raw.get("observation") or {}
        if not state.legal_actions:
            raise ValueError("No action is pending.")
        self.last_error = None
        action = state.legal_actions[0]
        template = action.input.get("action") or {}
        kind = template.get("type") or action.action_id
        if kind == "draft_pick" or action.action_id.startswith("draft_pick:"):
            phase = "draft"
        elif kind == "select_lineup":
            phase = "team_preview"
        elif kind == "doubles_turn":
            phase = "moving"
        else:
            raise ValueError(f"This agent expects a Pokémon VGC draft match; received {kind!r}.")
        deadline = time.monotonic() + decision_budget(observation, phase)

        def select(prompt: str, count: int, decisions_left: int) -> int:
            if count == 1:
                return 0
            timeout = (deadline - time.monotonic()) / decisions_left
            if self.last_error is None and timeout >= 0.5:
                try:
                    number = self.pick(prompt, count, timeout)
                    if type(number) is not int or not 1 <= number <= count:
                        raise ModelError("invalid option number")
                    self.model_choices += 1
                    return number - 1
                except Exception as exc:
                    # External services can fail mid-turn. Never log their response or credentials.
                    self.last_error = str(exc) if isinstance(exc, ModelError) else type(exc).__name__
            if self.last_error is None:
                self.last_error = "insufficient decision time"
            return 0

        if phase == "draft":
            choices = draft_actions(state)
            if not choices:
                raise ValueError("Draft state contains no legal cards.")
            labels = [label for label, _ in choices]
            roster = json.dumps(observation.get("rosters", {}), ensure_ascii=False)
            prompt = (
                "Choose one card from the shared snake draft to build a coherent doubles team. "
                "Consider synergy, speed control, role and type coverage, and opposing picks.\n"
                f"Your drafting seat: {observation.get('current_seat') or context.agent_id}. "
                f"Public rosters: {roster}\n"
                + "\n".join(f"{i}. {label}" for i, label in enumerate(labels, 1))
                + "\nReply with only the chosen option number."
            )
            decision = choices[select(prompt, len(choices), 1)][1]
        elif phase == "team_preview":
            remaining = roster_species(template)
            chosen = []
            # VGC-Bench teampreview: two lead picks, then two bench picks, without replacement.
            for i in range(4):
                prompt = preview_prompt(observation, chosen, remaining)
                position = select(prompt, len(remaining), 4 - i)
                chosen.append(remaining.pop(position))
            self.lineup = chosen.copy()
            decision = {"type": "select_lineup", "bring": chosen, "leads": chosen[:2]}
        else:
            # VGC-Bench choose_move: slot 1 sees slot 0's order and conditional legal mask.
            left, right = doubles_options(template)
            all_pass = all(order["type"] == "pass" for _, order in left + right)

            def allowed(first, second):
                return all_pass or compatible(first, second)

            left = [entry for entry in left if any(allowed(entry[1], b) for _, b in right)]
            if not left:
                raise ValueError("Doubles template has no compatible joint action.")
            board = dict(observation, selected_lineup=self.lineup)
            labels = [label for label, _ in left]
            first = select(battle_prompt(board, 0, None, labels), len(left), 2)
            first_label, first_order = left[first]
            right = [entry for entry in right if allowed(first_order, entry[1])]
            labels = [label for label, _ in right]
            second = select(battle_prompt(board, 1, first_label, labels), len(right), 1)
            decision = {"type": "doubles_turn", "slot_0": first_order, "slot_1": right[second][1]}

        if self.last_error:
            print(f"[VGC-Bench] FALLBACK ({phase}): {self.last_error}", flush=True)
        return WithReasoning(decision, None)


def create_agent() -> VGCPlayer:
    return VGCPlayer(Model())
