from typing import Tuple, Set, Dict, List
import random
import os
import sys
import time
from collections import deque
from fol_components import Constant, Variable, Predicate, unify

# --- Tipos de Dados ---
Coord = Tuple[int, int]

# --- Input do Utilizador ---
def get_pressed_key() -> str:
    """Check if an arrow key or 'q' are pressed.
        Returns 'UP', 'DOWN', 'LEFT', 'RIGHT', 'QUIT', or None."""
    if os.name == 'nt':
        try:
            import msvcrt
            if msvcrt.kbhit():
                ch = msvcrt.getch()
                if ch in [b'\x00', b'\xe0']:
                    ch2 = msvcrt.getch()
                    if ch2 == b'H':
                        return 'UP'
                    elif ch2 == b'P':
                        return 'DOWN'
                    elif ch2 == b'M':
                        return 'RIGHT'
                    elif ch2 == b'K':
                        return 'LEFT'
                elif ch.decode('utf-8', errors='ignore').lower() == 'q':
                    return 'QUIT'
            return None
        except ImportError:
            return None
    else:
        try:
            import tty
            import termios
            import select
            
            old_settings = termios.tcgetattr(sys.stdin)
            tty.setcbreak(sys.stdin.fileno())
        
            if not select.select([sys.stdin], [], [], 0)[0]:
                return None

            ch = sys.stdin.read(1)
            
            if ch == '\x1b':
                ch2 = sys.stdin.read(1)
                if ch2 == '[':
                    ch3 = sys.stdin.read(1)
                    if ch3 == 'A':
                        return 'UP'
                    elif ch3 == 'B':
                        return 'DOWN'
                    elif ch3 == 'C':
                        return 'RIGHT'
                    elif ch3 == 'D':
                        return 'LEFT'
            elif ch.lower() == 'q':
                return 'QUIT'
            return None
        except (ImportError, AttributeError, termios.error):
            return None
        finally:
            if 'old_settings' in locals():
                termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)


"""
-----------------------------------------------------------------------------------------------------
 CLASSES DOS AGENTES (FANTASMAS)
-----------------------------------------------------------------------------------------------------
"""

class Ghost:
    """Classe base para um fantasma."""
    def __init__(self, name: str, pos: Coord):
        self.name = name
        self.pos = pos
        self.kb: Dict = {} 

    def __str__(self):
        return self.name[0]

    def get_next_action(self, env: 'Environment') -> str:
        """O "cérebro" principal do fantasma."""
        # 1. Obter percepções do ambiente
        percepts = env.get_ghost_percepts(self)
        
        # 2. Atualizar a Base de Conhecimento com as novas percepções
        self.update_kb(percepts, env)
        
        # 3. Raciocinar sobre a KB para escolher a próxima ação
        action = self.reason()
        
        return action

    def update_kb(self, percepts: Dict, env: 'Environment'):
        """Atualiza a Base de Conhecimento do fantasma."""
        raise NotImplementedError

    def reason(self) -> str:
        """Usa a Base de Conhecimento para inferir a melhor ação."""
        raise NotImplementedError

    def get_move_towards(self, target_pos: Coord) -> str:
        """Retorna a melhor ação para se mover em direção a uma coordenada."""
        if target_pos is None:
            return random.choice(['UP', 'DOWN', 'LEFT', 'RIGHT'])
            
        dx = target_pos[0] - self.pos[0]
        dy = target_pos[1] - self.pos[1]
        
        if abs(dx) > abs(dy):
            return 'RIGHT' if dx > 0 else 'LEFT'
        elif abs(dy) > 0:
            return 'DOWN' if dy > 0 else 'UP'
        else:
            return 'WAIT'



# =============================================================================================
# FANTASMA 1 : LÓGICA PROPOSICIONAL 
# =============================================================================================
"""
PROPOSIÇÕES:
    P_VISTO: (True/False) O Pac-Man está visível neste momento?
    P_JÁ_VISTO_ANTES: (True/False) O fantasma já viu o Pac-Man alguma vez?
    F_VISTO: (True/False) Existe outro fantasma visível neste momento?

INFORMAÇÃO AUXILIAR (não-proposicional):
    última_posição_vista: (x, y) ou None - Onde o Pac-Man foi visto pela última vez
    pos_fantasma_visto: (x, y) ou None - Onde está o outro fantasma detetado

REGRAS:
    REGRA 1: P_VISTO = True → Perseguir(última_posição_vista)
             "Se vejo o Pac-Man agora, movo-me na sua direção (Prioridade Máxima)"
    
    REGRA 2: P_VISTO = False ∧ P_JÁ_VISTO_ANTES = True → Ir_para(última_posição_vista)
             "Se não vejo mas tenho memória dele, vou à última posição conhecida"
    
    REGRA 3: P_VISTO = False ∧ P_JÁ_VISTO_ANTES = True ∧ Cheguei_ao_destino → Invalidar_memória
             "Se cheguei à última posição conhecida e ele não está lá, esqueço-o"
    
    REGRA 4: P_VISTO = False ∧ P_JÁ_VISTO_ANTES = False ∧ F_VISTO = True → Fugir(pos_fantasma_visto)
             "Se não casso o Pac-Man mas vejo um colega, afasto-me para não explorarmos o mesmo sítio"

    REGRA 5: P_VISTO = False ∧ P_JÁ_VISTO_ANTES = False ∧ F_VISTO = False → Mover_aleatoriamente
             "Se não há Pac-Man nem colegas por perto, exploro aleatoriamente"

COMPORTAMENTO:
    Mantém a perseguição agressiva e a memória, mas agora evita o 'agrupamento'
    de fantasmas. Se estiver em modo de exploração e vir outro fantasma, vira para o lado oposto.
"""

class PropGhostSimple(Ghost):
    """Fantasma que usa lógica proposicional com memória e é fantasmophobico."""
    
    def update_kb(self, percepts: Dict, env: 'Environment'):
        """Atualiza as proposições com base nas percepções."""
        
        # --- Atualiza perceção do PAC-MAN ---
        if percepts['pacman_seen_at']:
            self.kb['P_VISTO'] = True
            self.kb['P_JÁ_VISTO_ANTES'] = True
            self.kb['última_posição_vista'] = percepts['pacman_seen_at']
        else:
            self.kb['P_VISTO'] = False
            # Mantém memória persistente (P_JÁ_VISTO_ANTES)
        
        # --- Atualiza perceção de OUTROS FANTASMAS (Nova Lógica) ---
        # Verifica se algum outro fantasma está dentro das 'visible_cells'
        outro_fantasma_pos = None
        for ghost in env.ghosts:
            if ghost.name != self.name: # Não contar consigo próprio
                if ghost.pos in percepts['visible_cells']:
                    outro_fantasma_pos = ghost.pos
                    break # Basta ver um para querer fugir
        
        if outro_fantasma_pos:
            self.kb['F_VISTO'] = True
            self.kb['pos_fantasma_visto'] = outro_fantasma_pos
        else:
            self.kb['F_VISTO'] = False
            self.kb['pos_fantasma_visto'] = None

    def reason(self) -> str:
        """Aplica as regras de inferência para decidir a ação."""
        
        # REGRA 1: P_VISTO → Perseguir
        if self.kb.get('P_VISTO', False):
            return self.get_move_towards(self.kb['última_posição_vista'])
        
        # REGRA 2 e 3: ¬P_VISTO ∧ P_JÁ_VISTO_ANTES → Ir à última posição
        elif self.kb.get('P_JÁ_VISTO_ANTES', False):
            última_pos = self.kb.get('última_posição_vista')
            
            # REGRA 3: Invalidar memória se chegou e não viu nada
            if self.pos == última_pos:
                self.kb['P_JÁ_VISTO_ANTES'] = False
                self.kb['última_posição_vista'] = None
                # Recai para a regra seguinte no próximo tick, ou decide aleatório já
                return random.choice(['UP', 'DOWN', 'LEFT', 'RIGHT'])
            
            return self.get_move_towards(última_pos)

        # REGRA 4: ¬P_VISTO ∧ ¬P_JÁ_VISTO_ANTES ∧ F_VISTO → Fugir do colega
        elif self.kb.get('F_VISTO', False):
            other_pos = self.kb.get('pos_fantasma_visto')
            
            # Truque: Calcula a direção PARA o fantasma e inverte-a
            direction_towards = self.get_move_towards(other_pos)
            opposites = {'UP': 'DOWN', 'DOWN': 'UP', 'LEFT': 'RIGHT', 'RIGHT': 'LEFT'}
            
            # Retorna a oposta, ou aleatória se for 'WAIT'
            return opposites.get(direction_towards, random.choice(['UP', 'DOWN', 'LEFT', 'RIGHT']))
        
        # REGRA 5: ¬P_VISTO ∧ ¬P_JÁ_VISTO_ANTES ∧ ¬F_VISTO → Explorar
        else:
            return random.choice(['UP', 'DOWN', 'LEFT', 'RIGHT'])
        
# =============================================================================================
# FANTASMA 2: LÓGICA PROPOSICIONAL COM EXPLORAÇÃO INTELIGENTE
# =============================================================================================
"""
PROPOSIÇÕES:
    P_VISTO: (True/False) O Pac-Man está visível neste momento?
    P_JÁ_VISTO_ANTES: (True/False) O fantasma já viu o Pac-Man alguma vez?
    CÉLULAS_NOVAS_VISÍVEIS: (True/False) Existem células visíveis nunca visitadas?

INFORMAÇÃO AUXILIAR (não-proposicional):
    última_posição_vista: (x, y) ou None - Coordenada onde o Pac-Man foi visto pela última vez
    células_visitadas: Set[(x, y)] - Histórico de todas as células já visitadas pelo fantasma
    melhor_célula_nova: (x, y) ou None - Célula não visitada mais próxima dentre as visíveis

REGRAS:
    REGRA 1: P_VISTO = True → Irpara(última_posição_vista)
             "Se vejo o Pac-Man agora, movo-me na sua direção"
    
    REGRA 2: P_VISTO = False ∧ P_JÁ_VISTO_ANTES = True → Ir_para(última_posição_vista)
             "Se não vejo mas já vi antes, vou à última posição conhecida"
    
    REGRA 3: P_VISTO = False ∧ P_JÁ_VISTO_ANTES = True ∧ Cheguei_ao_destino → Invalidar_memória
             "Se cheguei à última posição e ele não está lá, esqueço"
    
    REGRA 4: P_VISTO = False ∧ P_JÁ_VISTO_ANTES = False ∧ CÉLULAS_NOVAS_VISÍVEIS = True 
             → Mover_para(melhor_célula_nova)
             "Se nunca vi o Pac-Man mas vejo células novas, exploro sistematicamente"
    
    REGRA 5: P_VISTO = False ∧ P_JÁ_VISTO_ANTES = False ∧ CÉLULAS_NOVAS_VISÍVEIS = False 
             → Mover_aleatoriamente
             "Se não vejo nada novo, movo-me aleatoriamente até encontrar área inexplorada"

COMPORTAMENTO:
    Este fantasma demonstra EXPLORAÇÃO SISTEMÁTICA combinada com MANUTENÇÃO DE CRENÇAS.
    Diferente do Fantasma 1 (que se move aleatoriamente antes de ver o Pac-Man), este
    fantasma mantém um mapa mental das células visitadas e prioriza exploração de
    territórios desconhecidos. Após ver o Pac-Man, comporta-se como o Fantasma 1.
    
"""
class PropGhostBelief(Ghost):
    """Fantasma que usa lógica proposicional com exploração inteligente."""
    
    def __init__(self, name: str, pos: Coord):
        super().__init__(name, pos)
        # Inicializa o conjunto de células visitadas com a posição inicial
        self.kb['células_visitadas'] = {pos}
    
    def update_kb(self, percepts: Dict, env: 'Environment'):
        """Atualiza as proposições com base nas percepções."""
        
        # Marca a posição atual como visitada
        self.kb['células_visitadas'].add(self.pos)
        
        if percepts['pacman_seen_at']:
            self.kb['P_VISTO'] = True
            self.kb['P_JÁ_VISTO_ANTES'] = True  
            self.kb['última_posição_vista'] = percepts['pacman_seen_at']
        else:
            self.kb['P_VISTO'] = False
        
        # Verifica se há células visíveis nunca visitadas
        celulas_visitadas = self.kb['células_visitadas']
        celulas_visíveis = percepts['visible_cells']
        
        # Filtra células visíveis que nunca foram visitadas
        celulas_novas = [cell for cell in celulas_visíveis if cell not in celulas_visitadas]
        
        # Atualiza proposição CÉLULAS_NOVAS_VISÍVEIS
        if celulas_novas:
            self.kb['CÉLULAS_NOVAS_VISÍVEIS'] = True
            
            # Escolhe a célula não visitada mais próxima
            # Calcula distância Manhattan para cada célula nova
            self.kb['melhor_célula_nova'] = min(
                celulas_novas,
                key=lambda c: abs(c[0] - self.pos[0]) + abs(c[1] - self.pos[1])
            )
        else:
            self.kb['CÉLULAS_NOVAS_VISÍVEIS'] = False
            self.kb['melhor_célula_nova'] = None

    def reason(self) -> str:
        """Aplica as regras de inferência para decidir a ação."""
        
        # REGRA 1: P_VISTO → Perseguir
        if self.kb.get('P_VISTO', False):
            return self.get_move_towards(self.kb['última_posição_vista'])
        
        # REGRA 2 e 3: ¬P_VISTO ∧ P_JÁ_VISTO_ANTES → Ir à última posição
        elif self.kb.get('P_JÁ_VISTO_ANTES', False):
            última_pos = self.kb.get('última_posição_vista')
            
            # REGRA 3: Se chegou ao destino e Pac-Man não está lá, invalida a crença
            if self.pos == última_pos:
                self.kb['P_JÁ_VISTO_ANTES'] = False
                self.kb['última_posição_vista'] = None
                return random.choice(['UP', 'DOWN', 'LEFT', 'RIGHT'])
            
            # Continua a ir para a última posição conhecida
            return self.get_move_towards(última_pos)
        
        # REGRA 4: ¬P_JÁ_VISTO_ANTES ∧ CÉLULAS_NOVAS_VISÍVEIS → Explorar célula nova
        elif self.kb.get('CÉLULAS_NOVAS_VISÍVEIS', False):
            melhor_célula = self.kb.get('melhor_célula_nova')
            if melhor_célula:
                return self.get_move_towards(melhor_célula)
        
        # REGRA 5: ¬P_JÁ_VISTO_ANTES ∧ ¬CÉLULAS_NOVAS_VISÍVEIS → Explorar aleatoriamente
        return random.choice(['UP', 'DOWN', 'LEFT', 'RIGHT'])


# =============================================================================================
# FANTASMA 3: FOL 
# =============================================================================================

"""
1. CONSTANTES :

   - C_Pacman = Constant('Pacman')
   - C_Trail  = Constant('Trail')
   - C_Pos    = Constant((x, y))

2. VARIÁVEIS :

   - X = Variable('Target')

3. PREDICADOS :

   A. IsAt(Agente, Lugar)
      - Significado: "O Agente está no Lugar."
      - Exemplo: IsAt('Pacman', (10, 15))
      - Código: Predicate(Constant('Pacman'), Constant((10, 15)))

   B. IsTrail(Lugar)
      - "O Lugar é um rastro (célula vazia não visitada)."
      - Exemplo: IsTrail((10, 16))

4. QUANTIFICADORES E INFERÊNCIA:

   A. Query:      
      ∃x : IsAt('Pacman', x) ?
      "Existe algum x tal que o Pacman esteja em x?"

   B. Dedução:
      ∀c (Visivel(c) ∧ Vazio(c) ∧ !Visitado(c)) => IsTrail(c)
      "Para toda a célula c, se é visível, vazia e nova, então É UM RASTRO."
      
=============================================================================================
"""
class FOLGhost(Ghost):
    """
    Fantasma que usa o motor de inferência (unify) para decidir ações.
    Usa 'visible_empty' dos percepts para deduzir o rastro do Pac-Man.
    """
    def __init__(self, name: str, pos: Coord):
        super().__init__(name, pos)
        # Memória de curto prazo para evitar voltar para trás num rastro
        self.kb['memoria_recente'] = deque(maxlen=10)
        self.kb['memoria_recente'].append(pos)
        # Base de Factos FOL (renovada a cada frame)
        self.kb['fol_facts'] = []

    def update_kb(self, percepts: Dict, env: 'Environment'):
        """Transforma os percepts em Factos Lógicos (Predicados)."""
        
        # 1. Atualizar memória temporal
        if self.pos not in self.kb['memoria_recente']:
            self.kb['memoria_recente'].append(self.pos)

        # 2. Reset aos factos 
        self.kb['fol_facts'] = []
        facts = self.kb['fol_facts']

        # --- CONSTRUÇÃO DA BASE DE FACTOS ---
        
        # A. Facto: Pac-Man Visível
        if percepts['pacman_seen_at']:
            # Ex: IsAt('Pacman', (x, y))
            facts.append(Predicate(Constant('Pacman'), Constant(percepts['pacman_seen_at'])))

        # B. Facto: Rastros 
        for cell in percepts['visible_empty']:
            
            if cell not in self.kb['memoria_recente']:
                facts.append(Predicate(Constant('Trail'), Constant(cell)))

    def reason(self) -> str:
        facts = self.kb['fol_facts']
        var_target = Variable('Target') 

        # ------------------------------------------------------------------
        # PRIORIDADE 1: ONDE ESTÁ O PAC-MAN?
        # Query: IsAt('Pacman', Target)?
        # ------------------------------------------------------------------
        query_pacman = Predicate(Constant('Pacman'), var_target)
        
        for fact in facts:
            result = unify(query_pacman, fact)
            if result is not None:
    
                target_pos = result[var_target].value
                self.kb['memoria_recente'].clear() # esquece memória quando encontra pacman
                return self.get_move_towards(target_pos)

        # ------------------------------------------------------------------
        # PRIORIDADE 2: EXISTE ALGUM RASTRO?
        # Query: IsTrail(Target)?
        # ------------------------------------------------------------------
        query_trail = Predicate(Constant('Trail'), var_target)
        possiveis_rastros = []
        
        for fact in facts:
            result = unify(query_trail, fact)
            if result is not None:
                target_pos = result[var_target].value
                possiveis_rastros.append(target_pos)
        
        if possiveis_rastros:
            target = random.choice(possiveis_rastros)
            return self.get_move_towards(target)

        # ------------------------------------------------------------------
        # PRIORIDADE 3: ALEATÓRIO 
        # ------------------------------------------------------------------
        return random.choice(['UP', 'DOWN', 'LEFT', 'RIGHT'])

"""
-----------------------------------------------------------------------------------------------------
 CLASSE DO AMBIENTE (O JOGO)
-----------------------------------------------------------------------------------------------------
"""

class Environment:
    """Grid representando o game environment."""
    def __init__(
            self,
            w: int,
            h: int,
            walls: Set[Coord],
            pellets: Set[Coord],
            pacman_start_pos: Coord,
            ghost_start_pos_list: List[Coord]
            ):
        
        self.w, self.h = w, h
        self.walls: Set[Coord] = set(walls or set())
        self.pellets: Set[Coord] = set(pellets or set())
        
        self.pacman_start_pos: Coord = pacman_start_pos
        self.pacman_pos: Coord = pacman_start_pos
        
        self.time: int = 0
        self.finished: bool = False
        self.win: bool = False
        
        self.lives: int = 3 
        self.score: int = 0  

        self.ghosts: List[Ghost] = [
            PropGhostSimple("1ghost", ghost_start_pos_list[0]), 
            PropGhostBelief("2ghost", ghost_start_pos_list[1]), 
            FOLGhost("3ghost", ghost_start_pos_list[2]) 
        ]

    def in_bounds(self, c: Coord) -> bool:
        """Return True if coordinate c is within grid bounds."""
        x, y = c
        return 0 <= x < self.w and 0 <= y < self.h

    def blocked(self, c: Coord) -> bool:
        """Return True if coordinate c is blocked by walls or bounds."""
        return (not self.in_bounds(c)) or (c in self.walls)

    def get_ghost_percepts(self, ghost: Ghost) -> Dict:
        """
        Simula os sensores do fantasma. 
        Retorna dicionário com:
        - 'pacman_seen_at': Coord ou None
        - 'visible_cells': Lista de todas as células acessíveis (com ou sem comida)
        - 'visible_pellets': Lista de células visíveis QUE TÊM COMIDA
        - 'visible_empty': Lista de células visíveis QUE ESTÃO VAZIAS
        """
        percepts = {
            'pacman_seen_at': None, 
            'visible_cells': [],
            'visible_pellets': [], 
            'visible_empty': []    
        }
        
        pac_pos = self.pacman_pos
        directions = [(1, 0), (-1, 0), (0, 1), (0, -1)] 
        
        for dx, dy in directions:
            for i in range(1, 5): 
                x, y = ghost.pos[0] + dx * i, ghost.pos[1] + dy * i
                cell = (x, y)
                
                if self.blocked(cell):
                    break 
                
                percepts['visible_cells'].append(cell)
                
                if cell in self.pellets:
                    percepts['visible_pellets'].append(cell)
                else:
                    percepts['visible_empty'].append(cell) # Rastro!
                
                # Verifica Pac-Man
                if cell == pac_pos:
                    percepts['pacman_seen_at'] = cell

        
        return percepts

    def step_pacman(self, action: str):
        """Avança o Pac-Man um passo."""
        if self.finished:
            return
        
        self.time += 1

        moves = {'RIGHT': (1, 0), 'LEFT': (-1, 0), 'DOWN': (0, 1), 'UP': (0, -1), 'WAIT': (0, 0)}
        if action in moves:
            dx, dy = moves[action]
            nx, ny = self.pacman_pos[0] + dx, self.pacman_pos[1] + dy
            if not self.blocked((nx, ny)):
                self.pacman_pos = (nx, ny)

        if self.pacman_pos in self.pellets:
            self.pellets.remove(self.pacman_pos)
            self.score += 10  

        if len(self.pellets) == 0:
            self.finished = True
            self.win = True

    def step_ghost(self, ghost: Ghost, action: str):
        """Avança um fantasma um passo."""
        if self.finished:
            return

        moves = {'RIGHT': (1, 0), 'LEFT': (-1, 0), 'DOWN': (0, 1), 'UP': (0, -1), 'WAIT': (0, 0)}
        if action in moves:
            dx, dy = moves[action]
            nx, ny = ghost.pos[0] + dx, ghost.pos[1] + dy
            if not self.blocked((nx, ny)):
                ghost.pos = (nx, ny)

    def check_collisions(self):
        """Verifica se Pac-Man colidiu com algum fantasma."""
        if self.finished:
            return
            
        for ghost in self.ghosts:
            if self.pacman_pos == ghost.pos:
                self.lives -= 1
                
                if self.lives <= 0:
                    self.finished = True 
                    self.win = False
                else:
                    self.pacman_pos = self.pacman_start_pos
                break 

    def render(self) -> str:
        """Return a multi-line string visualization of the grid."""
        ghost_map = {g.pos: str(g) for g in self.ghosts}
        
        buf: List[str] = []
        status_line = f"t={self.time} | score={self.score} | lives={self.lives} | pellets={len(self.pellets)}"
        buf.append(status_line)

        for y in range(self.h):
            row = []
            for x in range(self.w):
                c = (x, y)
                if c == self.pacman_pos:
                    ch = 'P'
                elif c in ghost_map:
                    ch = ghost_map[c]
                elif c in self.walls:
                    ch = '#'
                elif c in self.pellets:
                    ch = '.'
                else:
                    ch = ' '
                row.append(ch)
            buf.append(''.join(row))

        if self.finished:
            if self.win:
                buf.append("PARABÉNS, GANHASTE!")
            else:
                buf.append("GAME OVER!")

        return '\n'.join(buf)


def generate_maze(
    w: int,
    h: int,
    wall_density: float = 0.15,
    pellet_density: float = 1.0
) -> Tuple[Set[Coord], Set[Coord], Coord, List[Coord]]:
    """Generate walls, pellets, and start positions."""
    rng = random.Random()
    all_positions = [(x, y) for y in range(0, h) for x in range(0, w)]
    
    k_walls = int(wall_density * len(all_positions))
    walls = set(rng.sample(all_positions, k_walls)) if k_walls > 0 else set()

    pacman_start = (w // 2, h // 2)
    walls.discard(pacman_start)
    
    free_cells = [c for c in all_positions if c not in walls]

    ghost_starts = []
    corners = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
    rng.shuffle(corners)
    for corner in corners:
        if corner in free_cells and corner != pacman_start:
            ghost_starts.append(corner)
            free_cells.remove(corner)
    
    while len(ghost_starts) < 3 and free_cells:
        pos = rng.choice(free_cells)
        if pos != pacman_start:
            ghost_starts.append(pos)
            free_cells.remove(pos)
            
    if len(ghost_starts) < 3:
        ghost_starts += [ (0,0) ] * (3 - len(ghost_starts))

    k_pellets = max(1, int(pellet_density * len(free_cells)))
    pellets = set(rng.sample(free_cells, k_pellets)) if k_pellets > 0 else set()
    pellets.discard(pacman_start)
    for gs in ghost_starts:
        pellets.discard(gs)

    return walls, pellets, pacman_start, ghost_starts


def run_game(
    env: Environment,
    max_steps: int = 500,
    sleep_s: float = 0.2
):
    """Run the Pac-Man game with keyboard controls."""
    pacman_action = "WAIT"
    
    try:
        for _ in range(max_steps):
            if env.finished:
                break

            key = get_pressed_key()
            if key == 'QUIT':
                break
            if key is not None:
                pacman_action = key

            env.step_pacman(pacman_action)
            
            if env.finished:
                break
                
            for ghost in env.ghosts:
                ghost_action = ghost.get_next_action(env)
                env.step_ghost(ghost, ghost_action)
            
            env.check_collisions()

            os.system('cls' if os.name == 'nt' else 'clear')
            print(env.render())
            
            time.sleep(sleep_s)
    
    finally:
        if os.name != 'nt' and 'old_settings' in locals() and old_settings is not None:
            import termios
            termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)

    os.system('cls' if os.name == 'nt' else 'clear')
    print(env.render())


def run_pacman():
    """Game entry point."""
    width, height = 20, 15
    walls, pellets, pacman_start, ghost_starts = generate_maze(
        w=width, h=height, wall_density=0.2, pellet_density=1.0
    )
    
    if len(ghost_starts) < 3:
        print("Erro: Não foi possível gerar posições suficientes para os fantasmas.")
        return

    env = Environment(
        width, height,
        walls=walls,
        pellets=pellets,
        pacman_start_pos=pacman_start,
        ghost_start_pos_list=ghost_starts
    )

    run_game(env)


if __name__ == "__main__":
    run_pacman()