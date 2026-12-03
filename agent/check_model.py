"""Send one synthetic VGC-Bench turn to the configured model, without joining a match."""

import sys

from altruagent import DecisionContext, GameState

from .agent import create_agent

GAME = "pokemon_vgc_doubles_draft"


def sample_turn():
    slots = [
        {"slot": 0, "active": {"species": "Rillaboom"}, "options": [
            {"type": "move", "move_id": "grassyglide", "targets": [1, 2]},
        ]},
        {"slot": 1, "active": {"species": "Pelipper"}, "options": [
            {"type": "move", "move_id": "tailwind", "targets": []},
        ]},
    ]
    return GameState.from_mcp_state({
        "session_id": "model-check", "game_type": GAME, "phase": "moving",
        "status": "in_progress", "is_current_actor": True, "state_version": 1,
        "observation": {
            "turn": 1, "active_pokemon": [s["active"] for s in slots],
            "opponent_active_pokemon": [{"species": "Gastrodon"}, {"species": "Talonflame"}],
        },
        "legal_actions": {"actions": [{
            "action_id": "doubles_turn", "input": {"action": {"type": "doubles_turn", "slots": slots}},
        }]},
    })


def main() -> int:
    try:
        player = create_agent()
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    context = DecisionContext("model-check", None, GAME, "local")
    result = player.choose_action(sample_turn(), context)
    if player.model_choices != 1 or player.last_error:
        print("模型检查未通过，请核对模型配置、额度及响应速度。", file=sys.stderr)
        return 1
    target = result.action["slot_0"]["target"]
    print(f"模型自检通过。{player.pick.name} 在模拟双打中选择了目标 {target}。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
