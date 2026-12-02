"""固定种子、双方交换颜色的真实完整对局，不挑选或删去失败棋局。"""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from chess_platform.ai import AIFactory
from chess_platform.model import GameConfig
from chess_platform.rules import GameFactory
from chess_platform.session import GameSession


def wilson(wins,total):
    z = 1.959963984540054
    p = wins/total
    middle = (p+z*z/(2*total))/(1+z*z/total)
    radius = z*math.sqrt(p*(1-p)/total+z*z/(4*total*total))/(1+z*z/total)
    return [middle-radius,middle+radius]


def game(a,b,a_color,seed,iterations):
    strategies = {a_color:AIFactory().create(a,seed*101+17,iterations),
                  3-a_color:AIFactory().create(b,seed*101+37,iterations)}
    config = GameConfig("reversi",8)
    session = GameSession(config,GameFactory().rules_for("reversi"))
    start = time.perf_counter()
    moves = []
    while not session.position.outcome:
        turn = int(session.position.turn)
        action = strategies[turn].choose(session)
        session.execute(action)
        moves.append(action.to_dict())
        assert len(moves) <= 64
    o = session.position.outcome
    return {"a_level":a,"b_level":b,"a_color":a_color,"seed":seed,"winner":int(o.winner),
            "a_result":"win" if o.winner == a_color else "draw" if not o.winner else "loss",
            "black_discs":int(o.black_score),"white_discs":int(o.white_score),
            "seconds":time.perf_counter()-start,"moves":moves}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pairs",type=int,default=16)
    parser.add_argument("--seed",type=int,default=10000)
    parser.add_argument("--iterations",type=int,default=320)
    parser.add_argument("--output",type=Path,default=ROOT/"results/ai_benchmark.json")
    args = parser.parse_args()
    summaries,records = [],[]
    for a,b in [(2,1),(3,2)]:
        group = []
        for seed in range(args.seed,args.seed+args.pairs):
            for color in [1,2]:
                result = game(a,b,color,seed,args.iterations)
                group.append(result)
                records.append(result)
                print(f"L{a}-L{b} seed={seed} color={color} {result['a_result']} {result['black_discs']}:{result['white_discs']} {result['seconds']:.2f}s",flush=True)
        wins = sum(g["a_result"] == "win" for g in group)
        draws = sum(g["a_result"] == "draw" for g in group)
        summaries.append({"a_level":a,"b_level":b,"games":len(group),"wins":wins,"draws":draws,
                          "losses":len(group)-wins-draws,"win_rate":wins/len(group),
                          "decisive_win_wilson_95":wilson(wins,len(group)),
                          "mean_game_seconds":sum(g["seconds"] for g in group)/len(group)})
    output = {"protocol":"all fixed seeds, each color, complete legal games; no omitted results",
              "seed_start":args.seed,"seed_pairs":args.pairs,"mcts_iterations":args.iterations,
              "ai_source_sha256":sha256((ROOT/"chess_platform/ai.py").read_bytes()).hexdigest(),
              "summary":summaries,"games":records}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(output,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(summaries,indent=2))


if __name__ == "__main__":
    main()
