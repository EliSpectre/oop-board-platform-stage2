"""统一AI策略；8路黑白棋用位棋盘加速UCT与残局搜索，无外部模型依赖。"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import math
import random
from .model import Action, GameError, Stone, integer

popcount = getattr(int,"bit_count",lambda value:bin(value).count("1"))


def bits(value):
    while value:
        bit = value & -value
        yield bit
        value ^= bit


def shift(value, direction):
    if direction == 1:
        return (value & 0x7f7f7f7f7f7f7f7f) << 1
    if direction == -1:
        return (value & 0xfefefefefefefefe) >> 1
    if direction == 8:
        return (value << 8) & 0xffffffffffffffff
    if direction == -8:
        return value >> 8
    if direction == 9:
        return ((value & 0x7f7f7f7f7f7f7f7f) << 9) & 0xffffffffffffffff
    if direction == 7:
        return ((value & 0xfefefefefefefefe) << 7) & 0xffffffffffffffff
    if direction == -7:
        return (value & 0x7f7f7f7f7f7f7f7f) >> 7
    return (value & 0xfefefefefefefefe) >> 9


def legal_bits(me, opponent):
    empty = ~(me|opponent) & 0xffffffffffffffff
    result = 0
    for direction in [1,-1,8,-8,9,7,-7,-9]:
        ray = shift(me,direction) & opponent
        for _ in range(5):
            ray |= shift(ray,direction) & opponent
        result |= shift(ray,direction) & empty
    return result


def flip_bits(me, opponent, move):
    flipped = 0
    for direction in [1,-1,8,-8,9,7,-7,-9]:
        ray = shift(move,direction) & opponent
        captured = 0
        while ray:
            captured |= ray
            following = shift(ray,direction)
            if following & me:
                flipped |= captured
                break
            ray = following & opponent
    return flipped


def transition(state, move):
    black,white,turn = state
    me,opponent = (black,white) if turn == 1 else (white,black)
    if move:
        flipped = flip_bits(me,opponent,move)
        assert flipped
        me,opponent = me|move|flipped,opponent & ~flipped
    black,white = (me,opponent) if turn == 1 else (opponent,me)
    other = 3-turn
    if legal_bits(opponent,me):
        return black,white,other
    if legal_bits(me,opponent):
        return black,white,turn
    return black,white,0


def fast_state(position):
    black = sum(1<<i for i,v in enumerate(position.board) if v == 1)
    white = sum(1<<i for i,v in enumerate(position.board) if v == 2)
    return black,white,int(position.turn)


def fast_moves(state):
    b,w,t = state
    return legal_bits(b,w) if t == 1 else legal_bits(w,b) if t == 2 else 0


def evaluate(state, color, strong=True):
    b,w,_ = state
    me,other = (b,w) if color == 1 else (w,b)
    empty = 64-popcount(b|w)
    if state[2] == 0:
        difference = popcount(me)-popcount(other)
        return (10000 if difference > 0 else -10000 if difference < 0 else 0)+difference
    corners = 0x8100000000000081
    score = 70*(popcount(me&corners)-popcount(other&corners))
    score += 5*(popcount(legal_bits(me,other))-popcount(legal_bits(other,me)))
    # 一级只随机；二级使用浅层位置/机动性评分，三级再加入前沿和角邻风险。
    score += (0.2 if empty > 16 else 2.0)*(popcount(me)-popcount(other))
    if strong:
        empty_bits = ~(me|other) & 0xffffffffffffffff
        frontier = 0
        for d in [1,-1,8,-8,9,7,-7,-9]:
            frontier |= shift(empty_bits,d)
        score -= 3*(popcount(me&frontier)-popcount(other&frontier))
        for corner,near in [(1,(1<<1)|(1<<8)|(1<<9)),(1<<7,(1<<6)|(1<<14)|(1<<15)),
                            (1<<56,(1<<48)|(1<<49)|(1<<57)),(1<<63,(1<<54)|(1<<55)|(1<<62))]:
            if not (b|w)&corner:
                score -= 24*(popcount(me&near)-popcount(other&near))
    return score


class AIStrategy(ABC):
    @abstractmethod
    def choose(self, session):
        pass


class RandomAI(AIStrategy):
    def __init__(self, seed=None):
        self.random = random.Random(seed)
        self.last_search = {}

    def legal_actions(self, session):
        p = session.position
        if p.outcome:
            return []
        if session.config.kind == "reversi":
            return [Action("play",i//p.size+1,i%p.size+1) for i in session.rules.legal_indices(p)]
        result = []
        for i,v in enumerate(p.board):
            if v:
                continue
            action = Action("play",i//p.size+1,i%p.size+1)
            if session.config.kind == "gomoku":
                result.append(action)
            else:
                try:
                    session.rules.place(p,action,session.seen_boards())
                    result.append(action)
                except GameError:
                    pass
        return result

    def choose(self, session):
        if session.position.outcome:
            raise GameError("棋局已结束")
        actions = self.legal_actions(session)
        if not actions or (session.config.kind == "go" and session.history_length > 2*session.config.size**2):
            return Action("pass")
        return self.random.choice(actions)


class HeuristicAI(RandomAI):
    def choose(self, session):
        p = session.position
        if session.config.kind == "reversi" and p.size == 8:
            state = fast_state(p)
            moves = list(bits(fast_moves(state)))
            if not moves:
                return Action("pass")
            self.random.shuffle(moves)
            best = max(moves,key=lambda move:evaluate(transition(state,move),int(p.turn),False))
            i = best.bit_length()-1
            return Action("play",i//8+1,i%8+1)
        actions = self.legal_actions(session)
        if not actions:
            return Action("pass")
        if session.config.kind == "gomoku":
            # 先立即获胜，再堵住对手的一手五连，否则选择邻近已有棋子的中央位置。
            for color in [p.turn,p.turn.opponent]:
                for action in actions:
                    i = (action.row-1)*p.size+action.col-1
                    board = bytearray(p.board)
                    board[i] = color
                    if session.rules.has_five(board,p.size,i,color):
                        return action
            def value(action):
                r,c = action.row-1,action.col-1
                around = sum(p.board[rr*p.size+cc] != 0 for rr in range(max(0,r-2),min(p.size,r+3)) for cc in range(max(0,c-2),min(p.size,c+3)))
                return around*5-abs(r-(p.size-1)/2)-abs(c-(p.size-1)/2)
        elif session.config.kind == "go":
            if session.history_length > 2*p.size*p.size:
                return Action("pass")
            def value(action):
                after = session.rules.place(p,action,session.seen_boards())
                return (sum(after.captures)-sum(p.captures))*10+self.random.random()
        else:
            def value(action):
                after = session.rules.apply(p,action,set())
                i = (action.row-1)*p.size+action.col-1
                corner = action.row in (1,p.size) and action.col in (1,p.size)
                return 100*corner+after.board.count(p.turn)-len(session.rules.legal_indices(after))
        return max(actions,key=value)


@dataclass
class SearchNode:
    state: tuple
    parent: object = None
    move: int = 0
    visits: int = 0
    value: float = 0.0
    children: list = field(default_factory=list)
    untried: list = field(default_factory=list)


class MCTSAI(RandomAI):
    """真正的UCT选择/扩展/模拟/回传；小残局使用带置换表的精确极小极大。"""
    def __init__(self, seed=None, iterations=320, rollout_depth=8):
        super().__init__(seed)
        self.iterations = iterations
        self.rollout_depth = rollout_depth

    def solve_endgame(self,state,root_color,alpha=-100000,beta=100000,table=None):
        table = table if table is not None else {}
        original_alpha,original_beta = alpha,beta
        if state in table:
            value,flag = table[state]
            if flag == "exact":
                return value
            if flag == "lower":
                alpha = max(alpha,value)
            else:
                beta = min(beta,value)
            if alpha >= beta:
                return value
        if not state[2]:
            return evaluate(state,root_color)
        moves = list(bits(fast_moves(state)))
        moves.sort(key=lambda m:evaluate(transition(state,m),state[2]),reverse=True)
        maximizing = state[2] == root_color
        value = -100000 if maximizing else 100000
        for move in moves:
            score = self.solve_endgame(transition(state,move),root_color,alpha,beta,table)
            value = max(value,score) if maximizing else min(value,score)
            if maximizing:
                alpha = max(alpha,value)
            else:
                beta = min(beta,value)
            if alpha >= beta:
                break
        flag = "upper" if value <= original_alpha else "lower" if value >= original_beta else "exact"
        table[state] = (value,flag)
        return value

    def choose(self,session):
        if session.config.kind != "reversi":
            raise GameError("三级MCTS仅用于黑白棋")
        p = session.position
        if p.size != 8:
            # 通用棋盘也可使用同一UCT机制，通过普通规则模拟。
            return self.choose_generic(session)
        state,root_color = fast_state(p),int(p.turn)
        moves = list(bits(fast_moves(state)))
        if not moves:
            return Action("pass")
        if 64-popcount(state[0]|state[1]) <= 9:
            table = {}
            self.random.shuffle(moves)
            best = max(moves,key=lambda m:self.solve_endgame(transition(state,m),root_color,table=table))
            self.last_search = {"algorithm":"MCTS + exact endgame", "exact_states":len(table),"iterations":0}
        else:
            root = SearchNode(state,untried=moves[:])
            self.random.shuffle(root.untried)
            for _ in range(self.iterations):
                node = root
                while not node.untried and node.children:
                    sign = 1 if node.state[2] == root_color else -1
                    node = max(node.children,key=lambda c:sign*c.value/c.visits+0.65*math.sqrt(math.log(node.visits+1)/c.visits))
                if node.untried:
                    move = node.untried.pop()
                    child_state = transition(node.state,move)
                    child = SearchNode(child_state,node,move,untried=list(bits(fast_moves(child_state))))
                    self.random.shuffle(child.untried)
                    node.children.append(child)
                    node = child
                rollout = node.state
                for _depth in range(self.rollout_depth):
                    if not rollout[2]:
                        break
                    candidates = list(bits(fast_moves(rollout)))
                    # 随机抽样少量候选再评分，既保留随机模拟也考虑角与前沿。
                    sample = self.random.sample(candidates,min(3,len(candidates)))
                    turn = rollout[2]
                    move = max(sample,key=lambda m:evaluate(transition(rollout,m),turn))
                    rollout = transition(rollout,move)
                value = evaluate(rollout,root_color)
                reward = (1.0 if value > 0 else -1.0 if value < 0 else 0) if not rollout[2] else math.tanh(value/100)
                while node:
                    node.visits += 1
                    node.value += reward
                    node = node.parent
            best = max(root.children,key=lambda c:(c.visits,c.value/c.visits)).move
            self.last_search = {"algorithm":"UCT MCTS", "iterations":self.iterations,
                                "root_visits":root.visits,"expanded_children":len(root.children),
                                "children":[{"move":c.move.bit_length()-1,"visits":c.visits,"mean":c.value/c.visits} for c in root.children]}
        i = best.bit_length()-1
        return Action("play",i//8+1,i%8+1)

    def choose_generic(self,session):
        p,rules = session.position,session.rules
        actions = self.legal_actions(session)
        if not actions:
            return Action("pass")
        visits,values = [0]*len(actions),[0.0]*len(actions)
        for iteration in range(self.iterations):
            index = iteration if iteration < len(actions) else max(range(len(actions)),key=lambda i:values[i]/visits[i]+math.sqrt(2*math.log(iteration+1)/visits[i]))
            trial = rules.apply(p,actions[index],set())
            for _ in range(self.rollout_depth):
                if trial.outcome:
                    break
                legal = rules.legal_indices(trial)
                if not legal:
                    break
                i = self.random.choice(legal)
                trial = rules.apply(trial,Action("play",i//p.size+1,i%p.size+1),set())
            value = (trial.board.count(p.turn)-trial.board.count(p.turn.opponent))/(p.size*p.size)
            visits[index] += 1
            values[index] += value
        self.last_search = {"algorithm":"root UCB Monte-Carlo","iterations":self.iterations}
        return actions[max(range(len(actions)),key=lambda i:visits[i])]


class AIFactory:
    def create(self,level,seed=None,iterations=320):
        integer(level,"AI级别",1,3)
        if level == 3:
            return MCTSAI(seed,iterations=iterations)
        return {1:RandomAI,2:HeuristicAI}[level](seed)
