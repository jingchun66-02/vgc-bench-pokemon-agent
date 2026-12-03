"""Exercise the paper player's decisions through the tournament SDK, without network calls."""

import pytest

from agent.agent import VGCPlayer, create_agent
from altruagent import DecisionContext, GameState, LegalAction, WithReasoning

GAME = "pokemon_vgc_doubles_draft"
CONTEXT = DecisionContext("paper-test", None, GAME, "test-seat", seat_position=0)
ROSTER = ["incineroar", "rillaboom", "pelipper", "gholdengo", "amoonguss", "primarina"]


class ScriptedModel:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = []

    def __call__(self, prompt, count, timeout):
        self.calls.append((prompt, count, timeout))
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response


def game_state(phase, actions, **observation):
    return GameState.from_mcp_state({
        "session_id": CONTEXT.session_id,
        "game_type": GAME,
        "status": "in_progress",
        "phase": phase,
        "is_current_actor": True,
        "state_version": 7,
        "observation": {"phase": phase, **observation},
        "legal_actions": {"session_id": CONTEXT.session_id, "state_version": 7, "actions": actions},
    })


def draft():
    cards = [
        {"card_id": "vgc-krookodile", "species": "Krookodile", "ability": "Intimidate"},
        {"card_id": "vgc-pelipper", "species": "Pelipper", "ability": "Drizzle"},
    ]
    actions = []
    for card in cards:
        action_id = "draft_pick:" + card["card_id"]
        actions.append({
            "action_id": action_id,
            "label": "Draft " + card["species"],
            "input": {"action_id": action_id, "action": {"type": "draft_pick", "card_id": card["card_id"]}},
        })
    return game_state("draft", actions, available_cards=cards, current_seat="test-seat", rosters={"test-seat": []})


def template(action_type, **fields):
    return {"action_id": action_type, "label": action_type,
            "input": {"action_id": action_type, "action": {"type": action_type, **fields}}}


def turn(left, right, *, forced=False):
    slots = [
        {"slot": pos, "board_position": -pos - 1, "active": {"species": ROSTER[pos]},
         "options": options, "force_switch": forced}
        for pos, options in enumerate((left, right))
    ]
    return game_state(
        "moving", [template("doubles_turn", slots=slots)], turn=5, is_doubles=True,
        active_pokemon=[{"species": name} for name in ROSTER[:2]],
        opponent_active_pokemon=[{"species": "fluttermane"}, {"species": "landorustherian"}],
    )


def move(move_id, targets):
    return {"type": "move", "move_id": move_id, "targets": targets}


def switch(species):
    return {"type": "switch", "species": species}


def decide(model, state):
    result = VGCPlayer(model).choose_action(state, CONTEXT)
    assert isinstance(result, WithReasoning)
    return result.action


def test_default_factory_reaches_the_paper_player(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "offline-only")
    assert isinstance(create_agent(), VGCPlayer)


@pytest.mark.parametrize("choice,card", [(1, "vgc-krookodile"), (2, "vgc-pelipper")])
def test_shared_draft_returns_the_models_legal_card(choice, card):
    state = draft()
    model = ScriptedModel(choice)
    action = decide(model, state)
    assert isinstance(action, LegalAction) and action in state.legal_actions
    assert action.action_id == f"draft_pick:{card}"
    assert len(model.calls) == 1 and model.calls[0][1] == 2
    assert 0 < model.calls[0][2] < 15


def test_preview_chooses_two_leads_then_two_backups_from_remaining_roster():
    state = game_state("team_preview", [template("select_lineup", roster=ROSTER, bring_count=4, lead_count=2)],
                       your_roster=[{"species": name} for name in ROSTER], opponent_roster=[])
    model = ScriptedModel(6, 2, 4, 1)
    action = decide(model, state)
    assert action["type"] == "select_lineup"
    assert action["bring"] == ["primarina", "rillaboom", "amoonguss", "incineroar"]
    assert action["leads"] == action["bring"][:2]
    assert [count for _, count, _ in model.calls] == [6, 5, 4, 3]


@pytest.mark.parametrize("left_index,move_id", [(1, "snarl"), (2, "protect")])
def test_second_slot_sees_first_slots_choice_and_selects_a_specific_target(left_index, move_id):
    model = ScriptedModel(left_index, 2)
    action = decide(model, turn([move("snarl", []), move("protect", [])], [move("woodhammer", [1, 2])]))
    assert action == {"type": "doubles_turn", "slot_0": {"type": "move", "move_id": move_id},
                      "slot_1": {"type": "move", "move_id": "woodhammer", "target": 2}}
    assert [count for _, count, _ in model.calls] == [2, 2]
    assert move_id in model.calls[1][0].lower()


def test_one_shared_reserve_cannot_be_double_booked_or_left_on_the_bench():
    one_reserve = [switch("gholdengo"), {"type": "pass"}]
    state = turn(one_reserve, one_reserve, forced=True)
    for first_pick in (1, 2):
        model = ScriptedModel(first_pick)
        action = decide(model, state)
        pair = [action["slot_0"], action["slot_1"]]
        assert switch("gholdengo") in pair and {"type": "pass"} in pair
        assert len(model.calls) == 1


def test_an_impossible_first_switch_is_removed_before_the_model_picks():
    # Slot 1 can only switch to Gholdengo. Slot 0 must leave that reserve for its ally.
    model = ScriptedModel()
    action = decide(model, turn([switch("gholdengo"), switch("amoonguss")], [switch("gholdengo")], forced=True))
    assert action["slot_0"] == switch("amoonguss")
    assert action["slot_1"] == switch("gholdengo")
    assert not model.calls


@pytest.mark.parametrize("bad", [0, 3, TimeoutError("model timed out")])
def test_model_failure_returns_a_legal_pick_within_the_draft_clock(bad):
    state = draft()
    model = ScriptedModel(bad)
    assert decide(model, state) in state.legal_actions
    assert len(model.calls) == 1


def test_explicit_zero_and_negative_target_ids_survive_joint_order_translation():
    # Slot 1 targeting slot 0's ally position is signed; 0 means a spread/field move.
    model = ScriptedModel(1)
    action = decide(model, turn([move("dazzlinggleam", [0])], [move("healpulse", [-1, 1])]))
    assert action["slot_0"] == {"type": "move", "move_id": "dazzlinggleam", "target": 0}
    assert action["slot_1"] == {"type": "move", "move_id": "healpulse", "target": -1}
    assert [count for _, count, _ in model.calls] == [2]


def test_sdk_run_game_submits_each_phase_and_stops_at_the_terminal_state():
    from altruagent.runner import run_game

    states = [
        draft().raw,
        game_state("team_preview", [template("select_lineup", roster=ROSTER)]).raw,
        turn([move("fakeout", [1, 2])], [{"type": "pass"}]).raw,
        {"session_id": CONTEXT.session_id, "game_type": GAME, "phase": "moving",
         "status": "completed", "is_current_actor": False, "is_terminal": True},
    ]
    for version, state in enumerate(states, 1):
        state["state_version"] = version
        if "legal_actions" in state:
            state["legal_actions"]["state_version"] = version

    class Match:
        def __init__(self):
            self.states = iter(states)
            self.submissions = []

        def get_state(self):
            return GameState.from_mcp_state(next(self.states))

        def play_action(self, **payload):
            self.submissions.append(payload)
            return {"accepted": True, "state": next(self.states)}

        def get_result(self):
            return {"is_terminal": True, "status": "completed", "returns": {"test-seat": 1.0}}

    match = Match()
    final = run_game(match, CONTEXT, VGCPlayer(ScriptedModel(2, 6, 2, 4, 1, 2)))
    assert final.is_terminal
    assert [payload["state_version"] for payload in match.submissions] == [1, 2, 3]
    draft_pick, lineup, battle = match.submissions
    assert draft_pick["action_id"] == "draft_pick:vgc-pelipper"
    assert lineup["action"]["leads"] == ["primarina", "rillaboom"]
    assert battle["action"] == {"type": "doubles_turn", "slot_0": {"type": "move", "move_id": "fakeout", "target": 2},
                                "slot_1": {"type": "pass"}}
