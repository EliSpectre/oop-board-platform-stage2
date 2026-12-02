import json
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from chess_platform.accounts import AccountRepository
from chess_platform.commands import Command
from chess_platform.model import GameError
from chess_platform.network import GameTCPServer,RemotePlatform
from chess_platform.platform import MatchPlatform


class NetworkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name)
        self.accounts = AccountRepository(self.path/"accounts.sqlite",iterations=1000)
        self.platform = MatchPlatform(accounts=self.accounts,seed=2,ai_iterations=12)
        self.server = GameTCPServer(("127.0.0.1",0),self.platform)
        self.thread = threading.Thread(target=self.server.serve_forever,kwargs={"poll_interval":.01},daemon=True)
        self.thread.start()
        self.clients = []
        self.black = self.connect("black")
        self.white = self.connect("white")

    def tearDown(self):
        for client in self.clients:
            client.close()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.platform.close()
        self.temp.cleanup()

    def connect(self,seat):
        client = RemotePlatform(*self.server.server_address,seat)
        self.clients.append(client)
        return client

    def start(self):
        self.black.poll()
        reply = self.black.dispatch(Command("new",("reversi",8)))
        self.assertTrue(reply.ok,reply.message)
        self.white.poll()

    def test_duplicate_seat_rejected(self):
        with self.assertRaises(GameError):
            self.connect("black")

    def test_black_and_white_see_identical_board_after_alternating_moves(self):
        self.start()
        self.assertTrue(self.black.dispatch(Command("play",(3,4))).ok)
        self.white.poll()
        self.assertEqual(self.black.session.position,self.white.session.position)
        self.assertTrue(self.white.dispatch(Command("play",(3,3))).ok)
        self.black.poll()
        self.assertEqual(self.black.snapshot(),self.white.snapshot())

    def test_wrong_turn_rejected(self):
        self.start()
        before = self.platform.session.summary()
        reply = self.white.dispatch(Command("play",(3,4)))
        self.assertFalse(reply.ok)
        self.assertIn("未轮到",reply.message)
        self.assertEqual(self.platform.session.summary(),before)

    def test_stale_revision_rejected_and_response_synchronizes(self):
        self.start()
        self.black.dispatch(Command("play",(3,4)))
        reply = self.white.dispatch(Command("play",(3,3)))
        self.assertFalse(reply.ok)
        self.assertIn("版本",reply.message)
        self.assertEqual(self.white.revision,self.black.revision)
        self.assertTrue(self.white.dispatch(Command("play",(3,3))).ok)

    def test_cannot_change_other_seat_or_restart_as_white(self):
        for command in [Command("player",("black","ai",1)),Command("new",("go",8)),Command("restart")]:
            reply = self.white.dispatch(command)
            self.assertFalse(reply.ok)

    def test_save_downloads_to_client_and_round_trip_load(self):
        self.start()
        self.black.dispatch(Command("play",(3,4)))
        file = self.path/"client recording.json"
        self.assertTrue(self.black.dispatch(Command("save",(str(file),))).ok)
        self.assertEqual(json.loads(file.read_text(encoding="utf-8"))["version"],2)
        self.black.dispatch(Command("restart"))
        self.assertTrue(self.black.dispatch(Command("load",(str(file),))).ok)
        self.white.poll()
        self.assertEqual(self.white.session.position.at(3,4),1)

    def test_white_cannot_import_overwrite(self):
        self.start()
        file = self.path/"record.json"
        self.white.dispatch(Command("save",(str(file),)))
        self.assertFalse(self.white.dispatch(Command("load",(str(file),))).ok)

    def test_local_replay_does_not_mutate_server(self):
        self.start()
        self.black.dispatch(Command("play",(3,4)))
        file = self.path/"record.json"
        self.black.dispatch(Command("save",(str(file),)))
        before = self.platform.session.summary()
        self.assertTrue(self.black.dispatch(Command("replay",(str(file),))).ok)
        self.assertTrue(self.black.dispatch(Command("next")).ok)
        self.assertFalse(self.black.dispatch(Command("undo")).ok)
        self.assertEqual(self.platform.session.summary(),before)
        self.black.dispatch(Command("replayclose"))

    def test_challenge_login_does_not_send_password_and_updates_stats(self):
        password = "Network-Test-Only!"
        self.accounts.register("Alice",password)
        self.accounts.register("Bob",password)
        with patch.object(self.black,"request",wraps=self.black.request) as calls:
            self.assertTrue(self.black.login("black","Alice",password).ok)
        wire = json.dumps([c.args[0] for c in calls.call_args_list])
        self.assertNotIn(password,wire)
        self.assertNotIn("verifier",wire)
        self.assertTrue(self.white.login("white","Bob",password).ok)
        self.start()
        self.black.dispatch(Command("resign"))
        self.white.poll()
        self.assertEqual(self.white.player_info()[1]["label"],"Bob")
        self.assertEqual(self.white.player_info()[1]["wins"],1)
        file = self.path/"linked.json"
        self.white.dispatch(Command("save",(str(file),)))
        self.assertEqual(len(self.accounts.recordings(self.platform.players[1].account_id)),1)

    def test_failed_and_replayed_authentication_proofs_rejected(self):
        self.accounts.register("Alice","Network-Test-Only!")
        self.assertFalse(self.black.login("black","Alice","wrong-password").ok)
        with patch.object(self.black,"request",wraps=self.black.request) as calls:
            self.assertTrue(self.black.login("black","Alice","Network-Test-Only!").ok)
        finish = [c.args[0] for c in calls.call_args_list if c.args[0]["op"] == "auth_finish"][0]
        self.assertFalse(self.black.request(finish)["ok"])

    def test_reconnect_to_logged_active_seat_requires_original_account(self):
        self.accounts.register("Alice","Network-Test-Only!")
        self.black.login("black","Alice","Network-Test-Only!")
        self.start()
        self.black.close()
        self.clients.remove(self.black)
        deadline = time.monotonic()+2
        while 1 in self.server.room.claims and time.monotonic() < deadline:
            time.sleep(.01)
        other = self.connect("black")
        self.assertTrue(other.login_required)
        self.assertFalse(other.dispatch(Command("play",(3,4))).ok)
        self.assertTrue(other.login("black","Alice","Network-Test-Only!").ok)
        self.assertTrue(other.dispatch(Command("play",(3,4))).ok)

    def test_malformed_request_is_feedback_not_server_crash(self):
        raw = socket.create_connection(self.server.server_address,timeout=2)
        self.addCleanup(raw.close)
        stream = raw.makefile("rwb")
        self.addCleanup(stream.close)
        stream.write(b"not json\n")
        stream.flush()
        response = json.loads(stream.readline())
        self.assertFalse(response["ok"])
        self.black.poll()

    def test_invalid_import_does_not_change_server_state(self):
        self.start()
        before = self.platform.session.summary()
        result = self.black.request({"op":"import","revision":self.black.revision,"recording":{}})
        self.assertFalse(result["ok"])
        self.assertEqual(self.platform.session.summary(),before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
