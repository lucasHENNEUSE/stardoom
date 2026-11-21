from collections import deque
import pygame as pg


class PathFinding:
    """Champ de flux (BFS depuis le joueur) partagé par tous les monstres."""
    ORTHO = ((-1, 0), (0, -1), (1, 0), (0, 1))
    DIAG = ((-1, -1), (1, -1), (1, 1), (-1, 1))

    def __init__(self, game):
        self.game = game
        self.graph = {}
        self.flow_field = {}
        self.distances = {}
        self.last_update_time = 0
        self.last_goal = None
        self.get_graph()

    def get_graph(self):
        gmap = self.game.map
        walk = gmap.walkable_cells()
        step = gmap.can_step
        self.graph = {}
        # graph[cur] = cases depuis lesquelles un monstre peut rejoindre 'cur'
        # (on ne monte pas sur une marche trop haute)
        for (x, y) in walk:
            cur = (x, y)
            nodes = []
            for dx, dy in self.ORTHO:
                n = (x + dx, y + dy)
                if n in walk and step(n, cur):
                    nodes.append(n)
            for dx, dy in self.DIAG:
                n = (x + dx, y + dy)
                if n in walk and (x + dx, y) in walk and (x, y + dy) in walk and step(n, cur) \
                        and step(n, (x + dx, y)) and step(n, (x, y + dy)):
                    nodes.append(n)
            self.graph[cur] = nodes
        self.last_goal = None

    def update(self):
        if self.game.map.dirty_paths:
            self.game.map.dirty_paths = False
            self.get_graph()
        now = pg.time.get_ticks()
        goal = self.game.player.map_pos
        if goal != self.last_goal or now - self.last_update_time > 600:
            self.bfs_flow_field(goal)
            self.last_goal = goal
            self.last_update_time = now

    def get_path(self, start, goal=None):
        return self.flow_field.get(start)

    def bfs_flow_field(self, goal):
        queue = deque([goal])
        visited = {goal: None}
        dist = {goal: 0}
        npc_positions = self.game.object_handler.npc_positions
        graph = self.graph
        while queue:
            cur = queue.popleft()
            d = dist[cur] + 1
            for nxt in graph.get(cur, ()):
                if nxt not in visited:
                    visited[nxt] = cur
                    dist[nxt] = d
                    # une case occupée par un monstre n'est pas traversée : les autres contournent
                    if nxt not in npc_positions:
                        queue.append(nxt)
        self.flow_field = visited
        self.distances = dist
