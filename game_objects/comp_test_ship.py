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

from game_objects.bullet import Bullet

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

# Стадии разрушения каждого модуля. Список файлов-спрайтов от самой целой
# (index 0 = 100% HP) к самой разрушенной (последний = min HP). Спрайт
# выбирается по текущему HP модуля: каждые 20% урона — следующая стадия.
# Модули без списка стадий имеют только один спрайт (_00) и не меняют вид.
PART_DAMAGE_STAGES = {
    "engine_armor": ["destroyer_engine_armor_01.png",
                     "destroyer_engine_armor_02.png",
                     "destroyer_engine_armor_03.png",
                     "destroyer_engine_armor_04.png"],
    "front_left_armor": ["destroyer_front_left_armor_01.png",
                         "destroyer_front_left_armor_02.png",
                         "destroyer_front_left_armor_03.png"],
    "front_right_armor": ["destroyer_front_right_armor_01.png",
                          "destroyer_front_right_armor_02.png",
                          "destroyer_front_right_armor_03.png",
                          "destroyer_front_right_armor_04.png"],
    "left_side_armor": ["destroyer_left_side_armor_01.png",
                        "destroyer_left_side_armor_02.png",
                        "destroyer_left_side_armor_03.png",
                        "destroyer_left_side_armor_04.png"],
    "right_side_armor": ["destroyer_right_side_armor_01.png",
                         "destroyer_right_side_armor_02.png",
                         "destroyer_right_side_armor_03.png",
                         "destroyer_right_side_armor_04.png"],
}

# Процент HP модуля, после которого включается следующая стадия повреждения.
# Каждые 20% урона (80%, 60%, 40%, 20%) — очередная стадия.
DAMAGE_STEP_PERCENT = 20
# Урон по модулю за одно попадание пули (в процентах HP, одна стадия = 20%).
HIT_DAMAGE = 20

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
TURN_SPEED = 0.8333       # скорость поворота носом по курсу (град/кадр) — в 3 раза медленнее
ARRIVE_DIST = 120         # дистанция, на которой считаем цель достигнутой
MARGIN = 350              # отступ от краёв комнаты при выборе новой точки

# --- Орудие (destroyer_weapon_00) ---
TURRET_AFT_OFFSET = 14.0  # смещение точки вращения пушки по -X (к корме) от центра
TURRET_TRACK_DIST = 900.0  # дистанция, на которой пушка следит за игроком
TURRET_TURN_SPEED = 0.8    # скорость поворота пушки к цели (град/кадр) — замедлено

# --- Стрельба эсминца ---
FIRE_RANGE = 500.0        # дистанция, ближе которой эсминец начинает стрелять
FIRE_INTERVAL = 2000.0    # один выстрел в 2 секунды (мс)
FIRE_SPEED = 15.0         # скорость выстрела
FIRE_MAX_DIST = 1600.0    # дальность выстрела
AIM_TOLERANCE = 8.0       # допуск нацеленности орудия на игрока (градусы)
# Спрайты выстрела (анимация из нескольких кадров)
SHOT_SPRITE_DIR = os.path.join(_BASE, "assets", "ships", "debris")
SHOT_SPRITE_FILES = ["pulse_shot_mod01_00.png", "pulse_shot_mod01_01.png",
                     "pulse_shot_mod01_02.png", "pulse_shot_mod01_03.png"]

# --- Свечение двигателя (анимация) ---
GLOW_SPRITE_FILES = ["engine_glow_00.png", "engine_glow_01.png",
                     "engine_glow_02.png", "engine_glow_03.png"]
GLOW_FRAME_MS = 120.0       # мс на кадр анимации свечения
# Локальное смещение свечения от центра корабля (к корме, нос = +X).
GLOW_OFFSET = (-48.0, 0.0)
# Дополнительный сдвиг свечения «влево» (в локальных координатах, т.е. -X).
GLOW_SHIFT_X = -14.0


def _load_glow_sprites():
    """Загружает спрайты свечения двигателя engine_glow.

    Каждый кадр поворачивается на 90° по часовой стрелке, чтобы свечение
    совпадало с ориентацией частей корабля (те тоже повёрнуты на -90°)."""
    frames = []
    for fname in GLOW_SPRITE_FILES:
        path = os.path.join(SHOT_SPRITE_DIR, fname)
        try:
            img = pygame.image.load(path).convert_alpha()
            frames.append(pygame.transform.rotate(img, -90))
        except Exception:
            frames.append(None)
    return frames


def _load_shot_sprites():
    """Загружает спрайты выстрела pulse_shot (для анимации)."""
    frames = []
    for fname in SHOT_SPRITE_FILES:
        path = os.path.join(SHOT_SPRITE_DIR, fname)
        try:
            frames.append(pygame.image.load(path).convert_alpha())
        except Exception:
            frames.append(None)
    return frames


def _load_part_sprites():
    """Загружает спрайты частей (лениво, после инициализации pygame).

    Возвращает {key: [стадии...]} — список спрайтов модуля от целого (100%),
    index 0, до самой разрушенной стадии. Все части повёрнуты на 90° по часовой
    стрелке при загрузке, чтобы корабль изначально был носом вправо (совпадает
    с положительным направлением x и с углом корабля 0°)."""
    src = {}
    for key, fname in PART_FILES:
        frames = [fname] + PART_DAMAGE_STAGES.get(key, [])
        loaded = []
        for frame_name in frames:
            path = os.path.join(_ASSETS, frame_name)
            try:
                img = pygame.image.load(path).convert_alpha()
                # 90° по часовой стрелке = -90° в системе pygame (CCW положительный)
                img = pygame.transform.rotate(img, -90)
                loaded.append(img)
            except Exception:
                loaded.append(None)
        src[key] = loaded
    return src


class CompTestShip:
    def __init__(self, x, y, room_left=0, room_top=0, room_right=4000, room_bottom=4000):
        self.x = float(x)
        self.y = float(y)
        self.angle = 0.0
        self.velocity = pygame.math.Vector2(0, 0)
        # Границы движения (комната сектора)
        self.room_left = room_left
        self.room_top = room_top
        self.room_right = room_right
        self.room_bottom = room_bottom

        # Загруженные спрайты: {key: [стадии...]}, index 0 = целый модуль.
        self.sprites = _load_part_sprites()

        # Части: {key: {"alive": bool, "rect": Rect (мировая область),
        #               "hp": float, "max_hp": float}}.
        # Коллизия — прямоугольник вокруг непрозрачной области спрайта (берём
        # целую стадию, т.к. повреждённые стадии — тот же корпус). Спрайт
        # рисуется центрированным в (self.x, self.y), поэтому левый верх кадра
        # находится в (self.x - w/2, self.y - h/2), и непрозрачный bbox
        # (относительно левого верха кадра) сдвигается на эту же величину.
        self.parts = {}
        for key, frames in self.sprites.items():
            base_sprite = frames[0] if frames else None
            if base_sprite is None:
                self.parts[key] = {"alive": False, "rect": pygame.Rect(0, 0, 0, 0),
                                   "local_rect": pygame.Rect(0, 0, 0, 0),
                                   "hp": 0.0, "max_hp": 100.0}
                continue
            # Габариты непрозрачной области спрайта
            w, h = base_sprite.get_size()
            rect = self._opaque_bbox(base_sprite, w, h)
            if rect is None:
                self.parts[key] = {"alive": False, "rect": pygame.Rect(0, 0, 0, 0),
                                   "local_rect": pygame.Rect(0, 0, 0, 0),
                                   "hp": 0.0, "max_hp": 100.0}
                continue
            # Мировая позиция непрозрачной области: левый верх кадра + bbox.
            world_rect = pygame.Rect(
                self.x - w // 2 + rect.x,
                self.y - h // 2 + rect.y,
                rect.w, rect.h
            )
            # Локальный прямоугольник (относительно центра корабля, до поворота).
            local_rect = pygame.Rect(world_rect)
            local_rect.center = (world_rect.centerx - self.x,
                                 world_rect.centery - self.y)
            self.parts[key] = {"alive": True, "rect": world_rect,
                               "local_rect": local_rect,
                               "hp": 100.0, "max_hp": 100.0}

        self.is_destroyed = False

        # --- Орудие ---
        # Угол поворота пушки (ммр, совпадает с курсом корабля). Пушка смещена
        # на 14px «назад» от центра и следит за игроком при его приближении.
        self.turret_angle = self.angle
        self.last_player_x = None
        self.last_player_y = None

        # --- Выстрелы эсминца ---
        self.shot_sprites = _load_shot_sprites()
        self.bullets = []
        self.last_fire_time = 0
        self.next_shot_frame = 0

        # --- Свечение двигателя ---
        self.glow_sprites = _load_glow_sprites()
        self.glow_index = 0
        self.glow_anim_timer = 0
        self._glow_offsets = []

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

    def hit(self, bullet_rect, damage=None):
        """Проверяет попадание пули по живым частям. Каждое попадание наносит
        урон модулю (на одну стадию); при HP ≤ 0 модуль отключается.
        Возвращает True, если было попадание.

        Коллизия учитывает поворот корабля: центр пули переводится в локальную
        систему координат корабля (обратно от self.angle) и проверяется по
        (неповоротённому) локальному прямоугольнику модуля."""
        dmg = HIT_DAMAGE if damage is None else damage
        hit_any = False
        if bullet_rect is None:
            return False
        # Центр пули в мировых координатах
        wx = bullet_rect.centerx
        wy = bullet_rect.centery
        # Локальные координаты относительно центра корабля
        lx = wx - self.x
        ly = wy - self.y
        # Поворачиваем обратно на угол корабля (в локальную систему спрайта)
        rad = math.radians(-self.angle)
        rel_x = lx * math.cos(rad) - ly * math.sin(rad)
        rel_y = lx * math.sin(rad) + ly * math.cos(rad)

        for key, part in self.parts.items():
            if not part["alive"]:
                continue
            if part["local_rect"].collidepoint(rel_x, rel_y):
                part["hp"] = max(0.0, part["hp"] - dmg)
                hit_any = True
                if part["hp"] <= 0:
                    part["alive"] = False
        if not any(p["alive"] for p in self.parts.values()):
            self.is_destroyed = True
        return hit_any

    def any_alive(self):
        return any(p["alive"] for p in self.parts.values())

    def update(self, target=None):
        if self.is_destroyed:
            return

        # --- Анимация свечения двигателя ---
        frames = [f for f in self.glow_sprites if f is not None]
        if frames:
            self.glow_anim_timer += 1
            if self.glow_anim_timer >= GLOW_FRAME_MS / 16.0:
                self.glow_anim_timer = 0
                self.glow_index = (self.glow_index + 1) % len(frames)

        # --- ОРУДИЕ: следим за игроком при его приближении ---
        # Корабль движется носом по self.angle; пушка вращается к игроку вокруг
        # оси, смещённой на TURRET_AFT_OFFSET пикселей по -X (к корме).
        if target is not None:
            self.last_player_x = getattr(target, 'x', None)
            self.last_player_y = getattr(target, 'y', None)
        self._update_turret()

        # --- СТРЕЛЬБА по игроку ---
        # Если игрок ближе FIRE_RANGE и пушка нацелена на него — один выстрел
        # каждые FIRE_INTERVAL мс.
        if self.last_player_x is not None and self.last_player_y is not None:
            pdx = self.last_player_x - self.x
            pdy = self.last_player_y - self.y
            pdist = math.hypot(pdx, pdy)
            if pdist < FIRE_RANGE:
                # Угол на игрока и текущий угол пушки
                aim = math.degrees(math.atan2(pdy, pdx))
                diff = aim - self.turret_angle
                while diff > 180:
                    diff -= 360
                while diff < -180:
                    diff += 360
                if abs(diff) <= AIM_TOLERANCE:
                    now = pygame.time.get_ticks()
                    if now - self.last_fire_time >= FIRE_INTERVAL:
                        self.last_fire_time = now
                        self._fire_bullet(aim)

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

    def _fire_bullet(self, aim_angle):
        """Создаёт выстрел из орудия эсминца в направлении aim_angle."""
        # Позиция вылета — ось/дуло пушки (позиция поворота орудия).
        ox, oy = self._turret_pivot_world()
        bullet = Bullet(
            x=ox,
            y=oy,
            angle=aim_angle,
            speed=FIRE_SPEED,
            max_distance=FIRE_MAX_DIST,
            base_velocity=self.velocity if hasattr(self, 'velocity') else None,
        )
        bullet.damage = 10
        # Выбираем спрайт выстрела (анимация по циклическому кадру)
        frames = [f for f in self.shot_sprites if f is not None]
        if frames:
            sprite = frames[self.next_shot_frame % len(frames)]
            bullet.set_sprite(sprite)
            self.next_shot_frame += 1
        self.bullets.append(bullet)

    def update_bullets(self):
        """Обновляет пули эсминца и убирает пролетевшие/неактивные."""
        for b in self.bullets[:]:
            b.update()
            if not b.is_active():
                self.bullets.remove(b)

    def draw_bullets(self, surface, camera):
        """Рисует все пули эсминца."""
        for b in self.bullets:
            b.draw(surface, camera)

    def _current_sprite(self, key):
        """Возвращает спрайт модуля по текущему HP (нужная стадия разрушения)."""
        frames = self.sprites.get(key)
        if not frames:
            return None
        part = self.parts.get(key)
        if part is None or not part["alive"]:
            # Отключённый/уничтоженный модуль возвращаем самую разрушенную стадию
            # (или сразу не рисуем) — здесь возвращаем последнюю доступную.
            return frames[-1] if frames else None
        # Доступно N стадий: 0 = целый (100%), последняя = min HP.
        # Считаем целую стадию отдельно: hp=100 → index 0.
        maxhp = part["max_hp"] or 100.0
        pct = max(0.0, part["hp"]) / maxhp * 100.0
        # Стадии повреждений начинаются с index 1 (100% - это index 0).
        # Каждые DAMAGE_STEP_PERCENT урона — следующая стадия.
        # Урон порог: 100 - pct = урон в %. Стадия = урон // step.
        dmg = max(0, 100 - int(pct))
        stage = dmg // DAMAGE_STEP_PERCENT
        # stage 0 -> целый спрайт (index 0); урон 20 -> index 1 и т.д.
        idx = min(stage, len(frames) - 1)
        return frames[idx]

    def _glow_offset(self, idx):
        """Смещение центра свечения (альфа-bbox) кадра относительно центра кадра.

        В engine_glow спрайтах свечение не отцентрировано — прижато к краю.
        Возвращает (ox, oy), на которое надо сдвинуть центр кадра, чтобы само
        свечение встало в запрошенную точку. Кэшируется по индексу кадра."""
        frames = [f for f in self.glow_sprites if f is not None]
        if not frames:
            return (0, 0)
        idx = idx % len(frames)
        if idx < len(self._glow_offsets):
            return self._glow_offsets[idx]
        self._glow_offsets = [(0, 0)] * len(frames)
        for i, img in enumerate(frames):
            try:
                w, h = img.get_size()
                amin, amin2, amax, amax2 = w, h, -1, -1
                for y in range(h):
                    for x in range(w):
                        if img.get_at((x, y)).a > 10:
                            if x < amin: amin = x
                            if x > amax: amax = x
                            if y < amin2: amin2 = y
                            if y > amax2: amax2 = y
                if amax >= amin and amax2 >= amin2:
                    cx = (amin + amax) / 2.0
                    cy = (amin2 + amax2) / 2.0
                    self._glow_offsets[i] = (cx - w / 2.0, cy - h / 2.0)
            except Exception:
                pass
        return self._glow_offsets[idx]

    def _refresh_part_rects(self):
        """Обновляет мировые прямоугольники частей по текущему центру и углу.
        Локальные прямоугольники не меняются (они относительно центра корабля)."""
        rad = math.radians(self.angle)
        cos_a = math.cos(rad)
        sin_a = math.sin(rad)
        for key, part in self.parts.items():
            local = part["local_rect"]
            if local.width <= 0:
                part["rect"] = pygame.Rect(0, 0, 0, 0)
                continue
            # Центр локального бокса в мировых координатах (с поворотом)
            cx = self.x + local.centerx * cos_a - local.centery * sin_a
            cy = self.y + local.centerx * sin_a + local.centery * cos_a
            part["rect"] = pygame.Rect(int(cx - local.w / 2), int(cy - local.h / 2),
                                       local.w, local.h)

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

        # --- СВЕЧЕНИЕ ДВИГАТЕЛЯ (нижний слой — рисуется ПОД частями корабля) ---
        glow_frames = [f for f in self.glow_sprites if f is not None]
        if glow_frames:
            glow = glow_frames[self.glow_index % len(glow_frames)]
            # Позиция свечения: берём центр двигателя из local_rect (если модуль
            # жив), иначе отступаем от центра корабля на GLOW_OFFSET к корме.
            # Локально корма = -X (нос вправо), за поворот на self.angle свечение
            # следует за кормой корабля.
            engine = self.parts.get("engine")
            if engine is not None and engine["alive"] and engine["local_rect"].width > 0:
                lux = engine["local_rect"].centerx
                luy = engine["local_rect"].centery
            else:
                lux, luy = GLOW_OFFSET
            # Дополнительный сдвиг свечения на 14px левее (локально -X), с учётом
            # поворота корабля.
            lux += GLOW_SHIFT_X
            gx = self.x + lux * cos_a - luy * sin_a
            gy = self.y + lux * sin_a + luy * cos_a
            # Поворачиваем свечение так же, как части корабля (-self.angle);
            # центр кадра ставим так, чтобы само свечение встало в позицию двигателя.
            srot = pygame.transform.rotate(glow, -self.angle)
            ox, oy = self._glow_offset(self.glow_index)
            r_ox = ox * cos_a - oy * sin_a
            r_oy = ox * sin_a + oy * cos_a
            grect = srot.get_rect(center=(
                int(gx - camera.x - r_ox),
                int(gy - camera.y - r_oy),
            ))
            surface.blit(srot, grect)

        # Рисуем все части, кроме пушки (пушка идёт отдельным слоем сверху)
        for key, part in self.parts.items():
            if not part["alive"] or key == "weapon":
                continue
            sprite = self._current_sprite(key)
            if sprite is None:
                continue
            rot = pygame.transform.rotate(sprite, -self.angle)
            rect = rot.get_rect(center=(cx, cy))
            surface.blit(rot, rect)

        # --- ОРУДИЕ (weapon): повёрнуто вокруг своей оси (центр корабля -14px по -X) ---
        if part_alive := self.parts.get("weapon"):
            if part_alive["alive"]:
                sprite = self._current_sprite("weapon")
                if sprite is not None:
                    # Мировая позиция оси вращения пушки (центр -14px к корме).
                    wpx, wpy = self._turret_pivot_world()
                    sx = wpx - camera.x
                    sy = wpy - camera.y
                    rot = pygame.transform.rotate(sprite, -self.turret_angle)
                    rect = rot.get_rect(center=(int(sx), int(sy)))
                    surface.blit(rot, rect)

        # Отладка: рисуем повёрнутые оболочки коллизий (для каждой живой части)
        if SHOW_TEST_SHIP_HITBOXES:
            rad = math.radians(self.angle)
            cos_a = math.cos(rad)
            sin_a = math.sin(rad)
            for key, part in self.parts.items():
                if not part["alive"]:
                    continue
                color = PART_HITBOX_COLORS.get(key, (255, 255, 255))
                local = part["local_rect"]
                if local.width <= 0:
                    continue
                # 4 угла локального бокса, повёрнутые на угол корабля
                half = pygame.math.Vector2(local.w / 2.0, local.h / 2.0)
                corners_local = [
                    (local.centerx - half.x, local.centery - half.y),
                    (local.centerx + half.x, local.centery - half.y),
                    (local.centerx + half.x, local.centery + half.y),
                    (local.centerx - half.x, local.centery + half.y),
                ]
                pts = []
                for (lx, ly) in corners_local:
                    wx = self.x + lx * cos_a - ly * sin_a
                    wy = self.y + lx * sin_a + ly * cos_a
                    pts.append((int(wx - camera.x), int(wy - camera.y)))
                pygame.draw.polygon(surface, color, pts, 1)


def create_test_ship(x, y):
    """Фабрика корабля из частей. Возвращает CompTestShip или None, если
    спрайты не загрузились."""
    return CompTestShip(x, y)