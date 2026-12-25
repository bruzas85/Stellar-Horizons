# game_objects/shadowblade.py
# Корабль ShadowBlade — пока без движения, стоит в стартовой комнате (0, 0)
# с анимированным свечением двигателей.
#
# Спрайты (assets/ships/debris/):
#   ShadowBlade.png                  — корпус (64x64), нос смотрит вверх
#   ShadowBlade_engine_glow_00..03   — 4 кадра анимации свечения двигателей (64x64)
# Свечение совпадает по рамке с корпусом (нарисовано внизу кадра), поэтому
# рисуются оба спрайта с общим центром, свечение — под корпусом.
import os
import pygame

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


def _load_sprite(fname):
    """Загружает спрайт из assets/ships/debris (или None, если файла нет)."""
    path = os.path.join(_ASSETS_DIR, fname)
    try:
        return pygame.image.load(path).convert_alpha()
    except Exception:
        return None


class ShadowBlade:
    """Неподвижный корабль ShadowBlade с анимацией свечения двигателей."""

    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.angle = 0.0
        self.is_destroyed = False

        self.sprite = _load_sprite(SHIP_SPRITE_FILE)
        self.glow_sprites = [_load_sprite(f) for f in GLOW_SPRITE_FILES]
        self.glow_index = 0
        self.glow_anim_timer = 0

    def update(self):
        """Анимация свечения двигателей (корабль не движется)."""
        frames = [f for f in self.glow_sprites if f is not None]
        if not frames:
            return
        self.glow_anim_timer += 1
        if self.glow_anim_timer >= GLOW_FRAME_MS / 16.0:
            self.glow_anim_timer = 0
            self.glow_index = (self.glow_index + 1) % len(frames)

    def draw(self, surface, camera):
        """Рисует свечение двигателей под корпусом и сам корпус."""
        cam_x, cam_y = camera.x, camera.y
        cx = int(self.x - cam_x)
        cy = int(self.y - cam_y)

        glow_frames = [f for f in self.glow_sprites if f is not None]
        if glow_frames:
            glow = glow_frames[self.glow_index % len(glow_frames)]
            surface.blit(glow, glow.get_rect(center=(cx, cy)))

        if self.sprite is not None:
            surface.blit(self.sprite, self.sprite.get_rect(center=(cx, cy)))
