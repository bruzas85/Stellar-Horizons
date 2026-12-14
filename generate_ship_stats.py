# generate_ship_stats.py
# Генерирует файл ship_stats.txt с полными характеристиками кораблей.
# Запуск: python generate_ship_stats.py  (требует headless-режим pygame)
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pygame
pygame.init()
pygame.display.set_mode((64, 64))

from sprites import get_ship_sprites
from game_objects.player import PlayerShip
from game_objects.enemy import ScoutShip, DestroyerShip
import config

ROOT = os.path.dirname(os.path.abspath(__file__))


def fmt(name, value):
    return f"  {name}: {value}"


def collect_player():
    idle, moving = get_ship_sprites(4)
    p = PlayerShip(0, 0, idle, moving)
    lines = []
    lines.append("=== КОРАБЛЬ ИГРОКА (PlayerShip) ===")
    lines.append(fmt("MAX_HP", p.max_hp))
    lines.append(fmt("HP (стартовое, = целостность корпуса)", p.hp))
    lines.append(fmt("MAX_SPEED", p.max_speed))
    lines.append(fmt("MAX_ANGULAR_VELOCITY", p.max_angular_velocity))
    lines.append(fmt("TURN_ACCELERATION", p.turn_acceleration))
    lines.append(fmt("MAX_ENERGY", p.max_energy))
    lines.append(fmt("ENERGY_PER_SHOT (config)", config.ENERGY_PER_SHOT))
    lines.append(fmt("ENERGY_REGEN_PER_SEC (config)", config.ENERGY_REGEN_PER_SEC))
    lines.append(fmt("MAX_FUEL", p.max_fuel))
    lines.append(fmt("FUEL_CONSUMPTION_PER_SEC (config)", config.FUEL_CONSUMPTION_PER_SEC))
    lines.append(fmt("MAX_RESOURCE (вместимость груза)", p.max_resource))
    lines.append(fmt("COOLDOWN_TIME (мс)", p.cooldown_time))
    lines.append(fmt("УРОН ПУЛИ (базовый, Bullet.damage)", 10))
    lines.append(fmt("ПУЛИ: дальность", 900))
    lines.append(fmt("ПУЛИ: скорость", 12))
    lines.append("МОДУЛИ (целостность 0..100):")
    for k, v in p.modules.items():
        lines.append(fmt(f"  - {k}", v))
    lines.append("СВОЙСТВА СТРЕЛЬБЫ:")
    lines.append(fmt("  weapon_power (множитель урона)", p.weapon_power))
    lines.append(fmt("  engine_power (множитель ускорения)", p.engine_power))
    lines.append(fmt("  max_speed_mult", p.max_speed_mult))
    lines.append(fmt("  radar_power", p.radar_power))
    lines.append(fmt("  cargo_capacity", p.cargo_capacity))
    lines.append(fmt("  get_scan_radius()", p.get_scan_radius()))
    return lines


def collect_scout():
    sprite = pygame.Surface((32, 32), pygame.SRCALPHA)
    s = ScoutShip(0, 0, sprite, [sprite], 0, 0, config.ROOM_WIDTH, config.ROOM_HEIGHT)
    lines = []
    lines.append("=== РАЗВЕДЧИК (ScoutShip) ===")
    lines.append(fmt("MAX_HP", s.max_hp))
    lines.append(fmt("HP", s.hp))
    lines.append(fmt("MAX_SPEED", s.max_speed))
    lines.append(fmt("MAX_ANGULAR_VELOCITY", s.max_angular_velocity))
    lines.append(fmt("TURN_ACCELERATION", s.turn_acceleration))
    lines.append(fmt("LOITER_DURATION (мс)", s.loiter_duration))
    lines.append(fmt("OBSTACLE_SCAN_RANGE", s.obstacle_scan_range))
    lines.append(fmt("AVOIDANCE_ANGLE", s.avoidance_angle))
    lines.append(fmt("COLLISION_FORCE", s.collision_force))
    lines.append(fmt("DETECT_RANGE", getattr(s, 'detect_range', '—')))
    lines.append(fmt("VIEW_ANGLE (обзор)", getattr(s, 'view_angle', '—')))
    return lines


def collect_destroyer():
    sprite = pygame.Surface((32, 32), pygame.SRCALPHA)
    d = DestroyerShip(0, 0, sprite, [sprite], 0, 0, config.ROOM_WIDTH, config.ROOM_HEIGHT)
    lines = []
    lines.append("=== ИСТРЕБИТЕЛЬ (DestroyerShip) ===")
    lines.append(fmt("MAX_HP", d.max_hp))
    lines.append(fmt("HP", d.hp))
    lines.append(fmt("MAX_SPEED", d.max_speed))
    lines.append(fmt("MAX_ANGULAR_VELOCITY", d.max_angular_velocity))
    lines.append(fmt("TURN_ACCELERATION", d.turn_acceleration))
    lines.append(fmt("LOITER_DURATION (мс)", d.loiter_duration))
    lines.append(fmt("DETECT_RANGE", d.detect_range))
    lines.append(fmt("KEEP_DISTANCE", d.keep_distance))
    lines.append(fmt("VIEW_ANGLE (обзор, град)", d.view_angle))
    lines.append(fmt("ПУЛИ: скорость", d.bullet_speed))
    lines.append(fmt("ПУЛИ: дальность", d.bullet_range))
    lines.append(fmt("ОЧЕРЕДЬ (burst_size)", d.burst_size))
    lines.append(fmt("ИНТЕРВАЛ В ОЧЕРЕДИ (мс)", d.burst_interval))
    lines.append(fmt("ПЕРЕЗАРЯДКА (мс)", d.reload_time))
    lines.append(fmt("ПАТРУЛЬНАЯ СКОРОСТЬ (рысканье)", d.max_speed * d.patrol_speed_mult))
    lines.append(fmt("ПОГОНЯ: прирост скорости/кадр", d.accel_increment))
    lines.append(fmt("ПОГОНЯ: дистанция остановки (px)", d.stop_dist))
    lines.append(fmt("ПОГОНЯ: дистанция возобновления (px)", d.resume_dist))
    lines.append(fmt("ПОГОНЯ: timeout без цели (мс)", d.lost_timeout))
    lines.append(fmt("COLLISION_FORCE", d.collision_force))
    return lines


def main():
    out = []
    out.append("ХАРАКТЕРИСТИКИ КОРАБЛЕЙ — Stellar Horizons")
    out.append("=" * 50)
    out += collect_player()
    out.append("")
    out += collect_scout()
    out.append("")
    out += collect_destroyer()
    out.append("")
    out.append("Источник: фактические значения из кода (config.py / game_objects).")

    text = "\n".join(out)
    path = os.path.join(ROOT, "ship_stats.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print("Сохранено:", path)


if __name__ == "__main__":
    main()