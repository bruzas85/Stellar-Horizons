# game_objects/enemy.py
import pygame
import math
import random
from config import SHIP_ACCELERATION, SHIP_FRICTION
from game_objects.bullet import Bullet



class ScoutShip:
    def __init__(self, x, y, idle_sprite, movement_sprites, sector_x, sector_y, room_width, room_height):
        self.x = x
        self.y = y
        self.angle = 0.0
        self.velocity = pygame.math.Vector2(0, 0)
        self.angular_velocity = 0.0

        # Физьика: как у корабля игрока (max_speed 8), но скорость ниже на единицу → 7.
        self.max_angular_velocity = 3.0   # как у игрока
        self.turn_acceleration = 0.2      # как у игрока
        self.max_speed = 7.0              # на 1 меньше, чем у игрока (8)
        self.patrol_speed_mult = 1.0     # множитель скорости при патруле/рысканье
        # Цель преследования после того, как игрок выстрелил по разведчику.
        self.pursue_target = None
        self.pursue_lost_after = 10000    # мс без видимости цели → вернуться в патруль
        self.pursue_last_seen = 0
        self.detect_range = 600           # дистанция, на которой держится преследование

        # Спрайты
        self.idle_sprite = idle_sprite
        self.movement_sprites = movement_sprites
        self.original_image = idle_sprite

        # Состояние патруля
        self.state = 'PICK_NEW'
        self.target_pos = None
        self.loiter_timer = 0
        self.loiter_duration = 2500  # мс

        # Сила отскока астероидов
        self.collision_force = 8.0
        # Здоровье и уничтожение
        self.hp = 50
        self.is_destroyed = False
        self.just_destroyed = False
        self.physics_active = True
        self.destroyed_sprite = None
        self.combat_target = None
        # Возврат на родину: True, пока враг летит обратно в свой сектор.
        self.returning_home = False

        # HP-бар (появляется при уроне и плавно затухает, как у амёбы)
        self.hp_bar_alpha = 0
        self.max_hp = self.hp

        # --- ПОЛЕ ПРОТИВ АМЁБ (эмитируется, когда амёба нападает) ---
        self.anti_amoeba_field = None   # dict с параметрами поля
        self.field_cooldown = 0         # мс до следующего поля (защита от спама)
        self.field_cooldown_time = 0    # для энергетического оружия кулдаун не нужен
        # Энергия разведчика (100%, как у игрока). Поле тратит ВСЮ энергию;
        # полностью восстанавливается, прежде чем поле можно использовать снова.
        self.energy = 100.0
        self.max_energy = 100.0
        self.energy_regen_per_sec = 20.0   # восстановление энергии (5 сек до полной)


        # Облёт препятствий
        self.obstacle_scan_range = 450  # видит астероиды дальше
        self.avoidance_angle = 60
        self.avoidance_direction = 1
        self.avoidance_decay = 0.90  # быстрее возвращается к курсу после обхода

        # Границы комнаты — абсолютные мировые координаты
        self.room_left = sector_x * room_width
        self.room_right = (sector_x + 1) * room_width
        self.room_top = sector_y * room_height
        self.room_bottom = (sector_y + 1) * room_height

        # Анимация
        self.animation_index = 0
        self.animation_timer = 0
        self.is_thrusting = False


        # Ссылка на сектор — для проверки коллизий с астероидами
        self.sector = None

        # --- ПЕРЕВАРИВАНИЕ АМЁБОЙ ---
        # Когда амёба поглотила и «съедает» этот разведчик: digest_progress растёт 0..1,
        # корабль становится ч/б и растворяется, серые частицы внутри мембраны амёбы.
        self.digest_progress = 0.0
        self.digest_particles = []
        self.fully_digested = False


        self._update_rect()

    def set_sector(self, sector):
        """Привязывает сектор, чтобы разведчик видел астероиды."""
        self.sector = sector

    def apply_impulse_to(self, obj, force):
        """Толкает астероид от разведчика."""
        dx = obj.x - self.x
        dy = obj.y - self.y
        length = math.hypot(dx, dy)
        if length == 0:
            return
        dx /= length
        dy /= length
        obj.apply_knockback(dx * force, dy * force)

    def _check_obstacles_ahead(self):
        """Проверяет астероиды на пути и задаёт угол уклонения."""
        if self.sector is None or not hasattr(self.sector, 'asteroids'):
            return

        if not self.sector.asteroids:
            return

        # Текущий вектор направления движения
        rad = math.radians(self.angle)
        dir_x = math.cos(rad)
        dir_y = math.sin(rad)

        closest_dist = self.obstacle_scan_range
        closest_obstacle = None
        closest_side = 1  # по умолчанию уклоняемся вправо

        for ast in self.sector.asteroids:
            if ast.marked_for_removal:
                continue

            dx = ast.x - self.x
            dy = ast.y - self.y
            dist = math.hypot(dx, dy)

            if dist > self.obstacle_scan_range or dist < 1:
                continue

            # Проекция вектора «к астероиду» на вектор направления корабля
            forward_proj = dx * dir_x + dy * dir_y

            # Астероид позади — пропускаем
            if forward_proj < 0:
                continue

            # Боковое отклонение (перпендикуляр к курсу)
            perp_x = -dir_y
            perp_y = dir_x
            side_offset = dx * perp_x + dy * perp_y

            # Радиус астероида (приблизительно по размеру rect)
            ast_radius = max(ast.rect.width, ast.rect.height) / 2 if hasattr(ast, 'rect') else 20

            # «Коридор» — если астероид в пределах коридора впереди
            if abs(side_offset) < ast_radius + 50:
                if forward_proj < closest_dist:
                    closest_dist = forward_proj
                    closest_obstacle = ast
                    # Выбираем сторону уклонения: туда, где астероид меньше мешает
                    closest_side = -1 if side_offset > 0 else 1

        if closest_obstacle is not None:
            # Чем ближе астероид, тем сильнее уклонение
            urgency = 1.0 - (closest_dist / self.obstacle_scan_range)
            self.avoidance_angle = closest_side * urgency * 90  # до 90° отклонения
            self.avoidance_direction = closest_side
        else:
            # Постепенно возвращаемся к курсу
            self.avoidance_angle *= self.avoidance_decay
            if abs(self.avoidance_angle) < 0.5:
                self.avoidance_angle = 0



    def _update_rect(self):
        w = self.original_image.get_width()
        h = self.original_image.get_height()
        self.rect = pygame.Rect(0, 0, w, h)
        self.rect.center = (int(self.x), int(self.y))

    def pick_new_target(self):
        """Выбирает новую точку патрулирования в пределах комнаты."""
        margin = 400
        min_dist = 500

        for _ in range(20):  # максимум 20 попыток
            tx = random.randint(self.room_left + margin, self.room_right - margin)
            ty = random.randint(self.room_top + margin, self.room_bottom - margin)
            dist_sq = (tx - self.x) ** 2 + (ty - self.y) ** 2
            if dist_sq >= min_dist ** 2:
                self.target_pos = pygame.math.Vector2(tx, ty)
                self.state = 'SEEK'
                return

        # Если не нашли — берём любую точку
        tx = random.randint(self.room_left + margin, self.room_right - margin)
        ty = random.randint(self.room_top + margin, self.room_bottom - margin)
        self.target_pos = pygame.math.Vector2(tx, ty)
        self.state = 'SEEK'

    def rotate_towards(self, target_angle):
        """Плавный поворот к целевому углу."""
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

    def update(self, dt_ms=0, target=None):
        # Пока амёба переваривает разведчика, он не дрейфует и не обновляется —
        # его позицию и растворение целиком контролирует амёба.
        if self.digest_progress > 0 or self.fully_digested:
            return
        if self.is_destroyed:
            self._drift_destroyed()
            self._fade_hp_bar()
            return
        # Затухание HP-бара
        self._fade_hp_bar()

        # Возврат на родину: враг летит обратно в свой родной сектор.
        if self.returning_home:
            self._update_return_home()
            return

        # Преследование: разведчик атакует, если игрок выстрелил по нему
        if self.pursue_target is not None:
            self._update_pursue()
            return
        # Восстановление энергии (для поля против амёб)
        if self.energy < self.max_energy:
            self.energy = min(self.max_energy, self.energy + self.energy_regen_per_sec / 60.0)
        # Обновление защитного поля (если активно)
        self._update_field()
        # ... остальной код

        if self.state == 'PICK_NEW':
            self.pick_new_target()
            return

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
            max_patrol_speed = self.max_speed * self.patrol_speed_mult
            if self.velocity.length() > max_patrol_speed:
                self.velocity.scale_to_length(max_patrol_speed)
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

        # Трение
        self.velocity *= SHIP_FRICTION
        self.angular_velocity *= 0.95
        if abs(self.angular_velocity) < 0.01:
            self.angular_velocity = 0.0

        # Движение
        self.x += self.velocity.x
        self.y += self.velocity.y

        # --- ОТСКОКИ ОТ АСТЕРОИДОВ ---
        if self.sector is not None and hasattr(self.sector, 'asteroids'):
            scout_rect = pygame.Rect(0, 0, self.rect.width, self.rect.height)
            scout_rect.center = (int(self.x), int(self.y))

            for ast in self.sector.asteroids:
                if ast.marked_for_removal:
                    continue
                if scout_rect.colliderect(ast.rect):
                    # Столкновение: обнуляем скорость, толкаем астероид
                    self.velocity = pygame.math.Vector2(0, 0)
                    self.is_thrusting = False
                    self.apply_impulse_to(ast, self.collision_force)
                    # Путь заблокирован — выбираем новую точку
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

        self._update_animation()
        self._update_rect()

    def _update_pursue(self):
        """Преследование игрока разведчиком (после попадания по нему).

        Параметры управления как у корабля игрока (max_speed 7, угл. скор. 3.0,
        поворот 0.2). Разведчик поворачивается носом к цели и летит на полной
        скорости, объезжая астероиды. Если цель пропала (уничтожена или долго
        вне досягаемости) — возвращается в патруль."""
        target = self.pursue_target
        if target is None or getattr(target, 'is_destroyed', False):
            self.pursue_target = None
            self.state = 'PICK_NEW'
            self.start_return_home()
            return

        now = pygame.time.get_ticks()
        dx = target.x - self.x
        dy = target.y - self.y
        dist = math.hypot(dx, dy)

        # Цель далеко и долго не видна — прекращаем преследование:
        # разворачиваемся и возвращаемся в родной сектор.
        if dist > self.detect_range * 1.5:
            if now - self.pursue_last_seen > self.pursue_lost_after:
                self.pursue_target = None
                self.state = 'PICK_NEW'
                self.start_return_home()
                return
        else:
            self.pursue_last_seen = now

        # Поворачиваемся к цели
        target_angle = math.degrees(math.atan2(dy, dx))
        self._check_obstacles_ahead()
        effective = target_angle + self.avoidance_angle
        self.rotate_towards(effective)

        # Движение на полной скорости (max_speed 7, как игрок минус 1)
        rad = math.radians(self.angle)
        direction = pygame.math.Vector2(math.cos(rad), math.sin(rad))
        self.velocity += direction * SHIP_ACCELERATION
        if self.velocity.length() > self.max_speed:
            self.velocity.scale_to_length(self.max_speed)
        self.is_thrusting = True

        # Трение
        self.velocity *= SHIP_FRICTION
        self.angular_velocity *= 0.95
        if abs(self.angular_velocity) < 0.01:
            self.angular_velocity = 0.0

        # Движение
        self.x += self.velocity.x
        self.y += self.velocity.y
        # В погоне разведчик может вылетать за пределы родного сектора, следуя
        # за игроком. Ограничиваем лишь очень широкими рамками (мировой границей),
        # чтобы при сбоях он не улетел в бесконечность.
        max_world = 100000
        self.x = max(-max_world, min(self.x, max_world))
        self.y = max(-max_world, min(self.y, max_world))

        # Отскоки от астероидов
        if self.sector is not None and hasattr(self.sector, 'asteroids'):
            scout_rect = pygame.Rect(0, 0, self.rect.width, self.rect.height)
            scout_rect.center = (int(self.x), int(self.y))
            for ast in self.sector.asteroids:
                if getattr(ast, 'marked_for_removal', False):
                    continue
                if scout_rect.colliderect(ast.rect):
                    self.velocity = pygame.math.Vector2(0, 0)
                    self.is_thrusting = False
                    self.apply_impulse_to(ast, self.collision_force)
                    break

        self.angle += self.angular_velocity
        if self.angle > 360:
            self.angle -= 360
        elif self.angle < 0:
            self.angle += 360

        self._update_animation()
        self._update_rect()

    def start_return_home(self):
        """Начинает возврат врага в родной сектор, если он за его пределами."""
        # Если враг уже внутри родной комнаты — просто переходим в патруль.
        if (self.room_left <= self.x <= self.room_right and
                self.room_top <= self.y <= self.room_bottom):
            self.returning_home = False
            self.state = 'PICK_NEW'
            return
        self.returning_home = True
        # Точка возврата — центр родного сектора.
        self.home_center_x = (self.room_left + self.room_right) / 2.0
        self.home_center_y = (self.room_top + self.room_bottom) / 2.0

    def _update_return_home(self):
        """Летит обратно в центр родного сектора; по прибытии — патруль."""
        hx = getattr(self, 'home_center_x', None)
        hy = getattr(self, 'home_center_y', None)
        if hx is None or hy is None:
            self.start_return_home()
            return

        dx = hx - self.x
        dy = hy - self.y
        dist = math.hypot(dx, dy)

        # Прибыли в родной сектор — переходим в обычный патруль.
        if dist <= 80:
            self.returning_home = False
            self.state = 'PICK_NEW'
            return

        # Поворачиваемся и летим домой на полной скорости.
        target_angle = math.degrees(math.atan2(dy, dx))
        self._check_obstacles_ahead()
        self.rotate_towards(target_angle + self.avoidance_angle)
        rad = math.radians(self.angle)
        self.velocity += pygame.math.Vector2(math.cos(rad), math.sin(rad)) * SHIP_ACCELERATION
        if self.velocity.length() > self.max_speed:
            self.velocity.scale_to_length(self.max_speed)
        self.is_thrusting = True

        # Трение
        self.velocity *= SHIP_FRICTION
        self.angular_velocity *= 0.95
        if abs(self.angular_velocity) < 0.01:
            self.angular_velocity = 0.0

        self.x += self.velocity.x
        self.y += self.velocity.y

        # Отскоки от астероидов
        if self.sector is not None and hasattr(self.sector, 'asteroids'):
            r = pygame.Rect(0, 0, self.rect.width, self.rect.height)
            r.center = (int(self.x), int(self.y))
            for ast in self.sector.asteroids:
                if getattr(ast, 'marked_for_removal', False):
                    continue
                if r.colliderect(ast.rect):
                    self.velocity = pygame.math.Vector2(0, 0)
                    self.is_thrusting = False
                    self.apply_impulse_to(ast, self.collision_force)
                    break

        self.angle += self.angular_velocity
        if self.angle > 360:
            self.angle -= 360
        elif self.angle < 0:
            self.angle += 360

        self._update_animation()
        self._update_rect()

    def _update_animation(self):
        STOP_THRESHOLD = 0.15
        speed = self.velocity.length()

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

    def draw(self, surface, camera):
        """Рисует корабль. Принимает как Rect, так и кортеж (x, y)."""
        # Уничтоженный корабль разлетается на осколки — цельной копии не рисуем.
        if self.is_destroyed:
            return

        if isinstance(camera, tuple):
            cam_x, cam_y = camera
        else:
            cam_x, cam_y = camera.x, camera.y

        draw_x = self.x - cam_x
        draw_y = self.y - cam_y

        # --- ПЕРЕВАРИВАНИЕ АМЁБОЙ ---
        # Полностью растворённый корабль не рисуется.
        if self.fully_digested:
            return
        # Идёт растворение: ч/б, полупрозрачный, с серыми частицами внутри.
        if self.digest_progress > 0 and self.digest_progress < 1.0:
            self._draw_digesting(surface, draw_x, draw_y, cam_x, cam_y)
            return

        rotated = pygame.transform.rotate(self.original_image, -self.angle)
        rect = rotated.get_rect(center=(int(draw_x), int(draw_y)))
        surface.blit(rotated, rect)
        self._draw_hp_bar(surface, draw_x, draw_y, cam_x, cam_y)
        self._draw_field(surface, draw_x, draw_y)

    def _draw_digesting(self, surface, draw_x, draw_y, cam_x, cam_y):
        """Рисует разведчика в процессе растворения в амёбе (ч/б + частицы)."""
        progress = max(0.0, min(1.0, self.digest_progress))

        # Спрайт в оттенках серого, с затемнением по мере растворения
        rotated = pygame.transform.rotate(self.original_image, -self.angle)
        try:
            import numpy as np
            wpx, hpx = rotated.get_size()
            rgb = sa.array3d(rotated)  # (w, h, 3)
            gray = ((rgb[:, :, 0].astype(np.int16) + rgb[:, :, 1] + rgb[:, :, 2]) // 3)
            # Строим массив для blit_array: форма (h, w, 3) или (h, w, 4)
            rgba = np.zeros((hpx, wpx, 4), dtype=np.uint8)
            # array3d в pygame даёт (w, h): транспонируем середину
            rgba[:, :, 0] = np.transpose(gray)
            rgba[:, :, 1] = np.transpose(gray)
            rgba[:, :, 2] = np.transpose(gray)
            rgba[:, :, 3] = np.transpose(sa.array_alpha(rotated))
            gray_img = pygame.Surface(rotated.get_size(), pygame.SRCALPHA)
            sa.blit_array(gray_img, rgba)
        except Exception:
            # Любая ошибка массива — упрощённо: серый слой поверх спрайта
            gray_img = rotated.copy()
            gray_img.fill((128, 128, 128), special_flags=pygame.BLEND_RGB_MULT)

        # Уменьшаем прозрачность по мере растворения (0% прочность → почти невидим)
        alpha = int(255 * (1.0 - progress * 0.85))
        gray_img.set_alpha(max(0, alpha))
        rect = gray_img.get_rect(center=(int(draw_x), int(draw_y)))
        surface.blit(gray_img, rect)

        # Серые кружочки растворения (не выходят за рамки мембраны амёбы)
        for p in getattr(self, 'digest_particles', []):
            if p['alpha'] <= 0:
                continue
            # Координаты частицы относительно положения корабля (= центру амёбы)
            sx = int(draw_x + p['dx'])
            sy = int(draw_y + p['dy'])
            r = max(1, int(p['radius']))
            a = max(0, int(p['alpha']))
            circ_surf = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
            pygame.draw.circle(circ_surf, (140, 150, 160, a), (r + 2, r + 2), r)
            surface.blit(circ_surf, (sx - r - 2, sy - r - 2))

    def set_destroyed_sprite(self, sprite):
        self.destroyed_sprite = sprite

    def _fade_hp_bar(self):
        """Плавно затухает индикатор HP (~1 сек), как у амёбы."""
        if hasattr(self, 'hp_bar_alpha') and self.hp_bar_alpha > 0:
            self.hp_bar_alpha = max(0, self.hp_bar_alpha - 255 / 60.0)

    def _draw_hp_bar(self, surface, draw_x, draw_y, cam_x, cam_y):
        """Рисует HP-бар над кораблём с затуханием (стиль амёбы)."""
        alpha = getattr(self, 'hp_bar_alpha', 0)
        if alpha <= 0:
            return
        bar_w = 60
        bar_h = 5
        bar_x = int(draw_x - bar_w // 2)
        bar_y = int(draw_y - self.rect.height // 2 - 22)
        a = int(alpha)
        bar_surf = pygame.Surface((bar_w + 2, bar_h + 2), pygame.SRCALPHA)
        pygame.draw.rect(bar_surf, (30, 0, 0, a), (1, 1, bar_w, bar_h))
        ratio = max(0.0, min(1.0, self.hp / float(self.max_hp)))
        fill_w = int(bar_w * ratio)
        if fill_w > 0:
            pygame.draw.rect(bar_surf, (80, 200, 100, a), (1, 1, fill_w, bar_h))
        pygame.draw.rect(bar_surf, (80, 80, 80, a), (1, 1, bar_w, bar_h), 1)
        surface.blit(bar_surf, (bar_x - 1, bar_y - 1))

    def take_damage(self, amount):
        if self.is_destroyed:
            return
        self.hp -= amount
        if hasattr(self, 'hp_bar_alpha'):
            self.hp_bar_alpha = 255
        # Если это амёба напала на разведчика — испускаем защитное поле
        if self.is_scout() and self.sector is not None:
            # Проверяем, в радиусе ли есть амёба-агрессор
            from game_objects.amoeba import SpaceAmoeba
            attacked_by_amoeba = False
            for _o in list(self.sector.objects or []):
                if isinstance(_o, SpaceAmoeba) and not getattr(_o, 'is_destroyed', False):
                    if math.hypot(_o.x - self.x, _o.y - self.y) < _o.absorb_radius * 1.5 + 20:
                        attacked_by_amoeba = True
                        break
            if attacked_by_amoeba:
                self.emit_anti_amoeba_field()
        if self.hp <= 0:
            self.is_destroyed = True
            self.just_destroyed = True
            self.state = 'DESTROYED'
            self.is_thrusting = False
            self.combat_target = None
            if self.destroyed_sprite:
                self.idle_sprite = self.destroyed_sprite
                self.movement_sprites = [self.destroyed_sprite]
                self.original_image = self.destroyed_sprite

    def is_scout(self):
        """True для разведчика (обычный ScoutShip, не истребитель-наследник)."""
        return type(self).__name__ == "ScoutShip"

    def emit_anti_amoeba_field(self):
        """Испускает защитное поле против амёб.

        Поле: окружность сине-голубого цвета, расходится от разведчика до 200 px,
        замирает, сверкает и исчезает. Амёбы в радиусе поражаются: сжимаются,
        останавливаются и 3 секунды медленно шевелятся, затем возвращаются к норме.
        """
        now = pygame.time.get_ticks()
        # Энергетическое оружие: доступно только при полной энергии; расходует ВСЮ.
        if self.anti_amoeba_field is not None or self.energy < self.max_energy:
            return
        self.energy = 0.0
        self.anti_amoeba_field = {
            "cx": self.x,
            "cy": self.y,
            "phase": "expand",       # expand → hold → fade
            "timer": 0.0,
            "radius": 10.0,
            "target_radius": 200.0,
            "expand_speed": 4.86,    # медленный импульс, ускорен в 1.8 раза (раньше 2.7)
            "lightning": None,       # молнии (генерируются при достижении макс. радиуса)
            "lightning_timer": 0.0,
            "flash_count": 0,
            "next_flash_at": 0.28,   # когда произойдёт вторая вспышка
        }
        # Поражаем амёб в радиусе поля
        from game_objects.amoeba import SpaceAmoeba
        if self.sector is not None:
            for _o in list(self.sector.objects or []):
                if isinstance(_o, SpaceAmoeba) and not getattr(_o, 'is_destroyed', False):
                    dist = math.hypot(_o.x - self.x, _o.y - self.y)
                    if dist <= self.anti_amoeba_field["target_radius"] + _o.base_radius:
                        _o.apply_stun(5.0)   # сжаться/замедлиться на 5 сек

    def _make_lightning(self, field, randomize=True):
        """Генерирует 3–5 «молний» для поля.

        Каждая молния — ломаная от точки на/чуть за окружностью (200px) вглубь к
        центру, общая длина 50–170px; не достигает центра (~40px). Крайняя точка
        может выходить за окружность поля на ~10px."""
        import random as _rand
        cx = field["cx"]
        cy = field["cy"]
        R = field["target_radius"]
        n = _rand.randint(3, 5)                     # 3–5 молний
        bolts = []
        for _ in range(n):
            angle = _rand.uniform(0, 2 * math.pi)
            # Длина молнии: рандомно 50–170 px
            length = _rand.uniform(50, 170)
            start_r = R + _rand.uniform(-2, 10)     # может чуть выходить за окружность
            # Направление от центра (единичный)
            dir_u = (math.cos(angle), math.sin(angle))
            # Стартовая точка (на окружности/чуть наружу от центра)
            pts = [(cx + dir_u[0] * start_r, cy + dir_u[1] * start_r)]
            # Сегменты ломаной, идём вглубь к центру; общая длина ~= length
            segs = _rand.randint(4, 7)
            step = length / segs
            cur_r = start_r
            # Поперечная «ступенька» для кривизны
            perp = (dir_u[1], -dir_u[0])
            for s in range(segs):
                cur_r = max(40, cur_r - step)       # не ближе 40px к центру
                lateral = _rand.uniform(-6, 6) * (0.5 + 0.5 * (s / segs))
                nx = cx + dir_u[0] * cur_r + perp[0] * lateral
                ny = cy + dir_u[1] * cur_r + perp[1] * lateral
                pts.append((nx, ny))
            bolts.append(pts)
        return bolts

    def _update_field(self):
        """Обновляет анимацию поля-импульса (расширение от центра → затухание).

        Импульс расходится от центра, доходит до 200 px, генерирует молнии,
        затем прозрачно затухает и исчезает."""
        if self.anti_amoeba_field is None:
            return
        field = self.anti_amoeba_field
        field["timer"] += 0.016
        p = field["phase"]
        if p == "expand":
            # Медленный линейный рост радиуса до 200 px
            field["radius"] += field["expand_speed"]
            if field["radius"] >= field["target_radius"]:
                field["phase"] = "hold"
                field["timer"] = 0.0
                # Молнии: первая вспышка сразу, вторая — через ~0.28 сек.
                field["lightning"] = self._make_lightning(field)
                field["lightning_timer"] = 0.15
                field["flash_count"] = 1
                field["next_flash_at"] = 0.28
        elif p == "hold":
            # Замерло на 200 px и сверкает. Молнии: две вспышки.
            if field["lightning_timer"] > 0:
                field["lightning_timer"] -= 0.016
                if field["lightning_timer"] <= 0:
                    field["lightning"] = None   # текущая вспышка погасла
            # Вторая вспышка молний через короткий интервал
            if (field.get("flash_count", 0) < 2 and
                    field["timer"] >= field["next_flash_at"]):
                field["lightning"] = self._make_lightning(field)
                field["lightning_timer"] = 0.15
                field["flash_count"] += 1
                field["next_flash_at"] += 0.28
            if field["timer"] >= 0.85:
                field["phase"] = "fade"
                field["timer"] = 0.0
        elif p == "fade":
            field["radius"] *= 0.94
            if field["radius"] < 8.0:
                self.anti_amoeba_field = None

    def _draw_field(self, surface, draw_x, draw_y):
        """Рисует поле-импульс с градиентом прозрачности.

        Градиент: от центра (прозрачный) к краю (непрозрачный). Импульс рисуется
        как кольцо, чья яркость растёт от центра к периферии."""
        if self.anti_amoeba_field is None:
            return
        field = self.anti_amoeba_field
        r = int(field["radius"])
        if r <= 0:
            return

        # Базовые параметры импульса
        if field["phase"] == "hold":
            base_alpha = 200
            # Сверкание (мигание яркости)
            flicker = (int(field["timer"] * 60) % 2 == 0)
            edge_alpha = 230 if flicker else 120
        elif field["phase"] == "fade":
            edge_alpha = int(200 * max(0.0, min(1.0, field["radius"] / 200.0)))
        else:  # expand
            edge_alpha = 160

        # Рисуем кольцо с градиентом: центр прозрачный → наружу непрозрачный.
        # Используем несколько окружностей, каждая с большей альфой ближе к краю.
        surf_size = r * 2 + 8
        circ_surf = pygame.Surface((surf_size, surf_size), pygame.SRCALPHA)
        c = r + 4
        # Внешний контур — самый яркий (непрозрачный)
        pygame.draw.circle(circ_surf, (90, 200, 255, edge_alpha), (c, c), r, 2)
        # Внутренние слои: прозрачность растёт от центра к краю линейно
        for i in range(1, max(1, r // 2)):
            frac = i / (r // 2.0)          # 0 у центра → 1 у края
            rr = max(1, r - r // 2 + i)    # радиус от центра вверх
            col_alpha = int(edge_alpha * frac * 0.7)
            if col_alpha <= 2:
                continue
            pygame.draw.circle(circ_surf, (90, 200, 255, col_alpha), (c, c), rr, 1)

        # --- Молнии (яркие кривые линии от края к центру) ---
        # Появляются при достижении максимального радиуса и сверкают один раз.
        lightning = field.get("lightning")
        if lightning and field["phase"] == "hold":
            for pts in lightning:
                # Конвертируем мировые точки в координаты circ_surf
                path = []
                for (px, py) in pts:
                    sx = int(px - field["cx"] + c)
                    sy = int(py - field["cy"] + c)
                    path.append((sx, sy))
                if len(path) >= 2:
                    # Яркая бело-голубая линия со свечением
                    pygame.draw.lines(circ_surf, (200, 240, 255, 235), False, path, 2)
                    pygame.draw.lines(circ_surf, (120, 200, 255, 160), False, path, 4)

        surface.blit(circ_surf, (int(draw_x - r - 4), int(draw_y - r - 4)))

    def on_shot_damaged(self, attacker):
        """Реакция на попадание пули: корабль разворачивается к стрелку.

        Для истребителя попадание означает, что стрелок обнаружен: он начинает
        преследование (даже если выстрел пришёлся со спины, вне конуса обзора).
        Разведчик просто разворачивается к стрелку и остаётся в патруле."""
        if self.is_destroyed:
            return
        if not hasattr(attacker, 'x') or not hasattr(attacker, 'y'):
            return
        # Истребитель: сбрасываем флаги очереди/перезарядки, чтобы ответить огнём
        if hasattr(self, 'is_reloading'):
            self.is_reloading = False
        if hasattr(self, 'burst_timer'):
            self.burst_timer = 0
        # Мягкий разворот к стрелку
        dx = attacker.x - self.x
        dy = attacker.y - self.y
        dist = math.hypot(dx, dy)
        if dist > 1e-6:
            target_angle = math.degrees(math.atan2(dy, dx))
            # Плавный разворот к стрелку (мягкий старт поворота, без резкого рывка)
            diff = target_angle - self.angle
            while diff > 180:
                diff -= 360
            while diff < -180:
                diff += 360
            self.angular_velocity = math.copysign(self.max_angular_velocity * 0.5, diff)
            self.rotate_towards(target_angle)
            # Истребитель: стрелок обнаружен → начинаем преследование
            if isinstance(self, DestroyerShip):
                self.pursuit_target = attacker
                self.pursuit_state = "CHASE"
                self.last_seen_time = pygame.time.get_ticks()
                # Игрок замечен → расширяем обзор до 200°
                self.view_angle = self.view_angle_seen
            else:
                # Разведчик: игрок выстрелил по нему → начинает преследование
                self.pursue_target = attacker
                self.pursue_last_seen = pygame.time.get_ticks()

    def _drift_destroyed(self):
        """Дрейф уничтоженного корабля с сохранением коллизий с астероидами."""
        self.velocity *= SHIP_FRICTION
        self.angular_velocity *= 0.95
        if abs(self.angular_velocity) < 0.01:
            self.angular_velocity = 0.0
        self.x += self.velocity.x
        self.y += self.velocity.y
        self.x = max(self.room_left, min(self.x, self.room_right))
        self.y = max(self.room_top, min(self.y, self.room_bottom))
        self.angle += self.angular_velocity
        if self.angle > 360:
            self.angle -= 360
        elif self.angle < 0:
            self.angle += 360

        # --- КОЛЛИЗИИ С АСТЕРОИДАМИ (работают даже после уничтожения) ---
        if self.sector is not None and hasattr(self.sector, 'asteroids'):
            scout_rect = pygame.Rect(0, 0, self.rect.width, self.rect.height)
            scout_rect.center = (int(self.x), int(self.y))

            for ast in self.sector.asteroids:
                if ast.marked_for_removal:
                    continue
                if scout_rect.colliderect(ast.rect):
                    # Уничтоженный корабль всё ещё толкает астероиды
                    self.apply_impulse_to(ast, self.collision_force)
                    # И получает отскок сам
                    dx = ast.x - self.x
                    dy = ast.y - self.y
                    dist = math.hypot(dx, dy)
                    if dist > 0:
                        self.velocity.x -= (dx / dist) * 2.0
                        self.velocity.y -= (dy / dist) * 2.0
                    break

        self._update_animation()
        self._update_rect()


class DestroyerShip(ScoutShip):
    """Истребитель — патрулирует, а при сближении игрока — преследует и стреляет."""

    # Спрайт пули — устанавливается из main.py
    bullet_sprite = None

    @classmethod
    def set_bullet_sprite(cls, sprite):
        cls.bullet_sprite = sprite

    def __init__(self, x, y, idle_sprite, movement_sprites, sector_x, sector_y, room_width, room_height):
        super().__init__(x, y, idle_sprite, movement_sprites, sector_x, sector_y, room_width, room_height)

        self.loiter_duration = 1200
        self.collision_force = 14.0

        # --- СКОРОСТЬ В ЗАВИСИМОСТИ ОТ СОСТОЯНИЯ ---
        self.max_speed = 9.0            # макс. скорость преследования (9)
        self.patrol_speed_mult = 5.0 / 9.0   # рысканье: max_speed*0.556 ≈ 5.0
        self.accel_increment = 0.1     # прирост скорости за кадр при преследовании
        # Максимальная скорость поворота истребителя (2.0)
        self.max_angular_velocity = 2.0
        self.turn_acceleration = 0.06
        self.turn_speed_mult = 1.0

        # Боевые параметры
        self.detect_range = 600      # дистанция обнаружения игрока
        self.keep_distance = 200     # при сближении ближе этого — скорость падает
        self.hp = 100  # истребитель прочнее разведчика
        self.max_hp = self.hp

        # --- НОВЫЕ характеристики: обзор, очереди, перезарядка ---
        # Обзор: 60 градусов перед собой (полуширина 30° в каждую сторону от носа).
        # Когда игрок замечен (или попал в истребитель) — угол расширяется до 200°.
        self.view_angle = 60.0
        self.view_angle_idle = 60.0        # угол обзора в рысканье/патруле
        self.view_angle_seen = 200.0       # угол обзора, когда игрок обнаружен
        # Очередь: N выстрелов подряд с коротким интервалом, затем перезарядка.
        self.burst_size = 3
        self.burst_interval = 80          # мс между выстрелами в очереди
        self.reload_time = 5000           # мс перезарядка после очереди
        self.shots_fired = 0              # сколько выстрелов уже сделано в очереди
        self.burst_timer = 0              # счётчик для интервала внутри очереди (мс)
        self.ready_at = 0                 # время, когда можно начать новую очередь
        self.is_reloading = False
        # Пули: скорость и дальность утроены.
        self.bullet_speed = 10 * 3
        self.bullet_range = 400 * 3

        # Отладка: включать ли серые лучи-векторы обзора (60°) на экране.
        self.debug_show_view = True

        # Преследование заблокировано преградой — истребитель рыскает по сектору.
        self.los_blocked = False
        self.bullets = []
        self.combat_target = None

        # --- ПРЕСЛЕДОВАНИЕ ---
        self.pursuit_state = None       # None (рысканье) / "CHASE" / "CIRCLE"
        self.pursuit_target = None      # объект цели преследования
        self.last_seen_time = 0         # мс, когда цель последний раз была в обзоре
        self.lost_timeout = 10000       # 10 сек без обнаружения → вид 60° и рысканье
        # Направление круга для состояния CIRCLE (-1 влево, +1 вправо).
        self.circle_dir = 1
        # Кластер, вокруг которого кружим (куда спрятался игрок).
        self.circle_center = None
        # Скорость растёт на accel_increment за кадр до max_speed (9).
        # Пороги дистанции: ближе 250 — приостановиться, дальше 350 — снова разгон.
        self.stop_dist = 250.0          # дистанция, на которой приостанавливается
        self.resume_dist = 350.0        # дистанция, на которой снова набирает скорость

    # --- Линия видимости (LOS) ---
    def _line_of_sight_blocked(self, tx, ty):
        """True, если отрезок (self→tx,ty) пересекает какое-либо препятствие
        (астероид или крупное тело) из своего сектора."""
        if self.sector is None:
            return False
        blockers = []
        if hasattr(self.sector, 'asteroids') and self.sector.asteroids:
            blockers += self.sector.asteroids
        if hasattr(self.sector, 'objects') and self.sector.objects:
            for o in self.sector.objects:
                if getattr(o, 'marked_for_removal', False):
                    continue
                # Любой объект с координатами и размером — тело
                if hasattr(o, 'x') and hasattr(o, 'y'):
                    blockers.append(o)

        src = (self.x, self.y)
        for bl in blockers:
            if bl is self or bl is self.combat_target:
                continue
            # Центр препятствия
            bx, by = bl.x, bl.y
            # Радиус препятствия (берём размер rect или приближение)
            radius = 0
            bl_rect = getattr(bl, 'rect', None)
            if bl_rect is not None:
                radius = max(bl_rect.w, bl_rect.h) / 2.0
            else:
                sp = getattr(bl, 'sprite', None)
                if sp is not None:
                    radius = max(sp.get_width(), sp.get_height()) / 2.0
                else:
                    radius = 16
            # Минимальное расстояние от отрезка (истребитель→цель) до центра
            # препятствия. Отрезок — от self к (tx,ty), точка — центр препятствия.
            if self._seg_dist((bx, by), src, (tx, ty)) < radius:
                return True
        return False

    @staticmethod
    def _seg_dist(p, a, b):
        """Наименьшее расстояние от точки p до отрезка ab."""
        ax, ay = a
        bx, by = b
        px, py = p
        abx = bx - ax
        aby = by - ay
        denom = abx * abx + aby * aby
        if denom == 0:
            return math.hypot(px - ax, py - ay)
        t = ((px - ax) * abx + (py - ay) * aby) / denom
        t = max(0.0, min(1.0, t))
        cx = ax + t * abx
        cy = ay + t * aby
        return math.hypot(px - cx, py - cy)


    def shoot(self):
        """Стрельба очередями: 3 выстрела с коротким интервалом, затем перезарядка 5 сек."""
        if self.bullet_sprite is None:
            return

        current_time = pygame.time.get_ticks()

        # Перезарядка — ждём готовности следующей очереди
        if self.is_reloading:
            if current_time >= self.ready_at:
                self.is_reloading = False
                self.shots_fired = 0
            else:
                return

        # Если очередь хоть как-то начата (между выстрелами) — нужно уважать интервал
        if self.shots_fired > 0 and self.burst_timer > current_time:
            return

        # Очередь закончилась — начинаем перезарядку
        if self.shots_fired >= self.burst_size:
            self.is_reloading = True
            self.ready_at = current_time + self.reload_time
            return

        # Выстрел (ускоренная пуля, дальше обычной)
        new_bullet = Bullet(
            x=self.x,
            y=self.y,
            angle=self.angle,
            speed=self.bullet_speed,
            max_distance=self.bullet_range,
            base_velocity=self.velocity
        )
        new_bullet.set_sprite(self.bullet_sprite)
        self.bullets.append(new_bullet)
        self.shots_fired += 1
        # Интервал до следующего выстрела в очереди
        self.burst_timer = current_time + self.burst_interval

    def _start_loiter(self):
        """Начинает «рысканье» по сектору (как патруль)."""
        self.state = 'PICK_NEW'
        self.combat_target = None
        self.is_chasing = False
        self.returning_home = False
        self.los_blocked = False
        self.pursuit_state = None
        self.pursuit_target = None
        # Возвращаем стандартный (узкий) угол обзора и сбрасываем круг
        self.view_angle = self.view_angle_idle
        self.circle_dir = 1
        self.circle_center = None

    def _player_in_home_sector(self, target):
        """True, если цель ещё в родном секторе истребителя."""
        return (self.room_left <= target.x <= self.room_right and
                self.room_top <= target.y <= self.room_bottom)

    def _target_inside_asteroid_cluster(self, target):
        """True, если цель залетела в плотную группу астероидов (≥3 рядом).

        Используется, чтобы истребитель прекратил преследование, когда игрок
        укрылся в куче астероидов."""
        if self.sector is None or not hasattr(self.sector, 'asteroids'):
            return False
        nearby = 0
        for ast in self.sector.asteroids:
            if getattr(ast, 'marked_for_removal', False):
                continue
            if math.hypot(ast.x - target.x, ast.y - target.y) < 120:
                nearby += 1
                if nearby >= 3:
                    return True
        return False

    def update(self, dt_ms=0, target=None):
        """Обновление истребителя: рысканье по сектору и преследование цели.

        При обнаружении игрока (в конусе 60° и < 600 px) истребитель преследует:
        направляется к цели, скорость растёт на 0.01/кадр до максимальной (9).
        На дистанции ≤250 - приостанавливается; когда дистанция станет 350 -
        снова набирает скорость. Если цель пропала из вида на 5 сек - рысканье."""
        if self.is_destroyed:
            self._drift_destroyed()
            return
        now = pygame.time.get_ticks()

        # Возврат на родину: враг летит обратно в свой родной сектор.
        if self.returning_home:
            self._update_return_home()
            return

        # Обнаружение цели (видимость в текущем конусе обзора)
        target_in_view = self._target_in_view(target)

        # Флаг «цель видна истребителю»: в конусе, в радиусе и линия не перекрыта.
        # Используется для отрисовки тестовой полосы игрок→истребитель.
        self._target_visible = False
        pursuing = self.pursuit_target is not None
        target_blocked = (pursuing and
                          self._line_of_sight_blocked(self.pursuit_target.x, self.pursuit_target.y))
        if target_in_view and not target_blocked:
            self._target_visible = True

        # Игрок снова замечен — возобновляем погоню (из CIRCLE тоже) и держим 200°
        if target_in_view and not target_blocked:
            self.pursuit_target = target
            self.last_seen_time = now
            self.view_angle = self.view_angle_seen
            if self.pursuit_state in (None, "CIRCLE"):
                self.pursuit_state = "CHASE"

        # Преграда (астероид) между игроком и истребителем:
        # игрок невидим → окружить скопление (CIRCLE), медленно кружить вокруг.
        if (self.pursuit_state == "CHASE" and pursuing and target_blocked
                and not target_in_view):
            self.pursuit_state = "CIRCLE"
            self.circle_center = self._nearest_blocker_center(self.pursuit_target, now)

        # Если цель пропала из виду на 10 сек — угол обзора 60° и уход.
        # НО: пока цель физически близко (преследование при пересечении границы
        # сектора), не бросаем погоню — иначе смена self.sector заставляет
        # _line_of_sight_blocked видеть «новые» препятствия и сбрасывает погоню.
        if self.pursuit_state in ("CHASE", "CIRCLE"):
            target_p = self.pursuit_target
            far_away = True
            if target_p is not None and hasattr(target_p, 'x'):
                far_away = (math.hypot(target_p.x - self.x,
                                       target_p.y - self.y) > self.detect_range * 1.5)
            if far_away and not target_in_view and now - self.last_seen_time > self.lost_timeout:
                self._start_loiter()
                # Враг из своего сектора — возвращаемся на родину.
                self.start_return_home()

        # Преследуем цель напрямую
        if self.pursuit_state == "CHASE" and pursuing:
            self._update_pursuit()
            self._update_animation()
            self._update_rect()
            return

        # Окружаем скопление астероидов, куда спрятался игрок (медленное кружение)
        if self.pursuit_state == "CIRCLE" and pursuing:
            self._update_circle()
            self._update_animation()
            self._update_rect()
            return

        # Нет цели — рысканье (патруль) с узким обзором 60°
        self._try_shoot(target)
        super().update(dt_ms)

    def _nearest_blocker_center(self, target, now):
        """Возвращает центр ближайшего астероида, перекрывающего линию игрок→истребитель
        (относительно истребителя). Если не найдено — сам игрок."""
        best = None
        best_d = None
        if self.sector is not None and hasattr(self.sector, 'asteroids'):
            for ast in self.sector.asteroids:
                if getattr(ast, 'marked_for_removal', False):
                    continue
                if ast is self:
                    continue
                r = getattr(ast, 'rect', None)
                radius = max(r.w, r.h) / 2.0 if r is not None else 16
                if self._seg_dist((ast.x, ast.y), (self.x, self.y),
                                  (self.pursuit_target.x, self.pursuit_target.y)) < radius:
                    dist = math.hypot(ast.x - self.x, ast.y - self.y)
                    if best_d is None or dist < best_d:
                        best_d = dist
                        best = (ast.x, ast.y)
        if best is None:
            best = (target.x, target.y)
        return best

    def _update_circle(self):
        """Медленно кружит вокруг скопления астероидов, куда спрятался игрок.

        Истребитель поворачивается носом в сторону и движется по касательной
        вокруг центра кластера (circle_center), чтобы не врезаться в астероиды."""
        if self.circle_center is None:
            self._start_loiter()
            return
        cx, cy = self.circle_center
        dx = cx - self.x
        dy = cy - self.y
        d = math.hypot(dx, dy)
        if d < 1e-6:
            d = 1e-6

        radius = max(150.0, d * 1.2)   # держимся на безопасной дистанции от кластера
        # Касательное направление вокруг центра (в направлении circle_dir)
        tan = pygame.math.Vector2(-dy * self.circle_dir, dx * self.circle_dir) / d
        # Плюс умеренное движение вперёд (не слишком близко к центру)
        out = pygame.math.Vector2(dx / d, dy / d)
        desired = tan * 1.0
        if d < radius:
            desired += out * 0.6       # отходим от центра, чтобы не врезаться

        self.velocity += desired * 0.05
        spd = self.velocity.length()
        if spd > self.max_speed * 0.55:      # медленно (≈5 от макс 9)
            self.velocity.scale_to_length(self.max_speed * 0.55)
        self.is_thrusting = True

        # Нос в сторону движения
        n_ang = math.degrees(math.atan2(desired.y, desired.x))
        self.rotate_towards(n_ang)
        self.angular_velocity *= 0.95
        if abs(self.angular_velocity) < 0.01:
            self.angular_velocity = 0.0

        self.x += self.velocity.x
        self.y += self.velocity.y
        self.x = max(self.room_left, min(self.x, self.room_right))
        self.y = max(self.room_top, min(self.y, self.room_bottom))
        self.angle += self.angular_velocity
        if self.angle > 360:
            self.angle -= 360
        elif self.angle < 0:
            self.angle += 360

        # Стреляем, если цель случайно оказалась в поле зрения
        if self.pursuit_target is not None:
            self._try_shoot(self.pursuit_target)

        # Физическое столкновение с астероидами (отскок при контакте)
        self._bounce_off_asteroids()

    def _target_in_view(self, target):
        """True, если цель в конусе 60° и на дистанции < detect_range."""
        if target is None or not hasattr(target, 'x') or not hasattr(target, 'y'):
            return False
        if getattr(target, 'is_destroyed', False):
            return False
        dx = target.x - self.x
        dy = target.y - self.y
        dist = math.hypot(dx, dy)
        if dist > self.detect_range:
            return False
        to_target = math.degrees(math.atan2(dy, dx))
        angle_diff = to_target - self.angle
        while angle_diff > 180:
            angle_diff -= 360
        while angle_diff < -180:
            angle_diff += 360
        return abs(angle_diff) <= self.view_angle / 2.0

    def _update_pursuit(self):
        """Преследование: направление на цель, разгон/приостановка по дистанции.

        Также обрабатывает астероиды: средние(32)/крупные(64) образуют «пучки»
        (радиусы 32/64; пересекающиеся радиусы = один большой объект). Истребитель
        облетает такие пучки, а если цель спряталась в пучке — прерывает погоню."""
        target = self.pursuit_target
        if target is None or getattr(target, 'is_destroyed', False):
            self._start_loiter()
            self.start_return_home()
            return

        dx = target.x - self.x
        dy = target.y - self.y
        dist = math.hypot(dx, dy)
        target_angle = math.degrees(math.atan2(dy, dx))

        # Если цель залетела в пучок астероидов — прерываем преследование (рыскаем)
        if self._point_in_asteroid_cluster(target.x, target.y):
            self._start_loiter()
            self.start_return_home()
            return

        # Поворачиваем нос к цели (для стрельбы/внешнего вида)
        self.max_angular_velocity = 2.0
        self.rotate_towards(target_angle)

        # Направление движения напрямую на цель, с корректировкой на облёт пучков
        base_dir = pygame.math.Vector2(dx / dist, dy / dist) if dist > 1e-6 else pygame.math.Vector2(0, 0)
        move_dir = self._avoid_asteroid_clusters(base_dir)

        # Скорость: разгон при дистанции ≥350, приостановка при ≤250, между ними —
        # сохранение текущей скорости (рулёжка/инерция).
        if dist > self.resume_dist:
            self.velocity += move_dir * self.accel_increment
            if self.velocity.length() > self.max_speed:
                self.velocity.scale_to_length(self.max_speed)
            self.is_thrusting = True
        elif dist < self.stop_dist:
            # Приостановились (дистанция ≤250): гасим скорость
            self.velocity *= 0.94
            self.is_thrusting = False

        # Трение минимальное, т.к. скорость управляется приростом
        self.velocity *= 1.0
        self.angular_velocity *= 0.95
        if abs(self.angular_velocity) < 0.01:
            self.angular_velocity = 0.0

        # Движение
        self.x += self.velocity.x
        self.y += self.velocity.y
        # В погоне истребитель следует за игроком и может вылетать за границы
        # своего сектора; ограничиваем лишь очень широкой мировой рамкой.
        max_world = 100000
        self.x = max(-max_world, min(self.x, max_world))
        self.y = max(-max_world, min(self.y, max_world))
        self.angle += self.angular_velocity
        if self.angle > 360:
            self.angle -= 360
        elif self.angle < 0:
            self.angle += 360

        # Стрельба по цели
        self._try_shoot(target)

        # Физическое столкновение с астероидами (отскок при контакте)
        self._bounce_off_asteroids()

    def _bounce_off_asteroids(self):
        """Отскок истребителя при физическом контакте с астероидом (защита от «врезания»)."""
        if self.sector is None or not hasattr(self.sector, 'asteroids'):
            return
        ship_rect = pygame.Rect(0, 0, self.rect.width, self.rect.height)
        ship_rect.center = (int(self.x), int(self.y))
        for ast in self.sector.asteroids:
            if getattr(ast, 'marked_for_removal', False):
                continue
            if not ship_rect.colliderect(ast.rect):
                continue
            self.velocity = pygame.math.Vector2(0, 0)
            self.is_thrusting = False
            self.apply_impulse_to(ast, self.collision_force)
            # Отталкиваемся от астероида
            dx = ast.x - self.x
            dy = ast.y - self.y
            d = math.hypot(dx, dy)
            if d > 1e-6:
                self.velocity -= pygame.math.Vector2(dx / d, dy / d) * 3.0
                self.x -= (dx / d) * 4.0   # дополнительно выталкиваем изнутри
                self.y -= (dy / d) * 4.0
            break

    @staticmethod
    def _asteroid_influence(ast):
        """Возвращает (x, y, radius) астероида для влияния (маленькие не учитываем).

        Средние (32 px) — радиус 32, крупные (64 px) — радиус 64. Мелкие (16) — 0."""
        size = getattr(ast, 'size_px', 0) or 0
        if size == 32:
            return (ast.x, ast.y, 32.0)
        if size >= 64:
            return (ast.x, ast.y, 64.0)
        return None

    def _point_in_asteroid_cluster(self, px, py):
        """True, если точка (px,py) находится внутри радиуса среднего/крупного астероида
        или в пучке (где радиусы пересекаются)."""
        if self.sector is None or not hasattr(self.sector, 'asteroids'):
            return False
        for ast in self.sector.asteroids:
            if getattr(ast, 'marked_for_removal', False):
                continue
            inf = self._asteroid_influence(ast)
            if inf is None:
                continue
            ax, ay, r = inf
            if math.hypot(px - ax, py - ay) < r:
                return True
        return False

    def _avoid_asteroid_clusters(self, base_dir):
        """Смещает направление движения, чтобы облетать пучки астероидов.

        Собирает средние/крупные астероиды, пересекающиеся радиусы объединяет
        в один «большой объект» и уклоняется вперёд/в сторору от них."""
        if self.sector is None or not hasattr(self.sector, 'asteroids'):
            return base_dir
        # Все влияющие астероиды с радиусами
        obstacles = []
        for ast in self.sector.asteroids:
            if getattr(ast, 'marked_for_removal', False):
                continue
            inf = self._asteroid_influence(ast)
            if inf is not None:
                obstacles.append(inf)
        if not obstacles:
            return base_dir

        near_obstacles = []
        avoid = pygame.math.Vector2(0, 0)
        for (ax, ay, r) in obstacles:
            dax = ax - self.x
            day = ay - self.y
            d = math.hypot(dax, day)
            if d > r + 120:  # далеко — не влияет
                continue
            near_obstacles.append((ax, ay, r, d, dax, day))

        if not near_obstacles:
            return base_dir

        # Уклоняемся от ближайших препятствий: толкаем движение перпендикулярно
        for (ax, ay, r, d, dax, day) in near_obstacles:
            if d < 1e-6:
                continue
            # Направление «от астероида» (нормаль в сторону истребителя)
            n = pygame.math.Vector2(-dax, -day) / d
            avoid += n * (1.0 / max(1.0, d * 0.01))
        if avoid.length() > 1e-6:
            avoid.scale_to_length(1.0)
        result = base_dir + avoid * 0.9
        if result.length() > 1e-6:
            result.scale_to_length(1.0)
            return result
        return base_dir

    def _try_shoot(self, target):
        """Стреляет по цели, если она в конусе обзора 60° и в пределах радиуса.

        Истребитель не разворачивается к цели и не преследует её — просто ведёт
        огонь, когда цель оказывается в поле зрения."""
        if target is None or self.is_destroyed:
            return
        if not hasattr(target, 'x') or not hasattr(target, 'y'):
            return
        if getattr(target, 'is_destroyed', False):
            return
        dx = target.x - self.x
        dy = target.y - self.y
        dist = math.hypot(dx, dy)
        if dist > self.detect_range:
            return
        # Цель в конусе 60° перед носом?
        to_target = math.degrees(math.atan2(dy, dx))
        angle_diff = to_target - self.angle
        while angle_diff > 180:
            angle_diff -= 360
        while angle_diff < -180:
            angle_diff += 360
        if abs(angle_diff) <= self.view_angle / 2.0:
            # Линия огня не перекрыта преградой
            if self._line_of_sight_blocked(target.x, target.y):
                return
            self.shoot()

