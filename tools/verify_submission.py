"""独立核对交付文件、录像、演示与全部强度测试棋谱；不筛选测试结果。"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from chess_platform.app_cli import ExtendedConsoleClient
from chess_platform.model import Action,GameConfig
from chess_platform.platform import MatchPlatform
from chess_platform.recordings import RecordingStore
from chess_platform.rules import GameFactory
from chess_platform.session import GameSession

TEXT = {'.py','.pyw','.ps1','.md','.txt','.json','.tex','.puml','.svg','.ps'}
MANIFEST = ROOT/'results/artifact_manifest.json'
RECEIPT = ROOT/'results/submission_verification.json'


def digest(path):
    data = path.read_bytes()
    if path.suffix.lower() in TEXT or path.name in {'.gitignore','.gitattributes'}:
        data = data.replace(b'\r\r\n',b'\n').replace(b'\r\n',b'\n')
    return hashlib.sha256(data).hexdigest()


def build_manifest():
    entries = {}
    for path in sorted(ROOT.rglob('*')):
        if not path.is_file():
            continue
        relative = path.relative_to(ROOT)
        if any(part in {'.git','__pycache__','data','local_saves','build'} for part in relative.parts):
            continue
        if path in {MANIFEST,RECEIPT} or path.suffix.lower() in {'.mp4','.wav','.sqlite','.db','.pyc'}:
            continue
        entries[relative.as_posix()] = digest(path)
    video = ROOT/'media/第二阶段演示.mp4'
    result = {'hash':'SHA-256; text line endings normalized to LF','files':entries,
              'optional_local_video':{'path':video.relative_to(ROOT).as_posix(),'sha256':digest(video)}}
    MANIFEST.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def verify_demo():
    events = json.loads((ROOT/'results/demo_trace.json').read_text(encoding='utf-8'))
    old_cwd = Path.cwd()
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        (work/'samples/recordings').mkdir(parents=True)
        platform = MatchPlatform(data_directory=work/'accounts',seed=24,ai_iterations=320)
        client = ExtendedConsoleClient(platform)
        count = 0
        try:
            os.chdir(work)
            for event in events:
                if event['source'] != 'local-client':
                    continue
                # This password belongs only to synthetic accounts in the temporary database.
                message,_ = client.handle(event['command'],'Demo-Only-2026!' if event['secret_input'] else None)
                state = json.loads(json.dumps(platform.snapshot(),ensure_ascii=False))
                assert message == event['feedback'],(event['command'],message,event['feedback'])
                assert state == event['state'],event['command']
                count += 1
        finally:
            platform.close()
            os.chdir(old_cwd)  # Windows cannot delete its current working directory.
    assert count == 121,count
    return count


def verify_benchmark():
    result = json.loads((ROOT/'results/ai_benchmark.json').read_text(encoding='utf-8'))
    assert result['ai_source_sha256'] == digest(ROOT/'chess_platform/ai.py')
    totals,protocol = {},set()
    factory = GameFactory()
    for record in result['games']:
        key = record['a_level'],record['b_level']
        protocol.add((*key,record['seed'],record['a_color']))
        game = GameSession(GameConfig('reversi',8),factory.rules_for('reversi'))
        for move in record['moves']:
            assert game.position.outcome is None
            game.execute(Action(move['type'],move.get('row',0),move.get('col',0)))
        outcome = game.position.outcome
        assert outcome is not None
        assert int(outcome.winner) == record['winner']
        assert game.position.board.count(1) == record['black_discs']
        assert game.position.board.count(2) == record['white_discs']
        actual = 'draw' if not outcome.winner else 'win' if int(outcome.winner) == record['a_color'] else 'loss'
        assert actual == record['a_result']
        totals.setdefault(key,Counter())[actual] += 1
    for summary in result['summary']:
        key = summary['a_level'],summary['b_level']
        counts = totals[key]
        assert (counts['win'],counts['draw'],counts['loss']) == (summary['wins'],summary['draws'],summary['losses'])
        for seed in range(10000,10016):
            for color in [1,2]:
                assert (*key,seed,color) in protocol
    assert len(protocol) == 64
    return len(protocol)


def verify():
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    for relative,expected in manifest['files'].items():
        assert digest(ROOT/relative) == expected,relative
    local_video = ROOT/manifest['optional_local_video']['path']
    if local_video.exists():
        assert digest(local_video) == manifest['optional_local_video']['sha256']
    store,factory = RecordingStore(),GameFactory()
    recordings = sorted((ROOT/'samples').rglob('*.json'))
    for path in recordings:
        store.load(path,factory)
    benchmark_games = verify_benchmark()
    local_commands = verify_demo()
    net = json.loads((ROOT/'results/network_processes.json').read_text(encoding='utf-8'))
    assert net['black']['final_state'] == net['white']['final_state']
    board = bytes(net['black']['final_state']['session']['position']['board'])
    assert hashlib.sha256(board).hexdigest() == net['board_sha256']
    trace = json.loads((ROOT/'results/demo_trace.json').read_text(encoding='utf-8'))
    commands = [(side,event) for side in ['black','white'] for event in net[side]['trace'] if not event['command'].startswith('save')]
    expected = [(side+': '+event['command'],event['feedback'],event['state']) for side,event in sorted(commands,key=lambda pair:pair[1]['revision'])]
    actual = [(event['command'],event['feedback'],event['state']) for event in trace if event['source'] == 'independent-network-processes']
    assert expected == actual and len(actual) == 4
    validation = json.loads((ROOT/'results/validation.json').read_text(encoding='utf-8'))
    assert validation['status'] == 'passed' and validation['unit_tests'] == validation['compatibility_unit_tests'] == 115
    for name in ['gui_smoke.json','gui_network_smoke.json']:
        assert json.loads((ROOT/'results'/name).read_text(encoding='utf-8'))['status'] == 'passed'
    video = json.loads((ROOT/'media/video_metadata.json').read_text(encoding='utf-8'))
    assert video['duration_seconds'] < 300 and not video['uploaded_by_agent']
    assert not any(Path(name).suffix.lower() in {'.db','.sqlite'} for name in manifest['files'])
    result = {'status':'passed','manifest_files':len(manifest['files']),'validated_recordings':len(recordings),
              'independently_replayed_benchmark_games':benchmark_games,'reexecuted_local_demo_commands':local_commands,
              'matched_network_demo_commands':4,'video_present_locally':local_video.exists(),
              'video_seconds':video['duration_seconds'],'video_uploaded':False}
    RECEIPT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--build-manifest',action='store_true',help='maintainer: rebuild reviewed artifact hashes before verification')
    args = parser.parse_args()
    if args.build_manifest:
        build_manifest()
    verify()
