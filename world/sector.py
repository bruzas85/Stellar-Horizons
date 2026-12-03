# world/sector.py
import random
import math
from game_objects.asteroid import Asteroid
from game_objects.static_ship import StaticShip
from game_objects.static_planet import StaticPlanet
from game_objects.station import Station
from config import ROOM_WIDTH, ROOM_HEIGHT
from game_objects.debris import ShipDebris



class Sector:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.asteroids = []
        self.objects = []
        self.is_generated = False
        self.belt = None

    @staticmethod
    def calculate_mass(size_px):
        """
        Рассчитывает массу астероида на основе его размера.
        Формула: площадь / константа.
        16px -> ~2.0 (лёгкий)
        32px -> ~8.0 (средний)
        64px -> ~32.0 (тяжёлый)
        124px -> ~119.0 (очень тяжёлый, почти неподвижный)
        """
        return (size_px ** 2) / 199.0

    def generate_clustered_field(self, asteroid_sprites, total_count=50, wreck_sprite=None, planet_sprite=None, station_sprite=None):
        self.asteroids = []
        self.objects = []

        # asteroid_sprites теперь: { key: (Surface, size_px) }
        items = list(asteroid_sprites.items())
        if not items:
            self.is_generated = True
            return

        # --- ПОЛЕ АСТЕРОИДОВ mod04 (плотное скопление) ---
        ASTEROID_FIELD_ROOMS = {(1, 1), (2, 1), (3, 1), (1, 2), (3, 2), (1, 3), (2, 3), (3, 3)}
        DENSE_ROOM = (2, 2)

        if (self.x, self.y) in ASTEROID_FIELD_ROOMS or (self.x, self.y) == DENSE_ROOM:
            mod04_items = [item for item in items if "mod04" in item[0]]

            # --- АМЁБЫ В КОМНАТЕ (2,2) ---
            if (self.x, self.y) == (2, 2):
                from game_objects.amoeba import SpaceAmoeba

                amoeba_count = random.randint(7, 20)
                spawned = 0

                for _ in range(amoeba_count):
                    margin = 100
                    ax = (self.x * ROOM_WIDTH) + random.randint(margin, ROOM_WIDTH - margin)
                    ay = (self.y * ROOM_HEIGHT) + random.randint(margin, ROOM_HEIGHT - margin)

                    # Проверка: не слишком ли близко к другому объекту
                    too_close = False
                    for existing in self.asteroids:
                        if math.hypot(ax - existing.x, ay - existing.y) < 120:
                            too_close = True
                            break
                    if not too_close:
                        for obj in self.objects:
                            if isinstance(obj, SpaceAmoeba):
                                if math.hypot(ax - obj.x, ay - obj.y) < 160:
                                    too_close = True
                                    break

                    if not too_close:
                        new_amoeba = SpaceAmoeba(
                            x=ax,
                            y=ay,
                            room_left=self.x * ROOM_WIDTH,
                            room_top=self.y * ROOM_HEIGHT,
                            room_right=(self.x + 1) * ROOM_WIDTH,
                            room_bottom=(self.y + 1) * ROOM_HEIGHT,
                        )
                        new_amoeba.set_sector(self)
                        self.objects.append(new_amoeba)
                        spawned += 1

                print(f"[DEBUG] Комната (2,2): заспавнено {spawned} амеб (планировалось {amoeba_count})")

            if not mod04_items:
                print(f"[WARN] Нет спрайтов mod04 для комнаты ({self.x},{self.y})")
            else:
                room_count = total_count
                if (self.x, self.y) == DENSE_ROOM:
                    room_count = total_count * 2  # 2x плотность в центре скопления
                    print(f"[DEBUG] Комната (2,2): плотность x2 ({room_count} астероидов)")

                for _ in range(room_count):
                    ax = (self.x * ROOM_WIDTH) + random.randint(0, ROOM_WIDTH - 64)
                    ay = (self.y * ROOM_HEIGHT) + random.randint(0, ROOM_HEIGHT - 64)

                    collision = False
                    for existing in self.asteroids:
                        min_dist = max(existing.size_px // 2, 32)
                        if math.hypot(ax - existing.x, ay - existing.y) < min_dist * 2:
                            collision = True
                            break

                    if not collision:
                        sprite_key, (sprite, size_px) = random.choice(mod04_items)
                        rot_speed = random.uniform(-0.02, 0.02)
                        mass = self.calculate_mass(size_px)

                        new_asteroid = Asteroid(
                            sprite=sprite,
                            x=ax, y=ay,
                            angle=random.uniform(0, 2 * math.pi),
                            rotation_speed=rot_speed,
                            orbit_center=None,
                            orbit_radius=0,
                            orbit_speed=0,
                            size_px=size_px,
                            type_key=sprite_key,
                            mass=mass
                        )
                        self.asteroids.append(new_asteroid)

            self.is_generated = True
            print(f"[DEBUG] Комната ({self.x},{self.y}): сгенерировано {len(self.asteroids)} астероидов mod04")
            return

        # --- СПЕЦИАЛЬНАЯ ЛОГИКА ДЛЯ КОМНАТЫ (0, 1): широкий пучок ---
        if self.x == 0 and self.y == 1:
            room_center_x = self.x * ROOM_WIDTH + ROOM_WIDTH // 2
            room_center_y = self.y * ROOM_HEIGHT + ROOM_HEIGHT // 2

            cluster_radius = 900
            cluster_count = 80

            for _ in range(cluster_count):
                angle = random.uniform(0, 2 * math.pi)
                dist = random.uniform(0, cluster_radius)
                ax = room_center_x + math.cos(angle) * dist
                ay = room_center_y + math.sin(angle) * dist

                collision = False
                for existing in self.asteroids:
                    min_dist = max(existing.size_px // 2, 32)
                    if math.hypot(ax - existing.x, ay - existing.y) < min_dist * 2:
                        collision = True
                        break

                if not collision:
                    sprite_key, (sprite, size_px) = random.choice(items)
                    rot_speed = random.uniform(-0.02, 0.02)
                    mass = self.calculate_mass(size_px)

                    new_asteroid = Asteroid(
                        sprite=sprite,
                        x=ax, y=ay,
                        angle=random.uniform(0, 2 * math.pi),
                        rotation_speed=rot_speed,
                        orbit_center=None,
                        orbit_radius=0,
                        orbit_speed=0,
                        size_px=size_px,
                        type_key=sprite_key,
                        mass=mass
                    )
                    self.asteroids.append(new_asteroid)

            # --- РАЗВЕДЧИКИ В КОМНАТЕ (0, 1) ---
            if self.x == 0 and self.y == 1:
                from game_objects.enemy import ScoutShip
                from sprites import get_scout_sprites, get_scout_destroyed_sprite
                from game_objects.amoeba import SpaceAmoeba

                scout_idle, scout_anim = get_scout_sprites()
                scout_destroyed = get_scout_destroyed_sprite()

                # 5 разведчиков (был 1, добавляем +4)
                scouts_to_spawn = 5
                spawned_scouts = 0
                for i in range(scouts_to_spawn):
                    margin = 200
                    start_x = random.randint(self.x * ROOM_WIDTH + margin,
                                             (self.x + 1) * ROOM_WIDTH - margin)
                    start_y = random.randint(self.y * ROOM_HEIGHT + margin,
                                             (self.y + 1) * ROOM_HEIGHT - margin)

                    # Не спавнить слишком близко к другому объекту/амёбе
                    too_close = False
                    for obj in self.objects:
                        if hasattr(obj, "x") and hasattr(obj, "y"):
                            if math.hypot(start_x - obj.x, start_y - obj.y) < 150:
                                too_close = True
                                break
                    if too_close:
                        continue

                    scout = ScoutShip(
                        x=start_x,
                        y=start_y,
                        idle_sprite=scout_idle,
                        movement_sprites=scout_anim,
                        sector_x=self.x,
                        sector_y=self.y,
                        room_width=ROOM_WIDTH,
                        room_height=ROOM_HEIGHT
                    )
                    scout.set_sector(self)
                    scout.set_sector(self)
                    scout.set_destroyed_sprite(scout_destroyed)
                    self.objects.append(scout)
                    spawned_scouts += 1

                # 7 дополнительных амёб (одна уже есть из generator.py)
                amoeba_to_add = 7
                spawned_amoebas = 0
                for i in range(amoeba_to_add):
                    margin = 150
                    ax = random.randint(self.x * ROOM_WIDTH + margin,
                                        (self.x + 1) * ROOM_WIDTH - margin)
                    ay = random.randint(self.y * ROOM_HEIGHT + margin,
                                        (self.y + 1) * ROOM_HEIGHT - margin)

                    too_close = False
                    for obj in self.objects:
                        if isinstance(obj, SpaceAmoeba):
                            if math.hypot(ax - obj.x, ay - obj.y) < 180:
                                too_close = True
                                break
                    if too_close:
                        continue

                    new_amoeba = SpaceAmoeba(
                        x=ax,
                        y=ay,
                        room_left=self.x * ROOM_WIDTH,
                        room_top=self.y * ROOM_HEIGHT,
                        room_right=(self.x + 1) * ROOM_WIDTH,
                        room_bottom=(self.y + 1) * ROOM_HEIGHT,
                    )
                    new_amoeba.set_sector(self)
                    self.objects.append(new_amoeba)
                    spawned_amoebas += 1

                print(f"[DEBUG] Комната (0,1): заспавнено {spawned_scouts} разведчиков "
                      f"(планировалось {scouts_to_spawn}) и +{spawned_amoebas} амёб")
            self.is_generated = True
            print(f"[DEBUG] Комната (0,1): сгенерировано {len(self.asteroids)} астероидов в пучке R=400")
            return

        # --- ОБЫЧНАЯ ЛОГИКА (все остальные комнаты) ---
        cluster_count = random.randint(6, 8)
        room_center_x = self.x * ROOM_WIDTH + ROOM_WIDTH // 2
        room_center_y = self.y * ROOM_HEIGHT + ROOM_HEIGHT // 2

        # --- СМЕЩЕНИЕ АСТЕРОИДОВ В КОМНАТЕ (3, 0) ---
        if self.x == 3 and self.y == 0:
            room_center_x += 1000
            room_center_y += 800

        for _ in range(cluster_count):
            remaining = total_count - len(self.asteroids)
            if remaining <= 0:
                break

            max_cluster_size = max(1, int(remaining * 0.4))
            cluster_size = random.randint(1, max_cluster_size)

            margin = 250
            cluster_x = room_center_x + random.randint(-margin, margin)
            cluster_y = room_center_y + random.randint(-margin, margin)

            for _ in range(cluster_size):
                radius = 500
                angle = random.uniform(0, 2 * math.pi)
                dist = random.uniform(0, radius)

                ax = cluster_x + math.cos(angle) * dist
                ay = cluster_y + math.sin(angle) * dist

                collision = False
                for existing in self.asteroids:
                    min_dist = max(existing.size_px // 2, 32)
                    if math.hypot(ax - existing.x, ay - existing.y) < min_dist * 2:
                        collision = True
                        break

                if not collision:
                    sprite_key, (sprite, size_px) = random.choice(items)
                    rot_speed = random.uniform(-0.02, 0.02)

                    # РАССЧИТЫВАЕМ МАССУ
                    mass = self.calculate_mass(size_px)

                    new_asteroid = Asteroid(
                        sprite=sprite,
                        x=ax, y=ay,
                        angle=random.uniform(0, 2 * math.pi),
                        rotation_speed=rot_speed,
                        orbit_center=None,
                        orbit_radius=0,
                        orbit_speed=0,
                        size_px=size_px,
                        type_key=sprite_key,
                        mass=mass  # <--- ПЕРЕДАЁМ МАССУ
                    )
                    self.asteroids.append(new_asteroid)

        # Обломок в (1,0)
        if wreck_sprite and self.x == 1 and self.y == 0:
            offset_from_edge = 400
            fixed_x = (self.x * ROOM_WIDTH) + offset_from_edge
            fixed_y = (self.y * ROOM_HEIGHT) + offset_from_edge
            wrecked_ship = StaticShip(sprite=wreck_sprite, x=fixed_x, y=fixed_y, angle=0.0)
            self.objects.append(wrecked_ship)

        # Планета в (0,-1)
        if planet_sprite and self.x == 0 and self.y == -1:
            planet_x = (self.x * ROOM_WIDTH) + (ROOM_WIDTH // 2)
            planet_y = (self.y * ROOM_HEIGHT) + (ROOM_HEIGHT // 2)
            new_planet = StaticPlanet(sprite=planet_sprite, x=planet_x, y=planet_y)
            self.objects.append(new_planet)

        # --- ИСТРЕБИТЕЛЬ В КОМНАТЕ (-1, 0) ---
        if self.x == -1 and self.y == 0:
            from game_objects.enemy import DestroyerShip
            from sprites import get_destroyer_sprites, get_destroyer_destroyed_sprite

            destroyer_idle, destroyer_anim = get_destroyer_sprites()
            # Сначала загружаем спрайт обломка в переменную
            destroyer_destroyed = get_destroyer_destroyed_sprite()

            start_x = self.x * ROOM_WIDTH + ROOM_WIDTH // 2
            start_y = self.y * ROOM_HEIGHT + ROOM_HEIGHT // 2

            destroyer = DestroyerShip(
                x=start_x,
                y=start_y,
                idle_sprite=destroyer_idle,
                movement_sprites=destroyer_anim,
                sector_x=self.x,
                sector_y=self.y,
                room_width=ROOM_WIDTH,
                room_height=ROOM_HEIGHT
            )
            destroyer.set_sector(self)

            # Теперь безопасно передаём переменную
            destroyer.set_destroyed_sprite(destroyer_destroyed)

            self.objects.append(destroyer)
            print(f"[DEBUG] Истребитель добавлен в комнату ({self.x}, {self.y})")

        # --- PRE-PLACED DEBRIS: QUICK SHUTTLE В КОМНАТЕ (3, 0) ---
        if self.x == 3 and self.y == 0:
            from sprites import get_quick_shuttle_debris_sprites

            base_x = (self.x * ROOM_WIDTH) + (ROOM_WIDTH // 2)
            base_y = (self.y * ROOM_HEIGHT) + (ROOM_HEIGHT // 2)

            debris_sprites = get_quick_shuttle_debris_sprites()
            for debris_sprite in debris_sprites:
                # Случайный разброс ±120 пикселей вокруг центра
                offset_x = random.randint(-120, 120)
                offset_y = random.randint(-120, 120)
                debris = ShipDebris(base_x + offset_x, base_y + offset_y, debris_sprite)
                self.objects.append(debris)

            print(f"[DEBUG] Quick Shuttle: {len(debris_sprites)} осколков разбросано в комнате ({self.x}, {self.y})")

        # --- PRE-PLACED DEBRIS: ORBITAL WARDEN В КОМНАТЕ (3, 0) ---
        if self.x == 3 and self.y == 0:
            from sprites import get_orbital_warden_debris_sprites

            # Смещение: правее и выше центра
            base_x = (self.x * ROOM_WIDTH) + (ROOM_WIDTH // 2) + 400
            base_y = (self.y * ROOM_HEIGHT) + (ROOM_HEIGHT // 2) - 300

            warden_debris_sprites = get_orbital_warden_debris_sprites()
            for debris_sprite in warden_debris_sprites:
                # Разброс ±180 пикселей — группа будет крупнее
                offset_x = random.randint(-180, 180)
                offset_y = random.randint(-180, 180)
                debris = ShipDebris(base_x + offset_x, base_y + offset_y, debris_sprite)
                self.objects.append(debris)

            print(
                f"[DEBUG] Orbital Warden: {len(warden_debris_sprites)} осколков разбросано в комнате ({self.x}, {self.y})")

        # --- PRE-PLACED DEBRIS: FREIGHT VANGUARD В КОМНАТЕ (3, 0) ---
        if self.x == 3 and self.y == 0:
            from sprites import get_freight_vanguard_debris_sprites

            # Смещение: левее и ниже центра
            base_x = (self.x * ROOM_WIDTH) + (ROOM_WIDTH // 2) - 400
            base_y = (self.y * ROOM_HEIGHT) + (ROOM_HEIGHT // 2) + 300

            freight_debris_sprites = get_freight_vanguard_debris_sprites()
            for debris_sprite in freight_debris_sprites:
                # Разброс ±180 пикселей
                offset_x = random.randint(-180, 180)
                offset_y = random.randint(-180, 180)
                debris = ShipDebris(base_x + offset_x, base_y + offset_y, debris_sprite)
                self.objects.append(debris)

            print(
                f"[DEBUG] Freight Vanguard: {len(freight_debris_sprites)} осколков разбросано в комнате ({self.x}, {self.y})")

        # --- СТАНЦИЯ В КОМНАТЕ (-1, 1) ---
        if station_sprite and self.x == -1 and self.y == 1:
            # Случайное смещение станции от центра (подальше от пучка астероидов),
            # но с запасом до краёв комнаты и до объекта.
            min_clear = 320  # отступ от краёв, чтобы станция не налегала на стены/пучок
            cx = self.x * ROOM_WIDTH + ROOM_WIDTH // 2
            cy = self.y * ROOM_HEIGHT + ROOM_HEIGHT // 2

            # Рандомное смещение в пределах ±900px по каждой оси
            station_x = cx + random.randint(-900, 900)
            station_y = cy + random.randint(-900, 900)

            # Не выходим за рамки комнаты с учётом отступа
            left = self.x * ROOM_WIDTH + min_clear
            right = (self.x + 1) * ROOM_WIDTH - min_clear
            top = self.y * ROOM_HEIGHT + min_clear
            bottom = (self.y + 1) * ROOM_HEIGHT - min_clear
            station_x = max(left, min(right, station_x))
            station_y = max(top, min(bottom, station_y))

            station = Station(sprite=station_sprite, x=station_x, y=station_y)
            self.objects.append(station)

            # Очищаем зону вокруг станции от астероидов
            clear_radius = 220  # радиус безопасности (спрайт станции 256px)
            self.asteroids = [
                ast for ast in self.asteroids
                if math.hypot(ast.x - station_x, ast.y - station_y) > clear_radius
            ]
            removed = len(self.asteroids) - len([a for a in self.asteroids])
            print(f"[DEBUG] Станция добавлена в комнату ({self.x}, {self.y}) "
                  f"в позиции ({station_x}, {station_y}), "
                  f"астероиды в радиусе {clear_radius}px очищены")

    def generate_belt(self, asteroid_sprites, inner_radius, outer_radius, counts, wreck_sprite=None,
                      planet_sprite=None, station_sprite=None):

        """Генерация пояса астероидов (для стартовой комнаты)."""
        center_x = self.x * ROOM_WIDTH + ROOM_WIDTH // 2
        center_y = self.y * ROOM_HEIGHT + ROOM_HEIGHT // 2

        belt_asteroids = []

        # counts: { "ast_mod01_s16": 10, ... }
        for sprite_key, count in counts.items():
            # Получаем кортеж (sprite, size)
            data = asteroid_sprites.get(sprite_key)

            # ВАЖНО: Проверка на существование спрайта
            if not data:
                print(f"[WARN] Не найден спрайт для ключа: {sprite_key}")
                continue

            sprite, size_px = data

            # РАССЧИТЫВАЕМ МАССУ
            mass = self.calculate_mass(size_px)

            for _ in range(count):
                dist = random.uniform(inner_radius, outer_radius)
                orbit_speed = random.uniform(0.001, 0.009)
                if random.random() > 0.5:
                    orbit_speed = -orbit_speed

                initial_angle = random.uniform(0, 2 * math.pi)

                # Вычисляем стартовую позицию на орбите
                start_x = center_x + math.cos(initial_angle) * dist
                start_y = center_y + math.sin(initial_angle) * dist

                belt_asteroids.append(
                    Asteroid(
                        sprite=sprite,
                        x=start_x,
                        y=start_y,
                        angle=initial_angle,
                        rotation_speed=random.uniform(-0.01, 0.01),
                        orbit_center=(center_x, center_y),
                        orbit_radius=dist,
                        orbit_speed=orbit_speed,
                        size_px=size_px,
                        type_key=sprite_key,
                        mass=mass
                    )
                )

        self.asteroids = belt_asteroids
        self.belt = belt_asteroids

        # Логика для комнаты (1, 0)
        if self.x == 1 and self.y == 0:
            if wreck_sprite:
                offset_from_edge = 400
                wrecked_ship = StaticShip(
                    sprite=wreck_sprite,
                    x=(self.x * ROOM_WIDTH) + offset_from_edge,
                    y=(self.y * ROOM_HEIGHT) + offset_from_edge
                )
                self.objects.append(wrecked_ship)

            if planet_sprite:
                margin_left = 300
                margin_bottom = 300
                planet_x = (self.x * ROOM_WIDTH) + margin_left
                planet_y = (self.y * ROOM_HEIGHT) + (ROOM_HEIGHT - margin_bottom)
                new_planet = StaticPlanet(sprite=planet_sprite, x=planet_x, y=planet_y)
                self.objects.append(new_planet)

        # Планета в центре комнаты (0, -1)
        if planet_sprite and self.x == 0 and self.y == -1:
            planet_x = (self.x * ROOM_WIDTH) + (ROOM_WIDTH // 2)
            planet_y = (self.y * ROOM_HEIGHT) + (ROOM_HEIGHT // 2)

            new_planet = StaticPlanet(
                sprite=planet_sprite,
                x=planet_x,
                y=planet_y,
                parallax_factor=0.4
            )
            self.objects.append(new_planet)
            print(f"[DEBUG] Планета добавлена в generate_belt для комнаты ({self.x}, {self.y})")
        # --- СТАНЦИЯ В КОМНАТЕ (-1, 1) ---
        if station_sprite and self.x == -1 and self.y == 1:
            # Случайное смещение станции от центра (подальше от пучка астероидов)
            min_clear = 320
            cx = self.x * ROOM_WIDTH + ROOM_WIDTH // 2
            cy = self.y * ROOM_HEIGHT + ROOM_HEIGHT // 2

            station_x = cx + random.randint(-900, 900)
            station_y = cy + random.randint(-900, 900)

            left = self.x * ROOM_WIDTH + min_clear
            right = (self.x + 1) * ROOM_WIDTH - min_clear
            top = self.y * ROOM_HEIGHT + min_clear
            bottom = (self.y + 1) * ROOM_HEIGHT - min_clear
            station_x = max(left, min(right, station_x))
            station_y = max(top, min(bottom, station_y))

            station = Station(sprite=station_sprite, x=station_x, y=station_y)
            self.objects.append(station)
            print(f"[DEBUG] Станция добавлена в generate_belt комнаты ({self.x}, {self.y}) "
                  f"в позиции ({station_x}, {station_y})")

        self.is_generated = True

