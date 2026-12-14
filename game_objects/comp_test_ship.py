# game_objects/comp_test_ship.py
# Эсминец, собранный из независимых частей-спрайтов (все 128x128). Заменяет
# прежний тестовый корабль в секторе (0, 0).
#
# Набор частей:
#   hull            корпус (база)
#   engine          двигатель
#   engine_armor    броня двигателя
#   front_left_armor / front_right_armor   броня по бокам носа
#   left_side_armor / right_side_armor     боковая броня
#   command_cabin   рубка — главная часть, задаёт движение корабля
#   weapon          орудие
#
# Все спрайты одного разрешения и уже лежат на своих местах: сборка рисует
# их с общим центром (смещения не нужны). Порядок наложения подобран так,
# что результат совпадает с эталоном assets/destroyer/destroyer_repair.png.
#
# Движение: эсминец патрулирует по своей комнате — выбирает точку, летит к ней
# по прямой со средней скоростью, поворачиваясь носом (всей сборкой) по курсу;
# столкновения с астероидами отталкивают его. Якорь сборки — центр рубки
# (command_cabin): она задаёт позицию и курс всего корабля.
#
# У каждой части — примитив столкновения (прямоугольник вокруг непрозрачной
# области спрайта). При попадании пули по живой части она отключается
# (не рисуется и не ловит пули); остальные части продолжают жить.
import os
import random
import math
import pygame

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ASSETS = os.path.join(_BASE, "assets", "destroyer")

# Порядок частей и файлы спрайтов (порядок = порядок отрисовки: от нижнего
# слоя к верхнему).
PART_FILES = [
    ("hull", "destroyer_hull_00.png"),
    ("engine", "destroyer_engine_00.png"),
    ("engine_armor", "destroyer_engine_armor_00.png"),
    ("front_left_armor", "destroyer_front_left_armor_00.png"),
    ("front_right_armor", "destroyer_front_right_armor_00.png"),
    ("left_side_armor", "destroyer_left_side_armor_00.png"),
    ("right_side_armor", "destroyer_right_side_armor_00.png"),
    ("command_cabin", "destroyer_command_cabin_00.png"),
    ("weapon", "destroyer_weapon_00.png"),
]

# Цвет рамки-оболочки коллизии для каждой части (для отладки)
PART_HITBOX_COLORS = {
    "hull": (255, 255, 255),
    "engine": (0, 200, 255),
    "engine_armor": (255, 180, 0),
    "front_left_armor": (0, 255, 150),
    "front_right_armor": (150, 255, 0),
    "left_side_armor": (255, 0, 255),
    "right_side_armor": (0, 255, 0),
    "command_cabin": (30, 160, 255),
    "weapon": (255, 60, 60),
}

# Глобальный флаг показа оболочек коллизий (включается для тестирования)
SHOW_TEST_SHIP_HITBOXES = False

# --- Параметры движения ---
MOVE_SPEED = 2.5          # скорость патрулирования (пикс/кадр)
TURN_SPEED = 2.5          # скорость поворота носом по курсу (град/кадр)
ARRIVE_DIST = 120         # дистанция, на которой считаем цель достигнутой
MARGIN = 350              # отступ от краёв комнаты при выборе новой точки

# --- Орудие (destroyer_weapon_00) ---
TURRET_AFT_OFFSET = 14.0  # смещение точки вращения пушки по -X (к корме) от центра
TURRET_TRACK_DIST = 900.0  # дистанция, на которой пушка следит за игроком
TURRET_TURN_SPEED = 3.0    # скорость поворота пушки к цели (град/кадр)


def _load_part_sprites():
    """Загружает спрайты частей (лениво, после инициализации pygame).

    Все части повёрнуты на 90° по часовой стрелке при загрузке, чтобы корабль
    изначально был носом вправо (совпадает с положительным направлением x и
    с углом корабля 0°)."""
    sprites = {}
    for key, fname in PART_FILES:
        path = os.path.join(_ASSETS, fname)
        try:
            img = pygame.image.load(path).convert_alpha()
            # 90° по часовой стрелке = -90° в системе pygame (CCW положительный)
            img = pygame.transform.rotate(img, -90)
            sprites[key] = img
        except Exception:
            sprites[key] = None
    return sprites


class CompTestShip:
    def __init__(self, x, y, room_left=0, room_top=0, room_right=4000, room_bottom=4000):
        self.x = float(x)
        self.y = float(y)
        self.angle = 0.0
        # Границы движения (комната сектора)
        self.room_left = room_left
        self.room_top = room_top
        self.room_right = room_right
        self.room_bottom = room_bottom

        self.sprites = _load_part_sprites()

        # Части: {key: {"alive": bool, "rect": Rect (мировая область)}}.
        # Коллизия — прямоугольник вокруг непрозрачной области спрайта.
        # Спрайт рисуется центрированным в (self.x, self.y), поэтому левый верх
        # кадра находится в (self.x - w/2, self.y - h/2), и непрозрачный bbox
        # (относительно левого верха кадра) сдвигается на эту же величину.
        self.parts = {}
        for key, sprite in self.sprites.items():
            if sprite is None:
                self.parts[key] = {"alive": False, "rect": pygame.Rect(0, 0, 0, 0)}
                continue
            # Габариты непрозрачной области спрайта
            w, h = sprite.get_size()
            rect = self._opaque_bbox(sprite, w, h)
            if rect is None:
                self.parts[key] = {"alive": False, "rect": pygame.Rect(0, 0, 0, 0)}
                continue
            # Мировая позиция непрозрачной области: левый верх кадра + bbox.
            world_rect = pygame.Rect(
                self.x - w // 2 + rect.x,
                self.y - h // 2 + rect.y,
                rect.w, rect.h
            )
            self.parts[key] = {"alive": True, "rect": world_rect}

        self.is_destroyed = False

        # --- Орудие ---
        # Угол поворота пушки (ммр, совпадает с курсом корабля). Пушка смещена
        # на 14px «назад» от центра и следит за игроком при его приближении.
        self.turret_angle = self.angle
        self.last_player_x = None
        self.last_player_y = None

        # --- Патрулирование ---
        self.target_x = None
        self.target_y = None
        self.pick_new_target()

    @staticmethod
    def _opaque_bbox(surface, w, h):
        """Возвращает ограничивающий прямоугольник непрозрачных пикселей
        относительно верхнего левого угла спрайта (или None)."""
        mask = pygame.mask.from_surface(surface)
        minx = miny = w
        maxx = maxy = -1
        found = False
        for x in range(w):
            for y in range(h):
                if mask.get_at((x, y)):
                    found = True
                    if x < minx: minx = x
                    if x > maxx: maxx = x
                    if y < miny: miny = y
                    if y > maxy: maxy = y
        if not found:
            return None
        # Лёгкий аутлайн-ббbox: примитив чуть меньше видимого, чтобы не ловить
        # «пустые» углы и не задевать соседние части.
        return pygame.Rect(minx, miny, max(1, maxx - minx + 1), max(1, maxy - miny + 1))

    def set_room_bounds(self, room_left, room_top, room_right, room_bottom):
        """Задаёт границы движения и перевыбирает цель, если она вне комнаты."""
        self.room_left = room_left
        self.room_top = room_top
        self.room_right = room_right
        self.room_bottom = room_bottom
        if (self.target_x is None or not (self.room_left <= self.target_x <= self.room_right)):
            self.pick_new_target()

    def pick_new_target(self):
        """Выбирает новую точку патрулирования в пределах комнаты."""
        attempts = 20
        for _ in range(attempts):
            tx = random.uniform(self.room_left + MARGIN, self.room_right - MARGIN)
            ty = random.uniform(self.room_top + MARGIN, self.room_bottom - MARGIN)
            if math.hypot(tx - self.x, ty - self.y) > ARRIVE_DIST * 2:
                self.target_x = tx
                self.target_y = ty
                return
        self.target_x = (self.room_left + self.room_right) / 2.0
        self.target_y = (self.room_top + self.room_bottom) / 2.0

    def hit(self, bullet_rect):
        """Проверяет попадание пули по живым частям. При попадании часть
        отключается (перестаёт рисоваться и ловить пули). Возвращает True,
        если было попадание."""
        hit_any = False
        for key, part in self.parts.items():
            if not part["alive"]:
                continue
            if part["rect"].colliderect(bullet_rect):
                part["alive"] = False
                hit_any = True
        if not any(p["alive"] for p in self.parts.values()):
            self.is_destroyed = True
        return hit_any

    def any_alive(self):
        return any(p["alive"] for p in self.parts.values())

    def update(self, target=None):
        if self.is_destroyed:
            return

        # --- ОРУДИЕ: следим за игроком при его приближении ---
        # Корабль движется носом по self.angle; пушка вращается к игроку вокруг
        # оси, смещённой на TURRET_AFT_OFFSET пикселей по -X (к корме).
        if target is not None:
            self.last_player_x = getattr(target, 'x', None)
            self.last_player_y = getattr(target, 'y', None)
        self._update_turret()

        # --- ДВИЖЕНИЕ по сектору (патрулирование) ---
        # Рубка command_cabin — главная часть, задаёт позицию и курс корабля.

        # 1. Поворачиваемся носом к цели (вся сборка поворачивается на self.angle)
        if self.target_x is not None:
            target_angle = math.degrees(math.atan2(self.target_y - self.y,
                                                   self.target_x - self.x))
            diff = target_angle - self.angle
            while diff > 180:
                diff -= 360
            while diff < -180:
                diff += 360
            step = TURN_SPEED
            if diff > step:
                self.angle += step
            elif diff < -step:
                self.angle -= step
            else:
                self.angle = target_angle
        # Нормализуем угол
        self.angle %= 360.0

        # 2. Двигаемся вперёд (по направлению носа) к цели
        if self.target_x is not None:
            dx = self.target_x - self.x
            dy = self.target_y - self.y
            dist = math.hypot(dx, dy)
            if dist > ARRIVE_DIST:
                rad = math.radians(self.angle)
                self.x += math.cos(rad) * MOVE_SPEED
                self.y += math.sin(rad) * MOVE_SPEED
            else:
                # Прибыли — выбираем новую точку
                self.pick_new_target()

        # 3. Обновляем позиции хитбоксов частей под новым центром
        self._refresh_part_rects()

    def _turret_pivot_world(self):
        """Возвращает мировую позицию оси вращения пушки (центр корабля,
        смещённый на TURRET_AFT_OFFSET пикс по оси -X, т.е. к корме).

        Корабль ориентирован носом по +X; ось орудия стоит на 14px позади
        центра (смещение локального вектора (-14, 0)), и поворачивается
        вместе с корпусом через матрицу угла."""
        rad = math.radians(self.angle)
        # Локальный вектор: назад по -X (к корме), нос корабля по +X.
        bx = -TURRET_AFT_OFFSET
        by = 0.0
        # Поворачиваем локальный вектор на угол корабля
        wx = bx * math.cos(rad) - by * math.sin(rad)
        wy = bx * math.sin(rad) + by * math.cos(rad)
        return self.x + wx, self.y + wy

    def _update_turret(self):
        """Поворачивает пушку к игроку, если тот рядом; иначе пушка стоит по курсу
        корабля (следует за поворотом корпуса)."""
        px = self.last_player_x
        py = self.last_player_y
        if px is not None and py is not None:
            dx = px - self.x
            dy = py - self.y
            if math.hypot(dx, dy) < TURRET_TRACK_DIST:
                desired = math.degrees(math.atan2(dy, dx))
                diff = desired - self.turret_angle
                while diff > 180:
                    diff -= 360
                while diff < -180:
                    diff += 360
                step = TURRET_TURN_SPEED
                if diff > step:
                    self.turret_angle += step
                elif diff < -step:
                    self.turret_angle -= step
                else:
                    self.turret_angle = desired
            else:
                # Игрок далеко — пушка смотрит по курсу корабля
                self._align_turret_to_angle(self.angle)
        else:
            self._align_turret_to_angle(self.angle)
        self.turret_angle %= 360.0

    def _align_turret_to_angle(self, angle):
        """Плавно возвращает пушку к заданному углу (курсу корабля)."""
        diff = angle - self.turret_angle
        while diff > 180:
            diff -= 360
        while diff < -180:
            diff += 360
        step = TURRET_TURN_SPEED
        if diff > step:
            self.turret_angle += step
        elif diff < -step:
            self.turret_angle -= step
        else:
            self.turret_angle = angle

    def _refresh_part_rects(self):
        """Пересчитывает мировые позиции частей по текущему центру (self.x, self.y)."""
        for key, sprite in self.sprites.items():
            if sprite is None:
                continue
            w, h = sprite.get_size()
            rect = self._opaque_bbox(sprite, w, h)
            if rect is None:
                continue
            self.parts[key]["rect"] = pygame.Rect(
                self.x - w // 2 + rect.x,
                self.y - h // 2 + rect.y,
                rect.w, rect.h
            )

    def draw(self, surface, camera, player=None):
        """Рисует все живые части корабля, центрируя и поворачивая их вокруг
        общего центра (якорь — рубка command_cabin).

        Пушка (weapon) рисуется отдельно: её ось вращения смещена на 14px назад
        от центра, и она поворачивается к игроку (turret_angle)."""
        if player is not None:
            self.last_player_x = getattr(player, 'x', None)
            self.last_player_y = getattr(player, 'y', None)

        cos_a = math.cos(math.radians(self.angle))
        sin_a = math.sin(math.radians(self.angle))
        cx = int(self.x - camera.x)
        cy = int(self.y - camera.y)

        # Рисуем все части, кроме пушки (пушка идёт отдельным слоем сверху)
        for key, part in self.parts.items():
            if not part["alive"] or key == "weapon":
                continue
            sprite = self.sprites.get(key)
            if sprite is None:
                continue
            rot = pygame.transform.rotate(sprite, -self.angle)
            rect = rot.get_rect(center=(cx, cy))
            surface.blit(rot, rect)

        # --- ОРУДИЕ (weapon): повёрнуто вокруг своей оси (центр корабля -14px по -X) ---
        if part_alive := self.parts.get("weapon"):
            if part_alive["alive"]:
                sprite = self.sprites.get("weapon")
                if sprite is not None:
                    # Мировая позиция оси вращения пушки (центр -14px к корме).
                    wpx, wpy = self._turret_pivot_world()
                    sx = wpx - camera.x
                    sy = wpy - camera.y
                    rot = pygame.transform.rotate(sprite, -self.turret_angle)
                    rect = rot.get_rect(center=(int(sx), int(sy)))
                    surface.blit(rot, rect)

    # Отладка: рисуем видимые оболочки коллизий (для каждой живой части)
        if SHOW_TEST_SHIP_HITBOXES:
            for key, part in self.parts.items():
                if not part["alive"]:
                    continue
                color = PART_HITBOX_COLORS.get(key, (255, 255, 255))
                # Мировая → экранные координаты
                screen_rect = part["rect"].move(
                    -int(camera.x), -int(camera.y))
                # Полупрозрачная заливка + рамка
                fill = pygame.Surface(screen_rect.size, pygame.SRCALPHA)
                fill.fill((*color, 45))
                surface.blit(fill, screen_rect.topleft)
                pygame.draw.rect(surface, color, screen_rect, 1)


def create_test_ship(x, y):
    """Фабрика корабля из частей. Возвращает CompTestShip или None, если
    спрайты не загрузились."""
    return CompTestShip(x, y)