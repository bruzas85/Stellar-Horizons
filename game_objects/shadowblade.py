# game_objects/shadowblade.py
# Корабль ShadowBlade — перемещается по сектору как разведчик (ScoutShip):
# патрулирование по комнате (PICK_NEW → SEEK → ARRIVE → LOITER), плавный
# поворот к цели, разгон/трение, облёт астероидов и отскок от них.
# Дополнительно, уклоняясь от астероидов, корабль делает небольшой визуальный
# крен вправо/влево (bank) в сторону уклонения.
#
# Спрайты (assets/ships/debris/):
#   ShadowBlade.png                  — корпус (64x64), нос смотрит вверх
#   ShadowBlade_engine_glow_00..03   — 4 кадра анимации свечения двигателей (64x64)
# Свечение совпадает по рамке с корпусом (нарисовано внизу кадра), поэтому
# рисуются оба спрайта с общим центром, свечение — под корпусом.
import os
import math
import random
import pygame

from config import SHIP_ACCELERATION, SHIP_FRICTION

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ASSETS_DIR = os.path.join(_BASE, "assets", "ships", "debris")

SHIP_SPRITE_FILE = "ShadowBlade.png"
GLOW_SPRITE_FILES = [
    "ShadowBlade_engine_glow_00.png",
    "ShadowBlade_engine_glow_01.png",
    "ShadowBlade_engine_glow_02.png",
    "ShadowBlade_engine_glow_03.png",
]
GLOW_FRAME_MS = 120.0  # мс на кадр анимации свечения (как у Эсминца)

# --- Движение (как у разведчика ScoutShip) ---
MAX_SPEED = 7.0                # скорость патрулирования (как у разведчика)
MAX_ANGULAR_VELOCITY = 3.0     # макс. угловая скорость (как у игрока/разведчика)
TURN_ACCELERATION = 0.2        # ускорение поворота
PATROL_SPEED_MULT = 1.0        # множитель скорости в патруле
COLLISION_FORCE = 8.0          # сила толчка астероида при столкновении

# --- Облёт препятствий ---
OBSTACLE_SCAN_RANGE = 450      # на какой дистанции «видит» астероиды
AVOIDANCE_DECAY = 0.90         # скорость возврата к курсу после обхода

# --- Крупные астероиды (> 32px) ближе 200px: замедление и поиск обхода ---
LARGE_ASTEROID_SIZE = 32                # «крупный» — астероид size_px > 32
LARGE_ASTEROID_DANGER_DIST = 200.0      # дистанция сближения (px)
LARGE_ASTEROID_SLOW_FACTOR = 0.45       # минимальный множитель скорости вплотную
AVOID_CLEARANCE_TURN = 60.0             # угол-кандидат поворота для обхода (град)
AVOID_CLEARANCE_LOOKAHEAD = 240.0       # на сколько вперёд проверяем свободу пути
AVOID_CLEARANCE_STEPS = 8               # число точек проверки траектории

# --- Крен (bank) при уклонении ---
ROLL_MAX_DEG = 14.0            # максимальный угол крена (градусы, «небольшой»)
ROLL_RESPONSE = 0.18           # плавность изменения крена за кадр


def _load_sprite(fname):
    """Загружает спрайт из assets/ships/debris (или None, если файла нет)."""
    path = os.path.join(_ASSETS_DIR, fname)
    try:
        return pygame.image.load(path).convert_alpha()
    except Exception:
        return None


class ShadowBlade:
    """Корабль ShadowBlade с патрульным движением и креном при уклонении."""

    def __init__(self, x, y, room_left=0, room_top=0,
                 room_right=4000, room_bottom=4000):
        self.x = float(x)
        self.y = float(y)
        self.angle = 0.0
        self.velocity = pygame.math.Vector2(0, 0)
        self.angular_velocity = 0.0

        # Физика (как у разведчика)
        self.max_speed = MAX_SPEED
        self.patrol_speed_mult = PATROL_SPEED_MULT
        self.max_angular_velocity = MAX_ANGULAR_VELOCITY
        self.turn_acceleration = TURN_ACCELERATION
        self.collision_force = COLLISION_FORCE

        # Границы комнаты (абсолютные мировые координаты)
        self.room_left = int(room_left)
        self.room_top = int(room_top)
        self.room_right = int(room_right)
        self.room_bottom = int(room_bottom)

        # Состояние патруля
        self.state = 'PICK_NEW'
        self.target_pos = None
        self.loiter_timer = 0
        self.loiter_duration = 2500  # мс

        # Облёт препятствий
        self.obstacle_scan_range = OBSTACLE_SCAN_RANGE
        self.avoidance_angle = 0.0
        self.avoidance_direction = 1
        self.avoidance_decay = AVOIDANCE_DECAY

        # Крен (визуальный, градусы; + — вправо, − — влево)
        self.roll = 0.0

        # Множитель скорости рядом с крупными астероидами (>32px, ближе 200px):
        # 1.0 — опасности рядом нет, ниже — замедление.
        self.speed_factor = 1.0

        self.is_thrusting = False
        self.sector = None       # ссылка на сектор (для проверки астероидов)
        self.is_destroyed = False

        # Спрайты
        self.sprite = _load_sprite(SHIP_SPRITE_FILE)
        self.glow_sprites = [_load_sprite(f) for f in GLOW_SPRITE_FILES]
        self.glow_index = 0
        self.glow_anim_timer = 0

        # Прямоугольник коллизии (по размеру спрайта)
        self.rect = pygame.Rect(0, 0, 64, 64)
        self._update_rect()

    def set_sector(self, sector):
        """Привязывает сектор, чтобы корабль «видел» астероиды."""
        self.sector = sector

    # ------------------------------------------------------------------
    # Патрулирование
    # ------------------------------------------------------------------
    def pick_new_target(self):
        """Выбирает новую точку патрулирования в пределах комнаты."""
        margin = 400
        min_dist = 500
        for _ in range(20):
            tx = random.randint(self.room_left + margin, self.room_right - margin)
            ty = random.randint(self.room_top + margin, self.room_bottom - margin)
            dist_sq = (tx - self.x) ** 2 + (ty - self.y) ** 2
            if dist_sq >= min_dist ** 2:
                self.target_pos = pygame.math.Vector2(tx, ty)
                self.state = 'SEEK'
                return
        tx = random.randint(self.room_left + margin, self.room_right - margin)
        ty = random.randint(self.room_top + margin, self.room_bottom - margin)
        self.target_pos = pygame.math.Vector2(tx, ty)
        self.state = 'SEEK'

    def rotate_towards(self, target_angle):
        """Плавный поворот к целевому углу (как у разведчика)."""
        diff = target_angle - self.angle
        while diff > 180:
            diff -= 360
        while diff < -180:
            diff += 360

        target_angular = math.copysign(self.max_angular_velocity, diff)

        if abs(self.angular_velocity - target_angular) < self.turn_acceleration:
            self.angular_velocity = target_angular
        else:
            if self.angular_velocity < target_angular:
                self.angular_velocity += self.turn_acceleration
            else:
                self.angular_velocity -= self.turn_acceleration

    # ------------------------------------------------------------------
    # Крупные астероиды (> 32px): замедление и поиск пути обхода
    # ------------------------------------------------------------------
    @staticmethod
    def _ast_radius(ast):
        """Радиус астероида (половина его габарита)."""
        try:
            return max(ast.rect.width, ast.rect.height) / 2.0
        except Exception:
            return getattr(ast, 'size_px', 32) / 2.0

    def _large_asteroids(self):
        """Крупные астероиды (size_px > 32) в текущем секторе."""
        if self.sector is None or not getattr(self.sector, 'asteroids', None):
            return
        for ast in self.sector.asteroids:
            if getattr(ast, 'marked_for_removal', False):
                continue
            if getattr(ast, 'size_px', 0) <= LARGE_ASTEROID_SIZE:
                continue
            yield ast

    def _nearest_large_asteroid(self):
        """Ближайший крупный астероид (distance от центра) или (None, None)."""
        best_ast = None
        best_dist = None
        for ast in self._large_asteroids():
            d = math.hypot(ast.x - self.x, ast.y - self.y)
            if best_dist is None or d < best_dist:
                best_ast, best_dist = ast, d
        return best_ast, best_dist

    def _speed_factor(self):
        """Множитель скорости: снижается при сближении с крупным астероидом
        (>32px) ближе 200px; плавно от 1.0 на границе до ~0.45 вплотную."""
        ast, dist = self._nearest_large_asteroid()
        if ast is None or dist is None or dist >= LARGE_ASTEROID_DANGER_DIST:
            return 1.0
        t = max(0.0, dist) / LARGE_ASTEROID_DANGER_DIST
        return LARGE_ASTEROID_SLOW_FACTOR + \
            (1.0 - LARGE_ASTEROID_SLOW_FACTOR) * t

    def _path_clearance(self, angle_deg):
        """Свобода пути по направлению angle_deg.

        Сэмплирует точки вперёд по лучу и считает минимальный зазор от точки до
        края астероида (расстояние до центра минус радиус). Чем больше — тем
        свободнее путь."""
        rad = math.radians(angle_deg)
        dx = math.cos(rad)
        dy = math.sin(rad)
        min_clear = AVOID_CLEARANCE_LOOKAHEAD
        asteroids = []
        if self.sector is not None and getattr(self.sector, 'asteroids', None):
            asteroids = [a for a in self.sector.asteroids
                         if not getattr(a, 'marked_for_removal', False)]
        for i in range(1, AVOID_CLEARANCE_STEPS + 1):
            t = AVOID_CLEARANCE_LOOKAHEAD * i / AVOID_CLEARANCE_STEPS
            px = self.x + dx * t
            py = self.y + dy * t
            for ast in asteroids:
                d = math.hypot(ast.x - px, ast.y - py) - self._ast_radius(ast)
                if d < min_clear:
                    min_clear = d
        return min_clear

    def _choose_avoid_side(self, ast):
        """Выбирает сторону обхода крупного астероида: +1 вправо, -1 влево.

        Оценивает зазор по кандидатным направлениям (поворот на ±60° от
        текущего курса) и выбирает ту сторону, где путь свободнее (меньше
        вероятности столкнуться с этим и другими астероидами)."""
        right_clear = self._path_clearance(self.angle + AVOID_CLEARANCE_TURN)
        left_clear = self._path_clearance(self.angle - AVOID_CLEARANCE_TURN)
        if abs(right_clear - left_clear) < 1e-6:
            # равнозначно — уходим в сторону от астероида
            rad = math.radians(self.angle)
            side_offset = (ast.x - self.x) * (-math.sin(rad)) + \
                (ast.y - self.y) * math.cos(rad)
            return -1 if side_offset > 0 else 1
        return 1 if right_clear > left_clear else -1

    # ------------------------------------------------------------------
    # Облёт астероидов
    # ------------------------------------------------------------------
    def _check_obstacles_ahead(self):
        """Проверяет астероиды на пути и задаёт угол уклонения.

        Крупные астероиды (>32px) в пределах 200px требуют обхода: сторона
        обхода выбирается по свободе пути (`_choose_avoid_side`). Остальные
        астероиды — по «коридору» впереди, как раньше."""
        if self.sector is None or not hasattr(self.sector, 'asteroids'):
            return
        if not self.sector.asteroids:
            return

        rad = math.radians(self.angle)
        dir_x = math.cos(rad)
        dir_y = math.sin(rad)

        closest_dist = self.obstacle_scan_range
        closest_obstacle = None
        closest_side = 1  # по умолчанию уклоняемся вправо
        closest_is_large_near = False

        for ast in self.sector.asteroids:
            if getattr(ast, 'marked_for_removal', False):
                continue

            dx = ast.x - self.x
            dy = ast.y - self.y
            dist = math.hypot(dx, dy)

            if dist > self.obstacle_scan_range or dist < 1:
                continue

            forward_proj = dx * dir_x + dy * dir_y
            if forward_proj < 0:
                continue  # астероид позади — пропускаем

            perp_x = -dir_y
            perp_y = dir_x
            side_offset = dx * perp_x + dy * perp_y

            ast_radius = self._ast_radius(ast)
            is_large_near = (getattr(ast, 'size_px', 0) > LARGE_ASTEROID_SIZE
                             and dist <= LARGE_ASTEROID_DANGER_DIST)

            if is_large_near or abs(side_offset) < ast_radius + 50:
                eff_dist = dist if is_large_near else forward_proj
                if eff_dist < closest_dist:
                    closest_dist = eff_dist
                    closest_obstacle = ast
                    closest_is_large_near = is_large_near
                    if is_large_near:
                        closest_side = self._choose_avoid_side(ast)
                    else:
                        closest_side = -1 if side_offset > 0 else 1

        if closest_obstacle is not None:
            if closest_is_large_near:
                # Крупный астероид ближе 200px — начинаем обходить заранее.
                urgency = 1.0 - (closest_dist / LARGE_ASTEROID_DANGER_DIST)
                strength = 0.25 + 0.75 * max(0.0, min(1.0, urgency))
                self.avoidance_angle = closest_side * strength * 90.0
            else:
                urgency = 1.0 - (closest_dist / self.obstacle_scan_range)
                self.avoidance_angle = closest_side * urgency * 90
            self.avoidance_direction = closest_side
        else:
            self.avoidance_angle *= self.avoidance_decay
            if abs(self.avoidance_angle) < 0.5:
                self.avoidance_angle = 0.0

    def apply_impulse_to(self, obj, force):
        """Толкает астероид от корабля при столкновении."""
        dx = obj.x - self.x
        dy = obj.y - self.y
        length = math.hypot(dx, dy)
        if length == 0:
            return
        dx /= length
        dy /= length
        obj.apply_knockback(dx * force, dy * force)

    # ------------------------------------------------------------------
    # Служебное
    # ------------------------------------------------------------------
    def _update_rect(self):
        self.rect.center = (int(self.x), int(self.y))

    def _update_glow_animation(self):
        frames = [f for f in self.glow_sprites if f is not None]
        if not frames:
            return
        self.glow_anim_timer += 1
        if self.glow_anim_timer >= GLOW_FRAME_MS / 16.0:
            self.glow_anim_timer = 0
            self.glow_index = (self.glow_index + 1) % len(frames)

    def _update_roll(self):
        """Крен в сторону уклонения от астероида (плавно)."""
        desired = 0.0
        if abs(self.avoidance_angle) > 0.5:
            desired = ROLL_MAX_DEG * max(-1.0, min(1.0, self.avoidance_angle / 60.0))
        self.roll += (desired - self.roll) * ROLL_RESPONSE
        if abs(self.roll) < 0.05:
            self.roll = 0.0

    # ------------------------------------------------------------------
    # Обновление
    # ------------------------------------------------------------------
    def update(self, dt_ms=0, target=None):
        self._update_glow_animation()

        if self.state == 'PICK_NEW':
            self.pick_new_target()
            return

        # Множитель скорости: рядом с крупным астероидом (>32px, ближе 200px)
        # корабль сбрасывает скорость (плавно, пропорционально сближению).
        self.speed_factor = self._speed_factor()
        speed_cap = self.max_speed * self.patrol_speed_mult * self.speed_factor

        target_angle = 0.0
        dist_to_target = 99999.0
        if self.target_pos is not None:
            dx = self.target_pos.x - self.x
            dy = self.target_pos.y - self.y
            dist_to_target = math.hypot(dx, dy)
            target_angle = math.degrees(math.atan2(dy, dx))

        if self.state == 'SEEK':
            self._check_obstacles_ahead()
            effective_angle = target_angle + self.avoidance_angle
            self.rotate_towards(effective_angle)
            rad = math.radians(self.angle)
            direction = pygame.math.Vector2(math.cos(rad), math.sin(rad))
            self.velocity += direction * SHIP_ACCELERATION
            if self.velocity.length() > speed_cap:
                self.velocity.scale_to_length(speed_cap)
            self.is_thrusting = True

            if dist_to_target < 120:
                self.state = 'ARRIVE'

        elif self.state == 'ARRIVE':
            self._check_obstacles_ahead()
            effective_angle = target_angle + self.avoidance_angle
            self.rotate_towards(effective_angle)
            self.is_thrusting = False

            if self.velocity.length() < 0.5 or dist_to_target < 60:
                self.state = 'LOITER'
                self.loiter_timer = pygame.time.get_ticks()

        elif self.state == 'LOITER':
            self.is_thrusting = False
            rand_turn = random.uniform(-0.8, 0.8)
            self.rotate_towards(self.angle + rand_turn)

            now = pygame.time.get_ticks()
            if now - self.loiter_timer >= self.loiter_duration:
                self.state = 'PICK_NEW'

        # Ограничение скорости с учётом крупных астероидов рядом (любое состояние)
        if self.velocity.length() > speed_cap:
            self.velocity.scale_to_length(speed_cap)

        # Трение
        self.velocity *= SHIP_FRICTION
        self.angular_velocity *= 0.95
        if abs(self.angular_velocity) < 0.01:
            self.angular_velocity = 0.0

        # Движение
        self.x += self.velocity.x
        self.y += self.velocity.y

        # Отскоки от астероидов
        if self.sector is not None and hasattr(self.sector, 'asteroids'):
            ship_rect = pygame.Rect(0, 0, self.rect.width, self.rect.height)
            ship_rect.center = (int(self.x), int(self.y))
            for ast in self.sector.asteroids:
                if getattr(ast, 'marked_for_removal', False):
                    continue
                if ship_rect.colliderect(ast.rect):
                    self.velocity = pygame.math.Vector2(0, 0)
                    self.is_thrusting = False
                    self.apply_impulse_to(ast, self.collision_force)
                    self.state = 'PICK_NEW'
                    break

        # Ограничение по комнате
        self.x = max(self.room_left, min(self.x, self.room_right))
        self.y = max(self.room_top, min(self.y, self.room_bottom))

        # Угол
        self.angle += self.angular_velocity
        if self.angle > 360:
            self.angle -= 360
        elif self.angle < 0:
            self.angle += 360

        self._update_roll()
        self._update_rect()

    # ------------------------------------------------------------------
    # Отрисовка
    # ------------------------------------------------------------------
    def draw(self, surface, camera):
        """Рисует свечение двигателей под корпусом и сам корпус.

        Спрайт нарисован носом вверх, поэтому к повороту добавляется +90°.
        Крен (roll) — небольшой дополнительный наклон в сторону уклонения."""
        if isinstance(camera, tuple):
            cam_x, cam_y = camera
        else:
            cam_x, cam_y = camera.x, camera.y
        cx = int(self.x - cam_x)
        cy = int(self.y - cam_y)

        rot_deg = -(self.angle + 90.0 + self.roll)

        glow_frames = [f for f in self.glow_sprites if f is not None]
        if glow_frames:
            glow = glow_frames[self.glow_index % len(glow_frames)]
            rot_glow = pygame.transform.rotate(glow, rot_deg)
            surface.blit(rot_glow, rot_glow.get_rect(center=(cx, cy)))

        if self.sprite is not None:
            rot = pygame.transform.rotate(self.sprite, rot_deg)
            surface.blit(rot, rot.get_rect(center=(cx, cy)))
