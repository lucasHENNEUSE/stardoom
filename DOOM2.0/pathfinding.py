from collections import deque
import pygame as pg


class PathFinding:
    def __init__(self, game):
        self.game = game
        self.map = game.map.mini_map
        self.ways = [-1, 0], [0, -1], [1, 0], [0, 1], [-1, -1], [1, -1], [1, 1], [-1, 1]
        self.graph = {}
        self.get_graph()
        self.flow_field = {}
        self.last_update_time = 0

    def update(self):
        # Calcule le chemin moins souvent (ex: 400 ms) pour soulager énormément le CPU
        now = pg.time.get_ticks()
        if now - self.last_update_time > 400:
            self.bfs_flow_field(self.game.player.map_pos)
            self.last_update_time = now

    def get_path(self, start, goal):
        # On ignore 'goal' car le flow_field cible déjà automatiquement le joueur
        return self.flow_field.get(start)

    def bfs_flow_field(self, goal):
        queue = deque([goal])
        visited = {goal: None}
        npc_positions = self.game.object_handler.npc_positions

        while queue:
            cur_node = queue.popleft()
            next_nodes = self.graph.get(cur_node, [])

            for next_node in next_nodes:
                if next_node not in visited:
                    visited[next_node] = cur_node
                    # On n'ajoute pas les cases contenant un NPC pour forcer les autres à les contourner
                    if next_node not in npc_positions:
                        queue.append(next_node)
        self.flow_field = visited

    def get_next_nodes(self, x, y):
        return [(x + dx, y + dy) for dx, dy in self.ways if (x + dx, y + dy) not in self.game.map.world_map]

    def get_graph(self):
        for y, row in enumerate(self.map):
            for x, col in enumerate(row):
                if not col:
                    self.graph[(x, y)] = self.graph.get((x, y), []) + self.get_next_nodes(x, y)