"""规则、会话、异常恢复、存档、客户端以及可复用接口的回归测试。"""
import copy
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from chess_platform.cli import ConsoleClient
from chess_platform.commands import Command, CommandParser
from chess_platform.model import Action, GameConfig, GameError, Position, Stone
from chess_platform.rules import GameFactory, GoRules, GomokuRules
from chess_platform.service import GameService
from chess_platform.session import GameSession
from chess_platform.storage import JsonGameStore
from chess_platform.views import ConsoleBuilder, ConsoleView, GraphicalBuilder, InterfaceDirector

ROOT = Path(__file__).resolve().parents[1]


def session(kind="gomoku", size=8):
    return GameSession(GameConfig(kind, size), GameFactory().rules_for(kind))


def play(game, points):
    for row, col in points:
        game.execute(Action("play", row, col))


def ko_game():
    game = session("go", 9)
    play(game, [(1, 2), (2, 2), (2, 1), (1, 3), (3, 2), (3, 3), (8, 8), (2, 4), (2, 3)])
    return game


def fixture_position(black, white, turn=Stone.BLACK, size=8):
    board = bytearray(size*size)
    for color, points in [(1, black), (2, white)]:
        for row, col in points:
            board[(row-1)*size+col-1] = color
    return Position(size, bytes(board), turn)


class GomokuTests(unittest.TestCase):
    def test_four_winning_directions(self):
        lines = [[(3, c) for c in range(1, 6)], [(r, 3) for r in range(1, 6)],
                 [(i, i) for i in range(1, 6)], [(i, 8-i) for i in range(1, 6)]]
        for line in lines:
            with self.subTest(line=line):
                game = session()
                for i, point in enumerate(line):
                    game.execute(Action("play", *point))
                    if i < 4:
                        game.execute(Action("play", 8, 1+2*i))
                self.assertEqual(game.position.outcome.winner, Stone.BLACK)

    def test_white_can_win(self):
        game = session()
        for black, white in zip([(1, 1), (1, 3), (1, 5), (1, 7), (2, 1)], [(3, c) for c in range(1, 6)]):
            play(game, [black, white])
        self.assertEqual(game.position.outcome.winner, Stone.WHITE)

    def test_overline_wins_in_freestyle(self):
        game = session()
        for black, white in zip([(4, c) for c in [1, 2, 3, 5, 6]], [(8, 1), (8, 3), (8, 5), (8, 7), (7, 1)]):
            play(game, [black, white])
        self.assertIsNone(game.position.outcome)
        play(game, [(4, 4)])
        self.assertEqual(game.position.outcome.winner, Stone.BLACK)

    def test_no_row_wrap_false_positive(self):
        rules = GomokuRules()
        p = fixture_position([(1, 7), (1, 8), (2, 1), (2, 2)], [])
        after = rules.apply(p, Action("play", 2, 3), set())
        self.assertIsNone(after.outcome)

    def test_full_board_draw_via_64_legal_moves(self):
        game = session()
        colors = {1: [], 2: []}
        for r in range(8):
            for c in range(8):
                colors[(r//2+c) % 2+1].append((r+1, c+1))
        for black, white in zip(colors[1], colors[2]):
            play(game, [black, white])
        self.assertEqual(game.position.outcome.winner, Stone.EMPTY)
        self.assertNotIn(0, game.position.board)

    def test_pass_is_rejected_without_changing_state(self):
        game = session()
        before = game.summary()
        with self.assertRaises(GameError):
            game.execute(Action("pass"))
        self.assertEqual(game.summary(), before)
        self.assertEqual(game.events, ())

    def test_occupied_and_out_of_bounds_do_not_change_turn(self):
        game = session()
        play(game, [(1, 1)])
        before = game.summary()
        for point in [(1, 1), (0, 2), (9, 1), (1, -1), (True, 2), (1.5, 2)]:
            with self.subTest(point=point), self.assertRaises(GameError):
                game.execute(Action("play", *point))
            self.assertEqual(game.summary(), before)


class GoTests(unittest.TestCase):
    def test_capture_single_stone_ko_setup(self):
        game = ko_game()
        self.assertEqual(game.position.at(2, 2), Stone.EMPTY)
        self.assertEqual(game.position.at(2, 3), Stone.BLACK)
        self.assertEqual(game.position.captures, (1, 0))

    def test_capture_connected_group(self):
        p = fixture_position([(1, 2), (1, 3), (2, 1), (2, 4), (3, 2)], [(2, 2), (2, 3)])
        after = GoRules().place(p, Action("play", 3, 3), {p.board})
        self.assertEqual(after.captures, (2, 0))
        self.assertEqual((after.at(2, 2), after.at(2, 3)), (Stone.EMPTY, Stone.EMPTY))

    def test_capture_multiple_groups_once(self):
        p = fixture_position([(1, 3), (2, 2), (2, 4), (3, 1), (4, 2)], [(2, 3), (3, 2)])
        after = GoRules().place(p, Action("play", 3, 3), {p.board})
        self.assertEqual(after.captures, (2, 0))

    def test_shared_group_not_counted_twice(self):
        p = fixture_position([(1, 2), (1, 3), (2, 1), (3, 1), (4, 2), (2, 4)], [(2, 2), (2, 3), (3, 2)])
        after = GoRules().place(p, Action("play", 3, 3), {p.board})
        self.assertEqual(after.captures, (3, 0))

    def test_capture_is_applied_before_suicide_check(self):
        p = fixture_position([(1, 3), (2, 2), (2, 4), (3, 1), (4, 2), (3, 4), (4, 3)], [(2, 3), (3, 2)])
        after = GoRules().place(p, Action("play", 3, 3), {p.board})
        self.assertEqual(after.at(3, 3), Stone.BLACK)
        self.assertEqual(after.captures, (2, 0))

    def test_suicide_rejected_atomically(self):
        game = ko_game()
        before = game.summary()
        with self.assertRaisesRegex(GameError, "禁入点"):
            play(game, [(1, 1)])
        self.assertEqual(game.summary(), before)

    def test_ko_immediate_recapture_forbidden(self):
        game = ko_game()
        before = game.summary()
        with self.assertRaisesRegex(GameError, "全局同形"):
            play(game, [(2, 2)])
        self.assertEqual(game.summary(), before)

    def test_ko_can_be_recaptured_after_other_board_changes(self):
        game = ko_game()
        play(game, [(9, 9), (9, 8), (2, 2)])
        self.assertEqual(game.position.at(2, 3), Stone.EMPTY)
        self.assertEqual(game.position.captures, (1, 1))

    def test_superko_checks_all_seen_boards(self):
        rules = GoRules()
        p = Position.empty(8)
        trial = rules.place(p, Action("play", 3, 3), {p.board})
        with self.assertRaisesRegex(GameError, "全局同形"):
            rules.place(p, Action("play", 3, 3), {p.board, trial.board, bytes([2])+bytes(63)})

    def test_two_passes_score_and_stop(self):
        game = ko_game()
        game.execute(Action("pass"))
        self.assertIsNone(game.position.outcome)
        game.execute(Action("pass"))
        self.assertEqual(game.position.outcome.winner, Stone.WHITE)
        self.assertEqual((game.position.outcome.black_score, game.position.outcome.white_score), (7.0, 10.5))
        with self.assertRaises(GameError):
            game.execute(Action("pass"))

    def test_placement_resets_consecutive_passes(self):
        game = session("go")
        game.execute(Action("pass"))
        play(game, [(4, 4)])
        self.assertEqual(game.position.passes, 0)

    def test_empty_board_score_has_neutral_points(self):
        outcome = GoRules().score(Position.empty(8), "test")
        self.assertEqual((outcome.black_score, outcome.white_score, outcome.neutral), (0, 7.5, 64))

    def test_shared_empty_region_is_neutral(self):
        p = fixture_position([(1, 1)], [(8, 8)])
        outcome = GoRules().score(p, "test")
        self.assertEqual((outcome.black_score, outcome.white_score, outcome.neutral), (1, 8.5, 62))

    def test_stones_plus_territory_not_prisoners(self):
        p = fixture_position([(1, 2), (2, 1)], [(8, 8)])
        p = p.changed(captures=(50, 20))
        outcome = GoRules().score(p, "test")
        self.assertEqual((outcome.black_score, outcome.white_score), (3, 8.5))

    def test_no_placement_game_end_branch(self):
        # 此测试只检查结束分支；合法性和真实提子在其他测试中分别验证。
        rules = GoRules()
        with patch.object(rules, "has_legal_placement", return_value=False):
            after = rules.apply(Position.empty(8), Action("play", 1, 1), {bytes(64)})
        self.assertEqual(after.outcome.reason, "双方均无合法落点")


class SessionTests(unittest.TestCase):
    def test_size_limits_and_types(self):
        for size in [7, 20, 0, True, 8.0, "8"]:
            with self.subTest(size=size), self.assertRaises(GameError):
                GameConfig("go", size)
        for size in [8, 19]:
            self.assertEqual(len(session("go", size).position.board), size*size)

    def test_unknown_kind(self):
        with self.assertRaises(GameError):
            GameConfig("chess", 8)

    def test_black_starts_and_turns_alternate(self):
        game = session()
        self.assertEqual(game.position.turn, Stone.BLACK)
        play(game, [(1, 1), (2, 2)])
        self.assertEqual(game.position.turn, Stone.BLACK)

    def test_resign_finishes_immediately(self):
        for kind in ["gomoku", "go"]:
            game = session(kind)
            game.execute(Action("resign"))
            self.assertEqual(game.position.outcome.winner, Stone.WHITE)
            with self.assertRaises(GameError):
                play(game, [(1, 1)])

    def test_undo_empty_rejected(self):
        game = session()
        with self.assertRaises(GameError):
            game.execute(Action("undo"))
        self.assertEqual(game.undo_counts, (0, 0))

    def test_undo_placement_restores_turn_and_board(self):
        game = session()
        play(game, [(1, 1)])
        game.execute(Action("undo"))
        self.assertEqual(game.position, Position.empty(8))
        self.assertEqual(game.undo_counts, (0, 1))

    def test_undo_quota_cannot_be_recovered_by_undoing(self):
        game = session()
        for _ in range(3):
            play(game, [(1, 1)])
            game.execute(Action("undo"))
        play(game, [(1, 1)])
        before = game.summary()
        with self.assertRaisesRegex(GameError, "上限3"):
            game.execute(Action("undo"))
        self.assertEqual(game.summary(), before)

    def test_undo_capture_restores_captured_stone_and_superko_history(self):
        game = ko_game()
        game.execute(Action("undo"))
        self.assertEqual(game.position.at(2, 2), Stone.WHITE)
        self.assertEqual(game.position.captures, (0, 0))
        play(game, [(2, 3)])  # 已撤销的分支不留在同形集合中。
        self.assertEqual(game.position.captures, (1, 0))

    def test_undo_pass_and_ended_game(self):
        game = session("go")
        game.execute(Action("pass"))
        game.execute(Action("pass"))
        game.execute(Action("undo"))
        self.assertIsNone(game.position.outcome)
        self.assertEqual(game.position.passes, 1)

    def test_undo_resignation(self):
        game = session()
        game.execute(Action("resign"))
        game.execute(Action("undo"))
        self.assertIsNone(game.position.outcome)

    def test_restart_clears_history_and_quota(self):
        service = GameService()
        service.start("go", 9)
        play(service.session, [(1, 1)])
        service.act(Action("undo"))
        service.restart()
        self.assertEqual(service.session.position, Position.empty(9))
        self.assertEqual(service.session.undo_counts, (0, 0))
        self.assertEqual(service.session.events, ())

    def test_start_active_rejected_and_after_end_allowed(self):
        service = GameService()
        service.start("go", 8)
        original = service.session
        with self.assertRaises(GameError):
            service.start("gomoku", 19)
        self.assertIs(service.session, original)
        service.act(Action("resign"))
        service.start("gomoku", 19)
        self.assertEqual(service.session.config.kind, "gomoku")

    def test_rules_reused_by_factory(self):
        factory = GameFactory()
        self.assertIs(factory.rules_for("go"), factory.rules_for("go"))
        self.assertIsNot(factory.rules_for("go"), factory.rules_for("gomoku"))

    def test_unknown_action_rejected_without_history(self):
        game = session()
        with self.assertRaises(GameError):
            game.execute(Action("invalid"))
        self.assertEqual(game.history_length, 0)

    def test_event_limit(self):
        game = session()
        game.max_events = 0
        with self.assertRaises(GameError):
            play(game, [(1, 1)])


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name)/"存档 有空格.json"
        self.store, self.factory = JsonGameStore(), GameFactory()

    def test_round_trip_go_preserves_capture_ko_history_and_undo_quota(self):
        game = ko_game()
        game.execute(Action("undo"))
        play(game, [(2, 3)])
        self.store.save(game, self.path)
        loaded = self.store.load(self.path, self.factory)
        self.assertEqual(loaded.summary(), game.summary())
        self.assertEqual(loaded.events, game.events)
        with self.assertRaisesRegex(GameError, "全局同形"):
            play(loaded, [(2, 2)])
        loaded.execute(Action("undo"))
        self.assertEqual(loaded.position.captures, (0, 0))

    def test_round_trip_finished_game(self):
        game = session()
        game.execute(Action("resign"))
        self.store.save(game, self.path)
        loaded = self.store.load(self.path, self.factory)
        self.assertEqual(loaded.summary(), game.summary())
        loaded.execute(Action("undo"))
        self.assertIsNone(loaded.position.outcome)

    def test_load_across_game_types(self):
        self.store.save(ko_game(), self.path)
        service = GameService()
        service.start("gomoku", 19)
        service.load(self.path)
        self.assertEqual(service.session.config, GameConfig("go", 9))

    def test_invalid_json_and_encoding(self):
        for data in [b"{", b"\xff\xfe", b"{\"x\":NaN}", b"[1,2]", b"{\"a\":1,\"a\":2}"]:
            self.path.write_bytes(data)
            with self.subTest(data=data), self.assertRaises(GameError):
                self.store.load(self.path, self.factory)

    def test_invalid_schema_variants(self):
        base = self.store.document(session())
        for mutate in [lambda d: d.update(version=True), lambda d: d.update(version=99),
                       lambda d: d.update(rule_version="wrong"), lambda d: d.update(extra=0),
                       lambda d: d["config"].update(size=7), lambda d: d["config"].update(kind="bad"),
                       lambda d: d.update(events={}), lambda d: d["snapshot"].update(turn=True)]:
            document = copy.deepcopy(base)
            mutate(document)
            with self.subTest(document=document), self.assertRaises(GameError):
                self.store.decode(document, self.factory)

    def test_illegal_replay_is_rejected_even_with_forged_snapshot(self):
        document = self.store.document(session())
        document["events"] = [{"type": "play", "row": 1, "col": 1}]*2
        with self.assertRaisesRegex(GameError, "第2条"):
            self.store.decode(document, self.factory)

    def test_injected_position_cannot_bypass_replay(self):
        document = self.store.document(session())
        document["snapshot"]["board"][0] = 1
        with self.assertRaisesRegex(GameError, "不一致"):
            self.store.decode(document, self.factory)

    def test_bad_event_fields(self):
        base = self.store.document(session("go"))
        for event in [{"type": "play", "row": True, "col": 1}, {"type": "undo", "x": 1},
                      {"type": "unknown"}, {"type": "play", "row": 1}, 7]:
            document = copy.deepcopy(base)
            document["events"] = [event]
            with self.subTest(event=event), self.assertRaises(GameError):
                self.store.decode(document, self.factory)

    def test_failed_load_keeps_current_session_identical(self):
        service = GameService()
        service.start("gomoku", 8)
        play(service.session, [(3, 3)])
        original, before = service.session, service.session.summary()
        self.path.write_text("broken", encoding="utf-8")
        reply = service.dispatch(Command("load", (str(self.path),)))
        self.assertFalse(reply.ok)
        self.assertIs(service.session, original)
        self.assertEqual(service.session.summary(), before)

    def test_atomic_replace_failure_preserves_old_save(self):
        game = session()
        self.store.save(game, self.path)
        before = self.path.read_bytes()
        play(game, [(1, 1)])
        with patch("chess_platform.storage.os.replace", side_effect=OSError("模拟磁盘失败")):
            with self.assertRaisesRegex(GameError, "保存失败"):
                self.store.save(game, self.path)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.glob(".chess-*")), [])

    def test_missing_unwritable_and_null_paths(self):
        for path in [self.path.parent/"missing.json", "\0"]:
            with self.subTest(path=path), self.assertRaises(GameError):
                self.store.load(path, self.factory)
        with self.assertRaises(GameError):
            self.store.save(session(), self.path.parent/"missing/sub.json")

    def test_oversized_and_deep_json_are_rejected(self):
        self.path.write_bytes(b" "*(self.store.max_bytes+1))
        with self.assertRaises(GameError):
            self.store.load(self.path, self.factory)
        self.path.write_text("["*2000+"0"+"]"*2000, encoding="utf-8")
        with self.assertRaises(GameError):
            self.store.load(self.path, self.factory)

    def test_separate_process_can_load_saved_game(self):
        self.store.save(ko_game(), self.path)
        script = Path(self.directory.name)/"read.txt"
        script.write_text(f'load "{self.path.as_posix()}"\nplay 2 2\nquit\n', encoding="utf-8")
        result = subprocess.run([sys.executable, "-B", str(ROOT/"main.py"), "--script", str(script)],
                                cwd=self.directory.name, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("全局同形".encode("utf-8"), result.stdout)


class ClientTests(unittest.TestCase):
    def test_unknown_empty_malformed_and_wrong_arity(self):
        parser = CommandParser()
        for line in ["", "unknown", "play 1", "play a b", "new go 8.5", 'save "broken', "pass x", "hints invalid"]:
            with self.subTest(line=line), self.assertRaises(GameError):
                parser.parse(line)

    def test_quoted_path_and_case_insensitive_verb(self):
        parsed = CommandParser().parse('SAVE "saves/a b.json"')
        self.assertEqual(parsed, Command("save", ("saves/a b.json",)))

    def test_no_game_feedback(self):
        client = ConsoleClient()
        for command in ["play 1 1", "undo", "pass", "resign", "restart", "save a.json"]:
            self.assertIn("尚未开始", client.handle(command)[0])

    def test_hint_toggle_and_explicit_help(self):
        client = ConsoleClient()
        client.handle("hints off")
        self.assertFalse(client.hints)
        self.assertNotIn("hints on|off", client.view.render(None, client.hints))
        self.assertIn("hints on|off", client.handle("help")[0])
        client.handle("hints on")
        self.assertTrue(client.hints)

    def test_cli_actual_stream_input_and_all_feedback(self):
        source = io.StringIO("new gomoku 8\nhints off\nplay 1 1\nplay 1 1\nundo\nresign\nquit\n")
        out = io.StringIO()
        ConsoleClient().run(source, out)
        text = out.getvalue()
        for fragment in ["开始五子棋", "该位置已有棋子", "已撤销", "获胜", "已退出", "X黑 O白"]:
            self.assertIn(fragment, text)

    def test_builder_reset_does_not_accumulate_components(self):
        director, builder = InterfaceDirector(), GraphicalBuilder()
        a, b = director.construct(builder), director.construct(builder)
        self.assertEqual(a, b)
        self.assertEqual(len(a.components), len(set(a.components)))
        self.assertIn("history", a.components)
        self.assertNotIn("history", director.construct(ConsoleBuilder()).components)

    def test_same_client_handles_both_types(self):
        client = ConsoleClient()
        for kind in ["gomoku", "go"]:
            self.assertIn("成功", client.handle(f"new {kind} 8")[0])
            self.assertIn("成功", client.handle("play 1 1")[0])
            self.assertIn("成功", client.handle("resign")[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
