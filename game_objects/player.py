# game_objects/player.py
import pygame
import math
import random
from config import SHIP_ACCELERATION, FUEL_CONSUMPTION_PER_SEC, ENERGY_PER_SHOT, ENERGY_REGEN_PER_SEC
from config import FUEL_LEAK_TEMPLATE_THRESHOLD
from config import HULL_FATAL_THRESHOLD, HULL_FATAL_FUEL_RATE, HULL_FATAL_HP_RATE
from game_objects.bullet import Bullet


class PlayerShip:
    def __init__(self, x, y, idle_sprite, movement_sprites):
        self.x = x
        self.y = y

        # Скорости ДО обнуления (для физики удара в main.py)
        self.last_vx = 0.0
        self.last_vy = 0.0

        self.angle = 0
        self.velocity = pygame.math.Vector2(0, 0)

        # Состояния
        self.on_planet_surface = False
        self.is_landing = False
        self.landing_progress = 0.0
        self.target_scale = 1.0
        self.min_scale = 0.15
        self.landing_speed = 0.005
        self.landing_move_speed = 0.7
        self.landing_target = None

        # --- СТЫКОВКА СО СТАНЦИЕЙ ---
        self.is_docking = False          # анимация прилёта к станции
        self.is_docked = False           # уже пристыкован, вращается со станцией
        self.docked_station = None       # ссылка на объект Station
        self.docking_progress = 0.0      # прогресс анимации стыковки (0..1)
        self.docking_speed = 0.007      # скорость анимации стыковки
        self.dock_offset = 0             # расстояние от центра станции до корабля
        self.docking_start_pos = None    # позиция корабля в момент начала стыковки
        self.docking_start_angle = 0.0   # угол корабля в момент начала стыковки

        # Физика вращения
        self.angular_velocity = 0.0
        self.max_angular_velocity = 3.0
        self.turn_acceleration = 0.2
        self.max_speed = 8

        # Спрайты
        self.idle_sprite = idle_sprite
        self.movement_sprites = movement_sprites
        self.original_image = idle_sprite

        # rect инициализируем по центру
        self.rect = self.idle_sprite.get_rect(center=(self.x, self.y))

        # Анимация двигателей
        self.animation_index = 0
        self.animation_timer = 0
        self.is_thrusting = False

        # Выстрелы
        self.bullets = []
        self.fire_cooldown = 0
        self.cooldown_time = 250  # мс между выстрелами

        # Инвентарь
        self.inventory = {
            "metal": 0,
            "precious": 0,
            "steel": 0,
            "crystal": 0,
            "mineral": 0,
            "uranium": 0
        }
        # --- МОДУЛИ КОРАБЛЯ (предистория: корабль повреждён после атаки конвоя) ---
        # Целостность каждого модуля в процентах 0..100.
        # Стартовые повреждения моделируют «катастрофу конвоя».
        self.modules = {
            "hull": 60,       # Корпус
            "engine": 45,     # Двигатель
            "radar": 30,      # Радар
            "weapons": 70,    # Вооружение (пушки)
            "rockets": 70,    # Ракетный отсек
            "cargo": 100,     # Грузовой отсек
        }
        self.repair_resource = "metal"
        # --- ЭНЕРГИЯ (батареи) ---
        self.energy = 100
        self.max_energy = 100
        # --- ТОПЛИВО ---
        self.fuel = 100
        self.max_fuel = 100
        # --- ЗДОРОВЬЕ привязано к целостности КОРПУСА 1:1 ---
        # Корпус 100% → HP 100. Если корпус цел на 20%, то и HP 20%.
        self.max_hp = 100
        self.hp = self.modules.get("hull", 100)
        # --- ВНУТРЕННИЕ ТАЙМЕРЫ ---
        self._energy_regen_accum = 0.0
        self._docking_fuel_accum = 0.0
        # --- ЛИМИТ РЕСУРСОВ (вместимость — 100) ---
        self.max_resource = 100

        # --- СОСТОЯНИЕ УНИЧТОЖЕНИЯ ---
        self.is_destroyed = False
        self.destroyed_sprite = None


        # --- МЕХАНИКА СБОРА ---
        self.collecting_asteroid = None
        self.collection_start_time = 0.0
        self.is_collecting = False

    def rotate(self, direction):
        target_angular_velocity = direction * self.max_angular_velocity
        if abs(self.angular_velocity - target_angular_velocity) < self.turn_acceleration:
            self.angular_velocity = target_angular_velocity
        else:
            if self.angular_velocity < target_angular_velocity:
                self.angular_velocity += self.turn_acceleration
            else:
                self.angular_velocity -= self.turn_acceleration

    def accelerate(self):
        if self.fuel <= 0:
            return  # нет топлива — нет ускорения
        rad = math.radians(self.angle)
        direction = pygame.math.Vector2(math.cos(rad), math.sin(rad))
        # Ускорение зависит от состояния двигателя (модуль "engine")
        power = self.engine_power
        thrust = SHIP_ACCELERATION * power
        self.velocity += direction * thrust
        max_speed = self.max_speed * self.max_speed_mult
        if self.velocity.length() > max_speed:
            self.velocity.scale_to_length(max_speed)
        self.is_thrusting = True
        # Расход топлива (пересчёт из секунд в кадры: /60)
        self.fuel = max(0, self.fuel - FUEL_CONSUMPTION_PER_SEC / 60.0)

    def start_landing(self, planet=None):
        self.is_landing = True
        self.landing_progress = 0.0
        self.on_planet_surface = False
        self.velocity = pygame.math.Vector2(0, 0)
        self.angular_velocity = 0.0

        if planet is not None and hasattr(planet, 'x') and hasattr(planet, 'y'):
            self.landing_target = pygame.math.Vector2(planet.x, planet.y)
        else:
            from config import PLANET_ROOM_WIDTH, PLANET_ROOM_HEIGHT
            self.landing_target = pygame.math.Vector2(
                PLANET_ROOM_WIDTH // 2,
                PLANET_ROOM_HEIGHT // 2
            )

    def exit_planet(self, return_x, return_y):
        self.on_planet_surface = False
        self.is_landing = False
        self.x = return_x
        self.y = return_y
        self.velocity = pygame.math.Vector2(0, 0)
        self.landing_progress = 0.0
        self.angular_velocity = 0.0
        self.is_thrusting = False
        self.landing_target = None
        self.target_scale = 1.0
        self.stop_collection()
        self._update_rect()

    # ================================================================
    #  СТЫКОВКА
    # ================================================================

    def start_docking(self, station):
        """Запуск анимации медленной стыковки со станцией."""
        self.is_docking = True
        self.is_docked = False
        self.docked_station = station
        self.velocity = pygame.math.Vector2(0, 0)
        self.angular_velocity = 0.0
        self.is_thrusting = False
        self.stop_collection()

        # Расчёт дистанции от центра станции до корабля
        station_radius = station.original_sprite.get_width() / 2
        player_radius = self.original_image.get_width() / 2
        self.dock_offset = station_radius + player_radius + 10

        # Запоминаем стартовую позицию и угол для интерполяции
        self.docking_progress = 0.0
        self.docking_start_pos = pygame.math.Vector2(self.x, self.y)
        self.docking_start_angle = self.angle

    def stop_docking(self):
        """Отстыковка от станции."""
        self.is_docked = False
        self.is_docking = False
        self.docked_station = None
        self.angular_velocity = 0.0
        self.velocity = pygame.math.Vector2(0, -1.5)
        self._docking_fuel_accum = 0.0
        self._update_rect()

    def _get_dock_position(self):
        """Вычисляет целевую позицию и угол корабля на станции (справа)."""
        station = self.docked_station
        rad = math.radians(station.angle)
        target_x = station.x + self.dock_offset * math.cos(rad)
        target_y = station.y + self.dock_offset * math.sin(rad)
        target_angle = station.angle + 90
        if target_angle >= 360:
            target_angle -= 360
        elif target_angle < 0:
            target_angle += 360
        return target_x, target_y, target_angle

    def _update_docking(self):
        """Плавная анимация прилёта корабля к точке стыковки."""
        station = self.docked_station
        if station is None:
            return

        # Целевая позиция меняется каждый кадр — станция вращается
        target_x, target_y, target_angle = self._get_dock_position()

        self.docking_progress += self.docking_speed
        if self.docking_progress >= 1.0:
            self.docking_progress = 1.0
            self.is_docking = False
            self.is_docked = True

        t = self.docking_progress

        # Интерполяция позиции: от стартовой к целевой
        self.x = self.docking_start_pos.x + (target_x - self.docking_start_pos.x) * t
        self.y = self.docking_start_pos.y + (target_y - self.docking_start_pos.y) * t

        # Интерполяция угла (с учётом перехода через 360)
        angle_diff = target_angle - self.docking_start_angle
        while angle_diff > 180:
            angle_diff -= 360
        while angle_diff < -180:
            angle_diff += 360
        self.angle = self.docking_start_angle + angle_diff * t
        if self.angle >= 360:
            self.angle -= 360
        elif self.angle < 0:
            self.angle += 360

        self._update_rect()

    def _sync_docked_position(self):
        """Синхронизация с вращающейся станцией — вызывается каждый кадр."""
        target_x, target_y, target_angle = self._get_dock_position()
        self.x = target_x
        self.y = target_y
        self.angle = target_angle
        self._update_rect()

        # --- ЗАПРАВКА ТОПЛИВОМ (~3 ед/сек) ---
        if self.fuel < self.max_fuel:
            self._docking_fuel_accum += 3.0 / 60.0
            if self._docking_fuel_accum >= 1.0:
                refuel = int(self._docking_fuel_accum)
                self.fuel = min(self.max_fuel, self.fuel + refuel)
                self._docking_fuel_accum -= refuel

    # ================================================================

    def stop_collection(self):
        if self.collecting_asteroid is not None:
            self.collecting_asteroid.is_collecting = False
            self.collecting_asteroid.collection_start_time = 0.0
            self.collecting_asteroid = None
            self.is_collecting = False
            self.collection_start_time = 0.0

    def shoot(self, bullet_sprite, aim_angle=None):
        if self.energy < ENERGY_PER_SHOT:
            return None  # не хватает энергии — выстрел не происходит
        current_time = pygame.time.get_ticks()
        if self.fire_cooldown > 0 and current_time < self.fire_cooldown:
            return None

        # Направление выстрела: если задан угол прицела (по курсору) — летим туда,
        # независимо от носа корабля. Иначе — по носу.
        fire_angle = aim_angle if aim_angle is not None else self.angle

        new_bullet = Bullet(
            x=self.x,
            y=self.y,
            angle=fire_angle,
            speed=12,
            max_distance=900,  # дальность выстрела увеличена в 3 раза
            base_velocity=self.velocity
        )
        # Урон пули зависит от целостности вооружения (модуль "weapons")
        # Базовый урон пули = 10 (см. game_objects/bullet.py)
        new_bullet.damage = max(1, int(10 * self.weapon_power))
        new_bullet.set_sprite(bullet_sprite)

        self.bullets.append(new_bullet)
        self.fire_cooldown = current_time + self.cooldown_time
        self.energy = max(0, self.energy - ENERGY_PER_SHOT)
        return new_bullet

    def add_resource(self, name, amount):
        """Добавляет ресурс с учётом лимита. Возвращает фактически добавленное количество."""
        if name not in self.inventory:
            self.inventory[name] = 0
        space_left = self.get_max_cargo() - self.inventory[name]
        if space_left <= 0:
            return 0
        actual = min(amount, space_left)
        self.inventory[name] += actual
        return actual

    def take_damage(self, amount, attacker_pos=None, attack_dir=None):
        """Направленный урон по кораблю.

        Зоны попадания (относительно носа корабля):
          - СЗАДИ (вектор к атакующему направлен против носа): страдают ДВИГАТЕЛИ.
          - СПЕРЕДИ (в направлении носа): страдает РАКЕТНЫЙ ОТСЕК.
          - ПО БОРТАМ (сбоку): случайно КОРПУС / РАДАР / ВООРУЖЕНИЕ.
        Если «целевой» модуль уже полностью разрушен (0%), удар принимает КОРПУС.

        amount        — наносимый урон (в HP/модулях).
        attacker_pos  — (x, y) позиция источника урона. Вектор считается от игрока
                        к атакующему (игрок → атакующий).
        attack_dir    — готовый вектор направления ОТ ИГРОКА К АТАКУЮЩЕМУ
                        (приоритетнее attacker_pos). Если удар — пуля, летящая от
                        атакующего к игроку, передавайте обратный вектор полёта
                        (-vx, -vy), т.е. от игрока обратно к источнику.
        """
        if self.is_destroyed:
            return

        # --- Определяем направление удара относительно носа корабля ---
        # Конвенция: вектор направлен ОТ ИГРОКА к атакующему. Тогда:
        #   атакующий сзади  → локальная -x → двигатели;
        #   атакующий спереди → локальная +x → ракетный отсек.
        zone = "hull"   # по умолчанию — корпус
        if attack_dir is not None:
            vx, vy = attack_dir[0], attack_dir[1]
        elif attacker_pos is not None:
            vx = attacker_pos[0] - self.x
            vy = attacker_pos[1] - self.y
        else:
            vx, vy = 0.0, 0.0

        length = math.hypot(vx, vy)
        if length > 1e-6:
            vx /= length
            vy /= length
            # Поворачиваем вектор удара в локальную систему корабля (нос = +x)
            rad = math.radians(self.angle)
            cos_a, sin_a = math.cos(rad), math.sin(rad)
            local_x = vx * cos_a + vy * sin_a
            local_y = -vx * sin_a + vy * cos_a

            # Сектор по локальной X (вдоль носа). Нос = +x (спереди → ракеты),
            # корма = -x (сзади → двигатели). Борта — по большому |y|.
            HIT_FRONT_ANGLE = 45.0     # полуширина «носа» в градусах
            HIT_BACK_ANGLE = 45.0      # полуширина «кормы»
            ang = math.degrees(math.atan2(local_y, local_x))

            if ang > 180 - HIT_BACK_ANGLE or ang < -(180 - HIT_BACK_ANGLE):
                zone = "engine"        # сзади → двигатели
            elif -HIT_FRONT_ANGLE <= ang <= HIT_FRONT_ANGLE:
                zone = "rockets"       # спереди → ракетный отсек
            else:
                # Борта: случайно корпус / радар / вооружение
                zone = random.choice(["hull", "radar", "weapons"])

        # --- Применяем урон к модулю или корпусу ---
        fallback_keys = {
            "engine": "hull",
            "rockets": "hull",
        }
        target_key = zone
        # Если целевой модуль разрушен (0%) — переводим удар на корпус
        if self.modules.get(target_key, 0) <= 0 and target_key in fallback_keys:
            target_key = fallback_keys[target_key]

        if target_key == "hull":
            # Урон по корпусу: HP прямо связан с целостностью корпуса.
            # Урон снижает целостность корпуса, а HP следует за ней.
            lost = self._damage_hull(amount)
        else:
            lost = self._damage_module(target_key, amount)

        # --- Проверка на уничтожение ---
        if self.hp <= 0:
            self.hp = 0
            self.is_destroyed = True
            self.velocity = pygame.math.Vector2(0, 0)
            self.angular_velocity = 0.0
            self.is_thrusting = False
            self.stop_collection()
            print("[DESTROYED] Корабль игрока уничтожен!")
        print(f"[DAMAGE] зона={zone}→{target_key} HP: {self.hp:.1f}/{self.max_hp} "
              f"модули={self.modules}")

    def _damage_module(self, module_name, amount):
        """Наносит урон модулю. Если модуль уже 0 — тратится на корпус.
        Возвращает фактически «потраченный» урон."""
        current = self.modules.get(module_name, 0)
        if current <= 0:
            return self._damage_hull(amount)
        absorbed = min(amount, current)
        self.modules[module_name] = max(0, current - absorbed)
        self._recompute_hp()
        return absorbed

    def _damage_hull(self, amount):
        """Повреждает корпус: снижает его целостность и привязанный к нему HP."""
        hull = self.modules.get("hull", 100)
        if hull <= 0:
            return 0
        absorbed = min(amount, hull)
        self.modules["hull"] = max(0, hull - absorbed)
        # HP повторяет целостность корпуса 1:1 (100% корпус = 100 HP)
        self._recompute_hp()
        return absorbed

    def set_destroyed_sprite(self, sprite):
        self.destroyed_sprite = sprite

    # ================================================================
    #  МОДУЛИ КОРАБЛЯ (диагностика и ремонт)
    # ================================================================

    def get_module_integrity(self, module_name):
        """Возвращает целостность модуля (0..100)."""
        return self.modules.get(module_name, 0)

    def get_damaged_modules(self):
        """Возвращает список названий повреждённых модулей (< 100%)."""
        return [name for name, val in self.modules.items() if val < 100]

    def _recompute_hp(self):
        """Пересчитывает HP по целостности КОРПУСА 1:1.

        HP относится только к корпусу: корпус цел на 100% → HP 100%;
        целостность корпуса 20% → HP 20%. Остальные модули на HP не влияют.
        """
        hull = self.modules.get("hull", 100)
        self.max_hp = 100
        self.hp = max(0.0, min(100.0, hull))

    def repair_module(self, module_name, amount):
        """Восстанавливает модуль на amount пунктов. Возвращает фактически восстановленное."""
        if module_name not in self.modules:
            return 0
        current = self.modules[module_name]
        room = 100 - current
        if room <= 0:
            return 0
        actual = min(amount, room)
        self.modules[module_name] = current + actual
        # Повышенная целостность модулей увеличивает максимальное HP.
        # Пересчёт hp: восстанавливаем пропорционально, чтобы не «лечить» даром.
        self._recompute_hp()
        if module_name == "cargo":
            # Синхронизируем лимит ресурсов (используется в HUD-хранилище)
            self.max_resource = self.get_max_cargo()
        return actual

    # Множители эффектов модулей на механику (0..1 от целостности)
    @property
    def engine_power(self):
        """Множитель ускорения: повреждённый двигатель меньше разгоняет."""
        return 0.5 + (self.modules.get("engine", 0) / 100.0) * 0.5

    @property
    def max_speed_mult(self):
        """Множитель максимальной скорости."""
        return 0.6 + (self.modules.get("engine", 0) / 100.0) * 0.4

    @property
    def weapon_power(self):
        """Множитель урона: повреждённое вооружение хуже стреляет."""
        return 0.5 + (self.modules.get("weapons", 0) / 100.0) * 0.5

    @property
    def radar_power(self):
        """Множитель дальности взаимодействия/сканирования."""
        return 0.4 + (self.modules.get("radar", 0) / 100.0) * 0.6

    @property
    def cargo_capacity(self):
        """Множитель вместимости грузового отсека."""
        return 0.5 + (self.modules.get("cargo", 0) / 100.0) * 0.5

    def get_scan_radius(self):
        """Дальность сканирования/взаимодействия с учётом радара."""
        # Базовые 250px — как INTERACTION_MAX_DIST в main.py.
        return int(250 * self.radar_power)

    def get_interaction_radius(self):
        """Радиус для клавиши E (взаимодействие с объектами)."""
        # Базовые 150px для сбора, но радар управляет дальностью.
        return max(80, 250 * self.radar_power)

    def get_max_cargo(self):
        """Лимит ресурсов с учётом грузового отсека (базовая вместимость — 100)."""
        return max(10, int(100 * self.cargo_capacity))

    def enter_ship(self, target_ship):
        """Пересадка игрока на корабль-обломок.

        Переносит корабль игрока в позицию обломка, берёт его спрайт
        и переносит целостность модулей обломка (корпус, двигатель,
        вооружение) на корабль игрока. Используется кнопкой «СЕСТЬ ЗА ШТУРВАЛ».
        """
        # Становимся в позицию осколка
        self.x = target_ship.x
        self.y = target_ship.y
        self.angle = getattr(target_ship, 'angle', self.angle)
        self.velocity = pygame.math.Vector2(0, 0)
        self.angular_velocity = 0.0
        self.is_thrusting = False
        self.stop_collection()

        # Запоминаем прежний корабль игрока ДО смены спрайта,
        # чтобы оставить его на месте после пересадки.
        self._left_ship_sprite = self.original_image
        self._left_ship_pos = (self.x, self.y)
        self._left_ship_angle = self.angle

        # Берём спрайт осколка (неповреждённый оригинал)
        sprite = getattr(target_ship, '_original_sprite', None) or getattr(target_ship, '_base_sprite', None)
        if sprite is not None:
            self.original_image = sprite
            self.idle_sprite = sprite
            # Движемся и стоим в одном спрайте осколка: подменяем кадры движения,
            # чтобы при движении/остановке не «проскакивал» корабль игрока.
            self.movement_sprites = [sprite]

        # Переносим модули обломка на корабль игрока
        module_map = {"Корпус": "hull", "Двигатель": "engine", "Вооружение": "weapons"}
        for wreck_key, player_key in module_map.items():
            if player_key in self.modules and wreck_key in target_ship.modules:
                self.modules[player_key] = target_ship.modules[wreck_key]

        # Пересчитываем HP из целостности модулей
        self._recompute_hp()
        self._update_rect()
        print("[TRANSFER] Игрок пересел на корабль-обломок")

    def get_spent_damage(self):
        """Дополнительный урон от выстрела с учётом вооружения."""
        return self.weapon_power

    # ================================================================
    #  КРИТИЧЕСКОЕ ПОВРЕЖДЕНИЕ — УТЕЧКА ТОПЛИВА
    # ================================================================
    @property
    def has_fuel_leak(self):
        """
        Утечка топлива возникает, когда корпус или двигатель критически
        повреждены (ниже порога из config). При утечке топливо убывает
        само собой, даже если корабль стоит.
        """
        hull_val = self.modules.get("hull", 0)
        engine_val = self.modules.get("engine", 0)
        return (hull_val < FUEL_LEAK_TEMPLATE_THRESHOLD or
                engine_val < FUEL_LEAK_TEMPLATE_THRESHOLD)

    @property
    def is_hull_fatal(self):
        """
        Критическое повреждение: целостность корпуса на фатальном пороге.
        При этом топливо уходит за ~5 сек, энергия не восстанавливается,
        HP падает — корабль необратимо уничтожается.
        """
        return self.modules.get("hull", 0) <= HULL_FATAL_THRESHOLD


    def apply_impulse_to(self, obj, force):
        dx = obj.x - self.x
        dy = obj.y - self.y
        length = math.hypot(dx, dy)

        if length == 0:
            return

        dx /= length
        dy /= length
        obj.apply_knockback(dx * force, dy * force)

    def try_start_collection(self, asteroid):
        if self.is_collecting or self.on_planet_surface or self.is_landing or self.is_docking or self.is_docked:
            return False

        # Проверка типа: осколок или мелкий астероид
        is_debris = hasattr(asteroid, 'type_key') and asteroid.type_key == "destroyer_debris"
        is_small_asteroid = (hasattr(asteroid, 'type_key') and
                             (asteroid.type_key.startswith("ast_mod04") or asteroid.type_key.startswith("ast_mod01"))
                             and asteroid.size_px == 16)
        is_crystal = hasattr(asteroid, 'type_key') and asteroid.type_key == "crystal"

        if not is_debris and not is_small_asteroid and not is_crystal:
            return False

        dist_sq = (asteroid.x - self.x) ** 2 + (asteroid.y - self.y) ** 2
        max_dist = 150
        if dist_sq > max_dist ** 2:
            return False

        speed = math.hypot(asteroid.velocity_x, asteroid.velocity_y)
        if speed > 0.8:
            return False

        self.collecting_asteroid = asteroid
        self.is_collecting = True
        self.collection_start_time = pygame.time.get_ticks()
        asteroid.is_collecting = True
        asteroid.collection_start_time = self.collection_start_time

        return True

    def remove_resource(self, name, amount):
        """Списывает ресурс. Возвращает True, если ресурсов хватило, иначе False."""
        if name not in self.inventory:
            return False

        if self.inventory[name] >= amount:
            self.inventory[name] -= amount
            return True
        return False

    def update(self, world_objects=None):
        """
        Основной цикл обновления физики.
        Возвращает объект столкновения, если оно произошло, иначе None."""
        # --- РЕГЕНЕРАЦИЯ ЭНЕРГИИ (от звёзд и планет) ---
        # В фатальном повреждении корпуса регенерации нет — энергия уходит.
        fatal = self.is_hull_fatal
        if fatal:
            self.energy = max(0.0, self.energy - ENERGY_REGEN_PER_SEC / 60.0)
            self._energy_regen_accum = 0.0
        elif self.energy < self.max_energy:
            self._energy_regen_accum += ENERGY_REGEN_PER_SEC / 60.0
            if self._energy_regen_accum >= 1.0:
                regen = int(self._energy_regen_accum)
                self.energy = min(self.max_energy, self.energy + regen)
                self._energy_regen_accum -= regen
        # Фоновый расход топлива: 0.5 единицы в секунду (замедлен в 3 раза)
        if self.fuel > 0 and not self.is_docked:
            # Фатальное повреждение: топливо уходит очень быстро (~5 сек от полного)
            if fatal:
                self.fuel -= HULL_FATAL_FUEL_RATE / 60.0
            else:
                self.fuel -= 0.5 / 60.0 / 3.0
            if self.fuel < 0:
                self.fuel = 0

        # Фатальное повреждение: HP уходит, пока корабль не уничтожен.
        if fatal and self.fuel <= 0 and not self.is_destroyed:
            # HP привязан к корпусу 1:1, поэтому урон идёт по корпусу.
            self._damage_hull(HULL_FATAL_HP_RATE / 60.0)
            if self.hp <= 0:
                self.hp = 0
                self.take_damage(999999)

                # --- УНИЧТОЖЕН: корабль не управляется, только дрейфует ---
        if self.is_destroyed:
            # Лёгкий дрейф обломка
            self.velocity *= 0.98
            self.x += self.velocity.x
            self.y += self.velocity.y
            self.angular_velocity *= 0.95
            self.angle += self.angular_velocity
            if self.angle > 360:
                self.angle -= 360
            elif self.angle < 0:
                self.angle += 360
            self._update_rect()
            self._update_animation_and_bullets()
            return None
        # --- СТЫКОВКА: анимация прилёта ---
        if self.is_docking:
            self._update_docking()
            self._update_animation_and_bullets()
            return None

        # --- СТЫКОВКА: уже пристыкован, вращаемся со станцией ---
        if self.is_docked and self.docked_station:
            self._sync_docked_position()
            self._update_animation_and_bullets()
            return None

        # Сохраняем скорость ДО изменений для передачи в main.py (физика удара)
        self.last_vx = float(self.velocity.x)
        self.last_vy = float(self.velocity.y)

        # --- ЛОГИКА ПОСАДКИ ---
        if self.is_landing and not self.on_planet_surface:
            if self.landing_target is None:
                from config import PLANET_ROOM_WIDTH, PLANET_ROOM_HEIGHT
                self.landing_target = pygame.math.Vector2(PLANET_ROOM_WIDTH // 2, PLANET_ROOM_HEIGHT // 2)

            current_pos = pygame.math.Vector2(self.x, self.y)
            direction = self.landing_target - current_pos
            dist = direction.length()

            if dist < 2.0:
                self.x = self.landing_target.x
                self.y = self.landing_target.y
                self.landing_progress = 1.0
                self.on_planet_surface = True
                self.target_scale = self.min_scale
                self.landing_target = None
                self.stop_collection()
            else:
                direction.scale_to_length(self.landing_move_speed)
                self.x += direction.x
                self.y += direction.y
                self.landing_progress += self.landing_speed
                if self.landing_progress > 1.0:
                    self.landing_progress = 1.0
                t = self.landing_progress
                self.target_scale = max(self.min_scale, 1.0 - t * (1.0 - self.min_scale))

            self._update_rect()
            self._update_animation_and_bullets()
            return None

        # --- ЛОГИКА НА ПЛАНЕТЕ ---
        if self.on_planet_surface:
            self.velocity *= 0.98
            self.x += self.velocity.x
            self.y += self.velocity.y
            self.angular_velocity *= 0.95
            if abs(self.angular_velocity) < 0.01:
                self.angular_velocity = 0.0
            self._update_rect()
            self._update_animation_and_bullets()
            return None

        # --- ОБРАБОТКА СБОРА РЕСУРСОВ ---
        if self.is_collecting and self.collecting_asteroid is not None:
            asteroid = self.collecting_asteroid
            current_time = pygame.time.get_ticks()

            if asteroid.marked_for_removal:
                if hasattr(asteroid, 'type_key') and asteroid.type_key == "destroyer_debris":
                    self.add_resource("metal", random.randint(10, 15))
                    self.add_resource("steel", random.randint(8, 12))
                    self.add_resource("precious", random.randint(5, 8))
                    self.add_resource("uranium", random.randint(0, 1))
                    self.add_resource("crystal", random.randint(0, 3))
                elif hasattr(asteroid, 'type_key') and asteroid.type_key == "crystal":
                    self.add_resource("crystal", random.randint(5, 10))
                elif hasattr(asteroid, 'type_key') and asteroid.type_key.startswith("ast_mod04"):
                    # mod04 — минеральные: больше минералов, меньше металла
                    self.add_resource("mineral", random.randint(8, 20))
                    self.add_resource("metal", random.randint(0, 4))
                else:
                    # mod01 — металлические: больше металла, минерал реже и меньше
                    self.add_resource("metal", random.randint(10, 22))
                    self.add_resource("mineral", random.randint(0, 2))
                self.stop_collection()
                return None

            dist_sq = (asteroid.x - self.x) ** 2 + (asteroid.y - self.y) ** 2
            max_dist = 160
            if dist_sq > max_dist ** 2:
                self.stop_collection()

        # --- ЛОГИКА КОСМОСА ---

        # Вращение
        self.angle += self.angular_velocity
        if self.angle > 360:
            self.angle -= 360
        elif self.angle < 0:
            self.angle += 360
        self.angular_velocity *= 0.95
        if abs(self.angular_velocity) < 0.01:
            self.angular_velocity = 0.0

        # Трение
        self.velocity *= 0.98

        # Предсказание столкновения
        next_x = self.x + self.velocity.x
        next_y = self.y + self.velocity.y

        w = self.original_image.get_width()
        h = self.original_image.get_height()
        if self.is_landing and not self.on_planet_surface:
            w = int(w * self.target_scale)
            h = int(h * self.target_scale)

        temp_rect = pygame.Rect(0, 0, w, h)
        temp_rect.center = (next_x, next_y)

        collision_detected = False
        hit_object = None

        if world_objects:
            for obj in world_objects:
                if not hasattr(obj, 'rect'):
                    continue
                if temp_rect.colliderect(obj.rect):
                    collision_detected = True
                    hit_object = obj
                    break

        if collision_detected and hit_object:
            self.velocity = pygame.math.Vector2(0, 0)
            self.is_thrusting = False
            self.apply_impulse_to(hit_object, 12.0)
            self.stop_collection()
            self._update_rect()
            self._update_animation_and_bullets()
            return hit_object
        else:
            self.x = next_x
            self.y = next_y
            self._update_rect()
            self._update_animation_and_bullets()
            return None

    def _update_animation_and_bullets(self):
        speed = self.velocity.length()
        STOP_THRESHOLD = 0.15

        if speed < STOP_THRESHOLD:
            self.is_thrusting = False

        if self.is_thrusting and speed >= STOP_THRESHOLD and self.movement_sprites:
            self.animation_timer += 1
            if self.animation_timer >= 4:
                self.animation_index = (self.animation_index + 1) % len(self.movement_sprites)
                self.animation_timer = 0
            self.original_image = self.movement_sprites[self.animation_index]
        else:
            self.is_thrusting = False
            self.original_image = self.idle_sprite
            self.animation_index = 0
            self.animation_timer = 0

        for bullet in self.bullets[:]:
            bullet.update()
            if not bullet.is_active():
                self.bullets.remove(bullet)

    def _update_rect(self):
        w = self.original_image.get_width()
        h = self.original_image.get_height()

        if self.is_landing and not self.on_planet_surface:
            w = int(w * self.target_scale)
            h = int(h * self.target_scale)

        self.rect = pygame.Rect(0, 0, w, h)
        self.rect.center = (self.x, self.y)

    def draw(self, surface, camera_offset, interaction_target=None):
        cam_x, cam_y = camera_offset
        draw_x = self.x - cam_x
        draw_y = self.y - cam_y

        # Если корабль в процессе посадки — рисуем уменьшающийся спрайт
        if self.is_landing and not self.on_planet_surface:
            scale = self.target_scale
            w = int(self.original_image.get_width() * scale)
            h = int(self.original_image.get_height() * scale)
            scaled_img = pygame.transform.smoothscale(self.original_image, (w, h))
            rotated = pygame.transform.rotate(scaled_img, -self.angle)
            rect = rotated.get_rect(center=(draw_x, draw_y))
            surface.blit(rotated, rect)
            return

        # Выбор спрайта: обломок если уничтожен, иначе обычный
        current_sprite = self.destroyed_sprite if (self.is_destroyed and self.destroyed_sprite) else self.original_image
        rotated = pygame.transform.rotate(current_sprite, -self.angle)
        rect = rotated.get_rect(center=(draw_x, draw_y))
        surface.blit(rotated, rect)

        # Линия взаимодействия — только в космосе и не при стыковке
        if interaction_target is not None and not self.is_docking and not self.is_docked:
            tx = interaction_target.x - cam_x
            ty = interaction_target.y - cam_y

            pygame.draw.line(surface, (255, 255, 255), (draw_x, draw_y), (tx, ty), 3)
            pygame.draw.circle(surface, (255, 255, 255), (int(tx), int(ty)), 6, 2)
