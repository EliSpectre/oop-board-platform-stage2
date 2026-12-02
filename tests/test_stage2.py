import io
import json
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch
from chess_platform.accounts import AccountRepository
from chess_platform.ai import (AIFactory,HeuristicAI,MCTSAI,RandomAI,bits,evaluate,
                               fast_moves,fast_state,transition)
from chess_platform.commands import Command
from chess_platform.model import Action,GameConfig,GameError,Position,Stone
from chess_platform.platform import MatchPlatform
from chess_platform.recordings import RecordingStore,ReplayController
from chess_platform.reversi import ReversiRules
from chess_platform.rules import GameFactory
from chess_platform.session import GameSession


def new_game(kind="reversi",size=8):
    return GameSession(GameConfig(kind,size),GameFactory().rules_for(kind))


class ReversiTests(unittest.TestCase):
    def test_initial_four_and_legal_moves(self):
        game = new_game()
        self.assertEqual((game.position.board.count(1),game.position.board.count(2)),(2,2))
        self.assertEqual({divmod(i,8) for i in game.rules.legal_indices(game.position)}, {(2,3),(3,2),(4,5),(5,4)})

    def test_size_range_and_initialization(self):
        for size in [8,9,10,19]:
            game = new_game(size=size)
            self.assertEqual(len(game.position.board),size*size)
            self.assertEqual(game.position.board.count(0),size*size-4)

    def test_first_move_flips_and_alternates(self):
        game = new_game()
        game.execute(Action("play",3,4))
        self.assertEqual(game.position.at(4,4),Stone.BLACK)
        self.assertEqual(game.position.captures,(1,0))
        self.assertEqual(game.position.turn,Stone.WHITE)

    def test_no_bracket_rejected_atomically(self):
        game = new_game()
        before = game.summary()
        with self.assertRaises(GameError):
            game.execute(Action("play",1,1))
        self.assertEqual(game.summary(),before)

    def test_eight_directions_flipped(self):
        rules = ReversiRules()
        board = bytearray(64)
        for dr,dc in [(-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)]:
            board[(3+dr)*8+3+dc] = 2
            board[(3+2*dr)*8+3+2*dc] = 1
        position = Position(8,bytes(board))
        after = rules.apply(position,Action("play",4,4),set())
        self.assertEqual(after.captures,(8,0))
        self.assertEqual(after.board.count(2),0)

    def test_forced_skip_when_opponent_has_no_legal_move(self):
        board = bytearray([1]*64)
        board[1],board[2],board[3],board[4] = 2,0,2,0
        result = ReversiRules().apply(Position(8,bytes(board)),Action("play",1,3),set())
        self.assertIsNone(result.outcome)
        self.assertEqual(result.turn,Stone.BLACK)
        final = ReversiRules().apply(result,Action("play",1,5),set())
        self.assertEqual(final.outcome.winner,Stone.BLACK)

    def test_both_blocked_ends_before_board_full(self):
        board = bytes([1]*63+[0])
        result = ReversiRules().apply(Position(8,board,Stone.WHITE),Action("pass"),set())
        self.assertEqual(result.outcome.reason,"双方均无合法棋步")
        self.assertEqual(result.outcome.black_score,63)
        self.assertEqual(result.board.count(0),1)

    def test_cannot_pass_if_move_exists(self):
        game = new_game()
        with self.assertRaises(GameError):
            game.execute(Action("pass"))

    def test_tie_and_no_go_komi(self):
        score = ReversiRules().score(Position(8,bytes([1,2]*32)),"棋盘已满")
        self.assertEqual(score.winner,Stone.EMPTY)
        self.assertEqual((score.black_score,score.white_score),(32,32))
        self.assertNotIn("贴",score.summary)

    def test_undo_restores_flipped_discs(self):
        game = new_game()
        original = game.position
        game.execute(Action("play",3,4))
        game.execute(Action("undo"))
        self.assertEqual(game.position,original)

    def test_bitboards_match_independent_rule_engine_for_complete_games(self):
        for seed in [3,19,71]:
            game,ai = new_game(),RandomAI(seed)
            while not game.position.outcome:
                state = fast_state(game.position)
                actual = {b.bit_length()-1 for b in bits(fast_moves(state))}
                self.assertEqual(actual,set(game.rules.legal_indices(game.position)))
                action = ai.choose(game)
                expected = transition(state,1<<((action.row-1)*8+action.col-1))
                game.execute(action)
                computed = fast_state(game.position)
                self.assertEqual(expected[:2],computed[:2])
                self.assertEqual(expected[2],0 if game.position.outcome else computed[2])


class AITests(unittest.TestCase):
    def test_all_levels_return_legal_moves_without_mutating_input(self):
        game = new_game()
        before = game.summary()
        for level in [1,2,3]:
            action = AIFactory().create(level,31,iterations=16).choose(game)
            i = (action.row-1)*8+action.col-1
            self.assertIn(i,game.rules.legal_indices(game.position))
            self.assertEqual(game.summary(),before)

    def test_fixed_seed_is_reproducible(self):
        game = new_game()
        self.assertEqual(RandomAI(6).choose(game),RandomAI(6).choose(game))

    def test_mcts_tree_visits_and_children_are_real(self):
        ai = MCTSAI(42,iterations=24,rollout_depth=3)
        ai.choose(new_game())
        self.assertEqual(ai.last_search["root_visits"],24)
        self.assertEqual(ai.last_search["expanded_children"],4)
        self.assertEqual(sum(x["visits"] for x in ai.last_search["children"]),24)

    def test_endgame_solver_matches_plain_minimax(self):
        game,random_ai = new_game(),RandomAI(11)
        while game.position.board.count(0) > 5 and not game.position.outcome:
            game.execute(random_ai.choose(game))
        state,color = fast_state(game.position),int(game.position.turn)
        def brute(s):
            if not s[2]:
                return evaluate(s,color)
            values = [brute(transition(s,m)) for m in bits(fast_moves(s))]
            return max(values) if s[2] == color else min(values)
        self.assertEqual(MCTSAI(1).solve_endgame(state,color),brute(state))

    def test_heuristic_takes_immediate_gomoku_win(self):
        game = new_game("gomoku")
        for row,col in [(3,1),(8,1),(3,2),(8,3),(3,3),(8,5),(3,4),(8,7)]:
            game.execute(Action("play",row,col))
        self.assertEqual(HeuristicAI(0).choose(game),Action("play",3,5))

    def test_heuristic_blocks_gomoku_win(self):
        game = new_game("gomoku")
        for row,col in [(8,1),(1,1),(8,3),(1,2),(8,5),(1,3),(7,1),(1,4)]:
            game.execute(Action("play",row,col))
        self.assertEqual(HeuristicAI(0).choose(game),Action("play",1,5))

    def test_go_ai_returns_legal_action(self):
        game = new_game("go")
        for cls in [RandomAI,HeuristicAI]:
            action = cls(0).choose(game)
            result = game.rules.apply(game.position,action,game.seen_boards())
            self.assertIsNotNone(result)


class PlatformTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name)
        self.accounts = AccountRepository(self.path/"accounts.sqlite",iterations=1000)
        self.platform = MatchPlatform(accounts=self.accounts,seed=17,ai_iterations=12)
        self.addCleanup(self.platform.close)
        self.password = "Test-Only-123!"

    def register_login(self):
        for color,name in [("black","Alice"),("white","Bob")]:
            self.platform.register(name,self.password)
            self.platform.login(color,name,self.password)

    def test_salted_hashes_and_password_not_stored(self):
        self.accounts.register("Alice",self.password)
        self.accounts.register("Bob",self.password)
        rows = self.accounts.connection.execute("SELECT salt,verifier FROM users").fetchall()
        self.assertNotEqual(rows[0]["salt"],rows[1]["salt"])
        self.assertNotEqual(rows[0]["verifier"],rows[1]["verifier"])
        self.assertNotIn(self.password.encode(),(self.path/"accounts.sqlite").read_bytes())

    def test_duplicate_casefold_and_bad_password(self):
        self.accounts.register("Alice",self.password)
        with self.assertRaises(GameError):
            self.accounts.register("ALICE",self.password)
        with self.assertRaises(GameError):
            self.accounts.authenticate("Alice","wrong")
        self.assertEqual(self.accounts.authenticate("alice",self.password).username,"Alice")

    def test_invalid_username_and_password_length(self):
        for name,password in [("a","12345678"),("x\x1b[2J","12345678"),("Alice","short")]:
            with self.subTest(name=name),self.assertRaises(GameError):
                self.accounts.register(name,password)

    def test_same_account_cannot_occupy_both_seats(self):
        self.platform.register("Alice",self.password)
        self.platform.login("black","Alice",self.password)
        with self.assertRaises(GameError):
            self.platform.login("white","Alice",self.password)

    def test_players_cannot_change_during_match(self):
        self.register_login()
        self.platform.start("reversi",8)
        for function,args in [(self.platform.logout,("black",)),(self.platform.configure_player,("white","ai",2)),
                              (self.platform.login,("black","Alice",self.password))]:
            with self.assertRaises(GameError):
                function(*args)

    def test_result_updates_both_and_winner_once(self):
        self.register_login()
        self.platform.start("gomoku",8)
        self.platform.act(Action("resign"))
        a,b = [self.accounts.get(p.account_id) for p in self.platform.players]
        self.assertEqual((a.games,a.wins,b.games,b.wins),(1,0,1,1))
        with self.assertRaises(GameError):
            self.platform.act(Action("resign"))
        self.assertEqual(self.accounts.get(b.id).games,1)

    def test_undo_end_reverts_credit_and_refinish_counts_once(self):
        self.register_login()
        self.platform.start("go",8)
        self.platform.act(Action("resign"))
        self.platform.act(Action("undo"))
        self.assertEqual([self.accounts.get(p.account_id).games for p in self.platform.players],[0,0])
        self.platform.act(Action("resign"))
        self.assertEqual([self.accounts.get(p.account_id).games for p in self.platform.players],[1,1])

    def test_loading_and_finishing_same_record_does_not_duplicate(self):
        self.register_login()
        self.platform.start("reversi",8)
        file = self.path/"active.json"
        self.platform.save(file)
        self.platform.act(Action("resign"))
        self.platform.load(file)
        self.platform.act(Action("resign"))
        self.assertEqual([self.accounts.get(p.account_id).games for p in self.platform.players],[1,1])

    def test_loading_finished_record_neither_credits_nor_revokes_past_result(self):
        self.register_login()
        self.platform.start("reversi",8)
        self.platform.act(Action("resign"))
        file = self.path/"finished.json"
        self.platform.save(file)
        self.platform.load(file)
        self.platform.act(Action("undo"))
        self.assertEqual([self.accounts.get(p.account_id).games for p in self.platform.players],[1,1])

    def test_new_match_has_new_id_and_counts_separately(self):
        self.register_login()
        self.platform.start("gomoku",8)
        first = self.platform.session.recording_id
        self.platform.act(Action("resign"))
        self.platform.start("gomoku",8)
        self.assertNotEqual(first,self.platform.session.recording_id)
        self.platform.act(Action("resign"))
        self.assertEqual(self.accounts.get(self.platform.players[0].account_id).games,2)

    def test_database_failure_does_not_leave_half_finished_game(self):
        self.platform.start("gomoku",8)
        before = self.platform.session.summary()
        with patch.object(self.accounts,"record_result",side_effect=GameError("模拟写入失败")):
            with self.assertRaises(GameError):
                self.platform.act(Action("resign"))
        self.assertEqual(self.platform.session.summary(),before)

    def test_guest_ai_and_logged_player_share_control_interface(self):
        self.platform.configure_player("white","ai",1)
        self.platform.start("reversi",8)
        self.platform.act(Action("play",3,4))
        self.platform.step()
        self.assertEqual(self.platform.session.history_length,2)
        self.assertEqual(self.platform.player_info()[1]["label"],"AI 1级")

    def test_human_command_cannot_replace_ai_turn(self):
        self.platform.configure_player("black","ai",1)
        self.platform.start("reversi",8)
        reply = self.platform.dispatch(Command("play",(3,4)))
        self.assertFalse(reply.ok)
        self.assertEqual(self.platform.session.history_length,0)

    def test_ai_ai_auto_finishes_actual_game(self):
        self.platform.configure_player("black","ai",1)
        self.platform.configure_player("white","ai",2)
        self.platform.start("reversi",8)
        self.platform.auto(128)
        self.assertIsNotNone(self.platform.session.position.outcome)
        self.assertGreater(self.platform.session.history_length,40)

    def test_level_three_mode_validation(self):
        self.platform.configure_player("black","ai",3)
        with self.assertRaises(GameError):
            self.platform.start("go",8)
        with self.assertRaises(GameError):
            self.platform.start("reversi",10)
        self.platform.start("reversi",8)

    def test_recording_is_associated_with_logged_accounts(self):
        self.register_login()
        self.platform.start("reversi",8)
        file = self.path/"recording.json"
        self.platform.save(file)
        for p in self.platform.players:
            entries = self.accounts.recordings(p.account_id)
            self.assertEqual(entries[0]["recording_id"],self.platform.session.recording_id)
        text = file.read_text(encoding="utf-8")
        self.assertNotIn(self.password,text)
        self.assertNotIn("verifier",text)

    def test_loading_record_does_not_authenticate_other_user(self):
        self.register_login()
        self.platform.start("reversi",8)
        file = self.path/"recording.json"
        self.platform.save(file)
        other = MatchPlatform(data_directory=self.path/"other",seed=1)
        self.addCleanup(other.close)
        other.load(file)
        self.assertTrue(all(p.account_id is None for p in other.players))
        self.assertEqual(other.player_info()[0]["label"],"游客")

    def test_replay_seek_prev_and_final_are_exact(self):
        self.platform.start("reversi",8)
        self.platform.act(Action("play",3,4))
        self.platform.act(Action("undo"))
        self.platform.act(Action("play",4,3))
        file = self.path/"recording.json"
        self.platform.save(file)
        live = self.platform.session.summary()
        self.platform.start_replay(file)
        self.assertEqual(len(self.platform.replay.frames),4)
        self.platform.replay.seek(3)
        self.assertEqual(self.platform.replay.current.position,self.platform.session.position)
        self.platform.replay.seek(2)
        self.assertEqual(self.platform.replay.current.position.board.count(0),60)
        self.assertEqual(self.platform.session.summary(),live)

    def test_replay_is_read_only_and_does_not_update_stats(self):
        self.register_login()
        self.platform.start("reversi",8)
        self.platform.act(Action("resign"))
        file = self.path/"finished.json"
        self.platform.save(file)
        live = self.platform.session.summary()
        self.platform.start_replay(file)
        for cmd in [Command("undo"),Command("resign"),Command("new",("go",8)),Command("save",(str(file),))]:
            self.assertFalse(self.platform.dispatch(cmd).ok)
        self.platform.replay.seek(1)
        self.assertEqual(self.accounts.get(self.platform.players[1].account_id).wins,1)
        self.platform.dispatch(Command("replayclose"))
        self.assertEqual(self.platform.session.summary(),live)

    def test_corrupted_recording_does_not_replace_live_game(self):
        self.platform.start("reversi",8)
        before = self.platform.session
        document = self.platform.store.document(before)
        document["game"]["snapshot"]["board"][0] = 1
        file = self.path/"bad.json"
        file.write_text(json.dumps(document),encoding="utf-8")
        with self.assertRaises(GameError):
            self.platform.load(file)
        self.assertIs(self.platform.session,before)

    def test_account_data_persists_across_repository_instances(self):
        profile = self.accounts.register("Alice",self.password)
        second = AccountRepository(self.path/"accounts.sqlite",iterations=1000)
        self.addCleanup(second.close)
        self.assertEqual(second.authenticate("Alice",self.password).id,profile.id)


if __name__ == "__main__":
    unittest.main(verbosity=2)
