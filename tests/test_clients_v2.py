import io
from pathlib import Path
import tempfile
import unittest
from chess_platform.accounts import AccountRepository
from chess_platform.app_cli import ExtendedConsoleClient
from chess_platform.commands_v2 import ExtendedCommandParser
from chess_platform.model import GameError
from chess_platform.platform import MatchPlatform


class ExtendedClientTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.platform = MatchPlatform(accounts=AccountRepository(Path(self.temp.name)/"accounts.sqlite",iterations=1000),seed=5,ai_iterations=16)
        self.addCleanup(self.platform.close)
        self.client = ExtendedConsoleClient(self.platform)

    def test_password_is_read_separately_and_not_printed(self):
        source = io.StringIO("register Alice\nScript-Test-Only!\nlogin black Alice\nScript-Test-Only!\nnew reversi 8\nhints off\nquit\n")
        output = io.StringIO()
        self.client.run(source,output)
        self.assertNotIn("Script-Test-Only!",output.getvalue())
        self.assertIn("Alice",output.getvalue())
        self.assertIn("对局0 胜0",output.getvalue())

    def test_human_ai_replies_automatically(self):
        self.client.handle("player white ai 1")
        self.client.handle("new reversi 8")
        self.client.handle("play 3 4")
        self.assertEqual(self.platform.session.history_length,2)

    def test_ai_black_can_start_before_human_white(self):
        self.client.handle("player black ai 1")
        self.client.handle("new reversi 8")
        self.assertEqual(self.platform.session.history_length,1)
        self.assertEqual(self.platform.session.position.turn,2)

    def test_ai_ai_automatic_match(self):
        self.client.handle("player black ai 2")
        self.client.handle("player white ai 1")
        self.client.handle("new reversi 8")
        message,_ = self.client.handle("auto 128")
        self.assertIsNotNone(self.platform.session.position.outcome)
        self.assertIn("获胜",message)

    def test_extended_parser_rejects_bad_syntax(self):
        parser = ExtendedCommandParser()
        for line in ["player red ai 2","player black ai x","login black","register A B",
                     "seek text","next 1","auto xyz","step 3","replay"]:
            with self.subTest(line=line),self.assertRaises(GameError):
                parser.parse(line)

    def test_replay_mode_and_exit_feedback(self):
        self.client.handle("new reversi 8")
        self.client.handle("play 3 4")
        file = Path(self.temp.name)/"record.json"
        self.client.handle(f'save "{file.as_posix()}"')
        self.client.handle(f'replay "{file.as_posix()}"')
        self.client.handle("next")
        self.assertIn("只读回放",self.client.render())
        self.assertIn("错误",self.client.handle("play 1 1")[0])
        self.client.handle("replayclose")
        self.assertIsNone(self.platform.replay)


if __name__ == "__main__":
    unittest.main(verbosity=2)
