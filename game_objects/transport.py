# game_objects/transport.py
import pygame
import math
import random

from config import SHIP_ACCELERATION
from game_objects.enemy import DestroyerShip


class TransportShip:
    """Транспортник каравана.

    Идёт в случайном направлении по сектору в 2 раза медленнее корабля игрока
    (базовая max_speed ~3.0 против 6.0 у разведчика). При атаке игроком
    ускоряется (тревога): через TREMBLE_WINDOW секунд в секторе появляются
    истребители, которые ищут и атакуют игрока.
    """

    def __init__(self, x, y, idle_sprite, movement_sprites, sector_x, sector_y,
                 room_width, room_height, flight_angle=None):
        self.x = x
        self.y = y
        self.angle = flight_angle if flight_angle is not None else random.uniform(0, 360)
        self.velocity = pygame.math.Vector2(0, 0)
        self.angular_velocity = 0.0

        # Скорость: примерно вдвое медленнее корабля игрока (мировой max_speed 8).
        self.max_speed = 3.0
        self.max_angular_velocity = 1.5
        self.turn_acceleration = 0.15

        self.idle_sprite = idle_sprite
        self.movement_sprites = movement_sprites
        self.original_image = idle_sprite

        self.state = "TRAVEL"
        self.flight_angle = self.angle

        self.is_destroyed = False
        self.is_thrusting = False
        self.highlight_radius = 128
        self.highlight_thickness = 1
        self.highlight_alpha = 70
        self.highlight_color = (211, 211, 211)
        self.destroyed_sprite = None

        # Тревога (игрок атаковал караван)
        self.alerted = False          # караван ускорился/разбегается
        self.alert_time = None        # момент атаки (для спавна истребителей)

        self.sector = None
        self.room_left = sector_x * room_width
        self.room_right = (sector_x + 1) * room_width
        self.room_top = sector_y * room_height
        self.room_bottom = (sector_y + 1) * room_height

        self.animation_index = 0
        self.animation_timer = 0

        self._update_rect()

    def set_sector(self, sector):
        self.sector = sector

    def set_destroyed_sprite(self, sprite):
        self.destroyed_sprite = sprite

    def _update_rect(self):
        w = self.original_image.get_width()
        h = self.original_image.get_height()
        self.rect = pygame.Rect(0, 0, w, h)
        self.rect.center = (int(self.x), int(self.y))

    def take_damage(self, amount):
        if self.is_destroyed:
            return
        self.alert()  # любое попадание — атака на караван
        self.hp = getattr(self, "hp", 100) - amount
        if self.hp <= 0:
            self.hp = 0
            self.is_destroyed = True
            self.velocity = pygame.math.Vector2(0, 0)

    def alert(self):
        """Помечает караван атакованным: ускоряет транспортники и готовит спавн."""
        if not self.alerted:
            self.alerted = True
            self.alert_time = pygame.time.get_ticks() / 1000.0
        # Разбегаемся в случайном направлении
        if random.random() < 0.2:
            self.flight_angle = random.uniform(0, 360)

    def update(self, dt_ms=0, target=None):
        if self.is_destroyed:
            self.velocity *= 0.98
            self.x += self.velocity.x
            self.y += self.velocity.y
            self._update_rect()
            return

        # В тревоге ускоряемся
        effective_max = self.max_speed
        if self.alerted:
            effective_max = self.max_speed * 2.2  # заметно быстрее

        # Плавный поворот к текущему курсу
        diff = self.flight_angle - self.angle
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
        self.angle += self.angular_velocity

        # Движение вперёд
        rad = math.radians(self.angle)
        direction = pygame.math.Vector2(math.cos(rad), math.sin(rad))
        self.velocity += direction * SHIP_ACCELERATION
        if self.velocity.length() > effective_max:
            self.velocity.scale_to_length(effective_max)
        self.is_thrusting = True

        # Трение
        self.velocity *= 0.98
        self.x += self.velocity.x
        self.y += self.velocity.y

        # НЕ ограничиваем по комнате: транспортники продолжают движение за границы
        # сектора, но уходим от центра при выходе, чтобы караван не забредал бесконечно.

        self._update_animation()
        self._update_rect()

    def _update_animation(self):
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

    def draw(self, surface, camera):
        if isinstance(camera, tuple):
            cam_x, cam_y = camera
        else:
            cam_x, cam_y = camera.x, camera.y
        draw_x = self.x - cam_x
        draw_y = self.y - cam_y
        rotated = pygame.transform.rotate(self.original_image, -self.angle)
        rect = rotated.get_rect(center=(int(draw_x), int(draw_y)))
        surface.blit(rotated, rect)