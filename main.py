# main.py
import pygame
import sys
import os
import math
import random

from config import ROOM_WIDTH, ROOM_HEIGHT, CAMERA_WIDTH, CAMERA_HEIGHT
from config import WORLD_WIDTH, WORLD_HEIGHT, COSMIC_ZOOM
from config import PLANET_ROOM_WIDTH, PLANET_ROOM_HEIGHT
from game_objects.static_ship import StaticShip
from sprites import get_backgrounds, get_ship_sprites, get_asteroid_sprites, get_warden_sprites, get_explosion_sprites, get_player_destroyed_sprite, get_drone_sprite, get_scan_sprites
from sprites import get_anim_explosion_sprites
from sprites import get_crystal_sprite
from game_objects.crystal import Crystal
from game_objects.player import PlayerShip
from world.generator import WorldGenerator
from game_objects.static_planet import StaticPlanet
from game_objects.station import Station
from config import RESOURCE_ICONS, REPAIR_COST_PER_PERCENT, REPAIR_RESOURCE_TYPE
from game_objects.rocket import Rocket
from game_objects.enemy import DestroyerShip, ScoutShip
from game_objects.warden import WardenShip
from sprites import get_rocket_sprites,get_orbital_warden_debris_sprites
from game_objects.explosion import Explosion
from sprites import get_sparks_sprites
from game_objects.drone import ScanDrone, RepairDrone
from game_objects.amoeba import SpaceAmoeba
from game_objects.debris import ShipDebris
from game_objects.transport import TransportShip
from game_objects.comp_test_ship import CompTestShip
from sprites import get_destroyer_debris_sprites, get_scout_debris_sprites
from ui_config import HUD_NEON, HUD_GLOW, HUD_TEXT, HUD_BG_ALPHA, HUD_BORDER_WIDTH, HUD_GAP, HUD_NOISE_INTENSITY, HUD_NOISE_LINE_ALPHA, HUD_GLOW_OVERLAY_ALPHA
from ship_overview import ShipOverviewMenu


from game_objects.bullet import Bullet


def draw_hud(screen, player, font, resource_surfaces, start_x, y_offset=20):
    x = start_x
    y = y_offset
    resource_order = ["metal", "precious", "steel", "crystal", "mineral", "uranium"]

    for name in resource_order:
        count = player.inventory.get(name, 0)
        if name not in resource_surfaces:
            continue

        icon = resource_surfaces[name]
        # Масштабируем иконку до 15x15 если нужно
        if icon.get_width() != 15 or icon.get_height() != 15:
            icon = pygame.transform.smoothscale(icon, (15, 15))

        screen.blit(icon, (x, y))
        text_x = x + icon.get_width() + 4
        text_y = y
        text_surf = font.render(str(count), True, (255, 255, 255))
        screen.blit(text_surf, (text_x, text_y))
        x += 60


def _draw_destroyer_view_rays(surface, destroyer, camera):
    """Отрисовывает лучи обзора истребителя (конус 60° перед носом) — отладка."""
    length = destroyer.detect_range
    base_ang = math.radians(destroyer.angle)
    half = math.radians(destroyer.view_angle / 2.0)
    cx = int(destroyer.x - camera.x)
    cy = int(destroyer.y - camera.y)
    color = (200, 200, 200)
    # Три луча: левый край, центр, правый край конуса
    for da in (-half, 0.0, half):
        ang = base_ang + da
        ex = int(destroyer.x + math.cos(ang) * length - camera.x)
        ey = int(destroyer.y + math.sin(ang) * length - camera.y)
        pygame.draw.line(surface, color, (cx, cy), (ex, ey), 1)


def draw_hologram_cursor(surface):
    """Рисует голографический прицел-курсор поверх экрана в стиле HUD корабля.

    Рисуется в экранных координатах (не масштабируется зумом). Тонкое кольцо,
    четыре коротких деликатных перекрестных штриха, приглушённое свечение."""
    mx, my = pygame.mouse.get_pos()
    t = pygame.time.get_ticks() / 1000.0

    # Тонкий аккуратный неон — слегка полупрозрачный, без тяжёлого свечения.
    color = (*HUD_NEON[:3], 190)
    glow = (*HUD_GLOW[:3], 45)

    # Радиус кольца спокойно «дышит» (очень мягкая пульсация)
    R = 11 + int(math.sin(t * 3) * 1)

    # Лёгкое внешнее свечение (тонкое, деликатное)
    glow_surf = pygame.Surface((R * 4, R * 4), pygame.SRCALPHA)
    pygame.draw.circle(glow_surf, glow, (R * 2, R * 2), R, 1)
    surface.blit(glow_surf, (mx - R * 2, my - R * 2), special_flags=pygame.BLEND_ADD)

    # Тонкое кольцо
    pygame.draw.circle(surface, color, (mx, my), R, 1)

    # 4 аккуратных штриха по сторонам (короткие, тонкие) — как мягкое перекрестие
    tick = 3
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        pygame.draw.line(surface, color,
                         (mx + dx * (R), my + dy * (R)),
                         (mx + dx * (R + tick), my + dy * (R + tick)), 1)

    # Центральная точка (меньше, чтобы не было «жирно»)
    pygame.draw.circle(surface, color, (mx, my), 1)


def main():
    pygame.init()
    screen = pygame.display.set_mode((CAMERA_WIDTH, CAMERA_HEIGHT))
    pygame.display.set_caption('Stellar Horizons - Asteroid Belt')
    clock = pygame.time.Clock()
    # Системный курсор остаётся видимым в стартовом меню (показывается до входа
    # в игру). В игровом цикле он скрывается и заменяется голографическим прицелом.

    backgrounds = get_backgrounds()
    idle_sprite, movement_sprites = get_ship_sprites(4)
    asteroid_sprites = get_asteroid_sprites()
    crystal_sprite = get_crystal_sprite()
    warden_idle, warden_anim = get_warden_sprites()

    wreck_path = "assets/ships/class_3/destroyer_128px_idle.png"
    wreck_sprite = None
    try:
        wreck_sprite = pygame.image.load(wreck_path).convert_alpha()
        print(f"[SUCCESS] Спрайт корабля загружен: {wreck_path}")
    except FileNotFoundError:
        print(f"[ERROR] Не удалось найти спрайт корабля по пути: {wreck_path}")

    # Спрайт целого корабля из наброска — используется как схема обломка после сканирования.
    hull_sprite_path = "class_ships_3/dest_mod01_s128_anim00.png"
    wreck_schema_sprite = None
    if os.path.exists(hull_sprite_path):
        try:
            wreck_schema_sprite = pygame.image.load(hull_sprite_path).convert_alpha()
            print(f"[SUCCESS] Спрайт схемы обломка загружен: {hull_sprite_path}")
        except Exception as e:
            print(f"[ERROR] Не удалось загрузить схему обломка: {e}")
    else:
        print(f"[WARN] Спрайт схемы обломка не найден: {hull_sprite_path}")

    planet_path = "assets/planets/habitable/planet_lariona_512px.png"
    planet_sprite = None
    try:
        planet_sprite = pygame.image.load(planet_path).convert_alpha()
        print(f"[SUCCESS] Спрайт планеты загружен: {planet_path}")
    except FileNotFoundError:
        print(f"[ERROR] Не удалось найти спрайт планеты: {planet_path}")

    station_path = "assets/stations/station_fuel_256px.png"
    station_sprite = None
    try:
        station_sprite = pygame.image.load(station_path).convert_alpha()
        print(f"[SUCCESS] Спрайт станции загружен: {station_path}")
    except FileNotFoundError:
        print(f"[ERROR] Не удалось найти спрайт станции по пути: {station_path}")

    bullet_path = "assets/projectiles/shot_16px_mod1.png"
    bullet_sprite = None
    try:
        bullet_sprite = pygame.image.load(bullet_path).convert_alpha()
        from game_objects.enemy import DestroyerShip
        DestroyerShip.set_bullet_sprite(bullet_sprite)
        rocket_sprites = get_rocket_sprites()
        explosion_sprites = get_explosion_sprites()
        anim_explosion_sprites = get_anim_explosion_sprites()
        sparks_sprites = get_sparks_sprites()

        explosions = []
        player_destroyed_sprite = get_player_destroyed_sprite()
        drone_sprite = get_drone_sprite()
        scan_sprites = get_scan_sprites()

        # Спрайты для транспортников каравана: берём разведчика/истребитель
        # и увеличиваем, чтобы транспортник выглядел крупнее.
        from sprites import get_scout_sprites, get_destroyer_sprites
        _convoy_idle, _convoy_anim = get_scout_sprites()
        try:
            transport_idle = pygame.transform.smoothscale(_convoy_idle, (_convoy_idle.get_width() * 2, _convoy_idle.get_height() * 2))
            transport_anim = [pygame.transform.smoothscale(f, (f.get_width() * 2, f.get_height() * 2)) for f in _convoy_anim]
        except Exception:
            transport_idle = _convoy_idle
            transport_anim = _convoy_anim
        transport_destroyed = None
        # Истребители, защищающие караван — обычные истребители.
        interceptor_idle, interceptor_anim = get_destroyer_sprites()



        print(f"[SUCCESS] Спрайт выстрела загружен: {bullet_path}")
    except FileNotFoundError:
        print("[WARNING] Не удалось найти выстрел. Используется заглушка.")
        bullet_sprite = pygame.Surface((16, 16))
        bullet_sprite.fill((255, 0, 0))

    trail_path = "assets/projectiles/trail_roket01.png"
    trail_sprite = None
    try:
        trail_sprite = pygame.image.load(trail_path).convert_alpha()
        print(f"[SUCCESS] Trail sprite loaded: {trail_path}")
    except FileNotFoundError:
        print(f"[WARNING] Trail sprite not found: {trail_path}. Will use circles instead.")

    resource_surfaces = {}
    for name, path in RESOURCE_ICONS.items():
        try:
            if os.path.exists(path):
                surf = pygame.image.load(path).convert_alpha()
                surf = pygame.transform.smoothscale(surf, (24, 24))
                resource_surfaces[name] = surf
            else:
                raise FileNotFoundError
        except Exception:
            placeholder = pygame.Surface((24, 24))
            placeholder.fill((150, 150, 150))
            resource_surfaces[name] = placeholder

    font_hud = pygame.font.SysFont('Arial', 15, bold=False)
    font_debug = pygame.font.SysFont('Arial', 16)
    font_ui = pygame.font.SysFont('Arial', 18, bold=True)


    player = PlayerShip(
        x=ROOM_WIDTH // 2,
        y=ROOM_HEIGHT // 2,
        idle_sprite=idle_sprite,
        movement_sprites=movement_sprites
    )
    player.set_destroyed_sprite(player_destroyed_sprite)


    generator = WorldGenerator()
    camera = pygame.Rect(0, 0, WORLD_WIDTH, WORLD_HEIGHT)
    # Буфер для зум-out: игровая сцена космоса рисуется сюда, затем сжимается в окно.
    # Прозрачный фон: звёзды рисуются отдельно на экране (не масштабируются зумом).
    world_surf = pygame.Surface((WORLD_WIDTH, WORLD_HEIGHT), pygame.SRCALPHA)
    # Приближение/отдаление камеры по клавише Z — плавное.
    # zoom_level: множитель размера буфера (1.0 = вплотную к окну, COSMIC_ZOOM =
    # отдалено). zoom_target — куда плавно стремимся, zoom_in — переключатель.
    zoom_level = float(COSMIC_ZOOM)
    zoom_target = float(COSMIC_ZOOM)
    zoom_in = False
    zoom_speed = 0.008     # скорость плавной анимации зума за кадр (плавно)
    fire_rocket = False
    rockets = []
    debris_list = []
    crystals = []
    destroyer_debris_sprites = get_destroyer_debris_sprites()
    scout_debris_sprites = get_scout_debris_sprites()
    # Загрузка осколков Орбитального Стража (19 штук)
    orbital_warden_debris_sprites = get_orbital_warden_debris_sprites()
    print(f"[INIT] Загружено {len(orbital_warden_debris_sprites)} спрайтов осколков Orbital Warden")

    warden_list = []
    warden_spawned = False



    locked_target = None
    running = True
    paused = False
    pause_quit_rect = pygame.Rect(0, 0, 0, 0)
    pause_save_rect = pygame.Rect(0, 0, 0, 0)

    trigger_distance_x = ROOM_WIDTH - 50
    trigger_distance_y = ROOM_HEIGHT - 50
    last_space_pos = (player.x, player.y)
    player_mass = 64.0  # Масса корабля для расчёта импульса

    # Константа дистанции подсветки (как ты просил)
    INTERACTION_MAX_DIST = 250
    INTERACTION_MAX_DIST_SQ = INTERACTION_MAX_DIST ** 2
    REPAIR_MENU_OFFSET_X = 240  # Смещение вправо в пикселях

    # Переменную нужно создать ДО цикла (где-нибудь рядом с running = True)
    show_scout_indicator = False
    # --- UI ОБЛОМКА ---
    ui_active = False
    ui_target_wreck = None
    ui_target_sector = None
    repair_menu_active = False  # Открыто ли окно расчета стоимости?
    repair_target_module = None  # Какой модуль чиним ("Корпус", "Броня" и т.д.)
    repair_needed_amount = 0  # Сколько ресурсов нужно
    drones = []
    # Список ремонтных дронов
    repair_drones = []
    # Словарь для отслеживания активных ремонтов: { (ship_id, module_name): True }
    active_repairs = {}

    # --- КАРАВАН ТРАНСПОРТНИКОВ В СЕКТОРЕ (-2, -2) ---
    convoy_ships = []          # транспортники каравана
    convoy_interceptors = []   # истребители, атакующие игрока после нападения
    convoy_spawned = False     # караван ещё не создавался
    convoy_alive = True        # караван жив (не расформирован/не уничтожен)
    convoy_last_seen = None    # время последнего контакта игрока с караваном
    convoy_spawn_done = False  # истребители уже заспавнены после атаки

    # У корабля на борту один дрон: если он занят (сканирует или чинит), новый
    # запустить нельзя. Учитываем и скан-дроны, и ремонтные.
    def is_drone_busy():
        for d in drones:
            if d.state != "done":
                return True
        for rd in repair_drones:
            if rd.state != "DONE" and rd.state != "RETURNING":
                return True
        return False
    ui_mode = "wreck"
    storage_deposit_rects = {}
    storage_withdraw_rects = {}
    storage_switch_rect = pygame.Rect(0, 0, 0, 0)
    storage_repair_switch_rect = pygame.Rect(0, 0, 0, 0)
    pilot_button_rect = pygame.Rect(0, 0, 0, 0)

    # --- МЕНЮ ДИАГНОСТИКИ/РЕМОНТА КОРАБЛЯ (предистория) ---
    ship_menu = ShipOverviewMenu()
    # Время (мс), когда было показано сообщение о запрете меню в режиме zoom.
    zoom_block_msg_time = 0
    # --- СХЕМА ОБЛОМКА: отдельный экземпляр меню со схемой осколка (после сканирования) ---
    wreck_ship_menu = ShipOverviewMenu()

    # При ремонте модуля обломка вылетает дрон-ремонтник с лучами-сваркой.
    def _launch_wreck_repair_drone(module_key, repair_percent):
        wreck = wreck_ship_menu.owner
        if wreck is None:
            return
        # Не запускаем, если модуль уже полностью исправен
        cur = wreck.modules.get(module_key, 0)
        if cur >= 100:
            return
        # Дрон один на корабле: если занят (сканирует или чинит) — не запускаем
        if is_drone_busy():
            print("[WARNING] Дрон занят (сканирование или ремонт) — дождитесь его.")
            return
        try:
            new_drone = RepairDrone(
                player.x,
                player.y,
                wreck,
                module_key,
                drone_sprite,
                return_target=player,
                repair_amount=repair_percent
            )
            repair_drones.append(new_drone)
            print(f"[DRONE] Дрон-ремонтник вылетел чинить '{module_key}' (+{repair_percent}%)")
        except Exception as e:
            print(f"[ERROR] Ошибка создания дрона-ремонтника: {e}")

    wreck_ship_menu.on_repaired = _launch_wreck_repair_drone

    # --- СОХРАНЕНИЕ ПРОГРЕССА ---
    save_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "savegame.json")

    def save_game():
        """Сохраняет прогресс игрока в JSON-файл с отметкой времени."""
        import json, time, datetime
        data = {
            "x": player.x,
            "y": player.y,
            "angle": player.angle,
            "hp": player.hp,
            "max_hp": player.max_hp,
            "energy": player.energy,
            "max_energy": player.max_energy,
            "fuel": player.fuel,
            "max_fuel": player.max_fuel,
            "resources": dict(player.inventory),
            "modules": dict(player.modules),
            "save_time": time.time(),
            "save_date": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        try:
            with open(save_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            print(f"[SAVE] Прогресс сохранён в {save_path}")
        except Exception as e:
            print(f"[ERROR] Не удалось сохранить прогресс: {e}")

    def load_game(path=None):
        """Загружает прогресс игрока из JSON-файла. Возвращает True при успехе.

        path — путь к конкретному сейву (выбранному в меню загрузки);
        если не указан — используется стандартный save_path.
        """
        import json
        src = path or save_path
        if not os.path.exists(src):
            print("[LOAD] Файл сохранения не найден")
            return False
        try:
            with open(src, "r", encoding="utf-8") as f:
                data = json.load(f)
            player.x = data.get("x", player.x)
            player.y = data.get("y", player.y)
            player.angle = data.get("angle", player.angle)
            player.energy = data.get("energy", player.energy)
            player.max_energy = data.get("max_energy", player.max_energy)
            player.fuel = data.get("fuel", player.fuel)
            player.max_fuel = data.get("max_fuel", player.max_fuel)
            res = data.get("resources", {})
            for k in player.inventory:
                if k in res:
                    player.inventory[k] = res[k]
            mods = data.get("modules", {})
            for k in player.modules:
                if k in mods:
                    player.modules[k] = mods[k]
            if "radar" in mods:
                player.modules["radar"] = mods["radar"]
                player.modules["cargo"] = mods.get("cargo", player.modules["cargo"])
            # HP жёстко привязан к целостности корпуса (ремонт корпуса →
            # восстановление HP при запуске дрона). Повторно выводим HP из модулей.
            player._recompute_hp()
            player._update_rect()
            print(f"[LOAD] Прогресс загружен: pos=({player.x},{player.y})")
            return True
        except Exception as e:
            print(f"[ERROR] Не удалось загрузить прогресс: {e}")
            return False

    # При ремонте модуля корабля игрока тоже вылетает дрон-ремонтник.
    def _launch_player_repair_drone(module_key, repair_percent):
        if player.modules.get(module_key, 0) >= 100:
            return
        # Дрон один на корабле: если занят (сканирует или чинит) — не запускаем
        if is_drone_busy():
            print("[WARNING] Дрон занят (сканирование или ремонт) — дождитесь его.")
            return
        try:
            new_drone = RepairDrone(
                player.x,
                player.y,
                player,
                module_key,
                drone_sprite,
                return_target=player,
                repair_amount=repair_percent,
                speed_mult=3.0  # ремонт корабля игрока в 3 раза быстрее (для тестовой игры)
            )
            repair_drones.append(new_drone)
            print(f"[DRONE] Дрон-ремонтник вылетел чинить корабль игрока '{module_key}' (+{repair_percent}%)")
        except Exception as e:
            print(f"[ERROR] Ошибка создания дрона-ремонтника (игрок): {e}")

    ship_menu.on_repaired = _launch_player_repair_drone
    # (предупреждение об утечке топлива убрано)

    btn_w, btn_h = 240, 36
    cx_ui = CAMERA_WIDTH // 2
    cy_ui = CAMERA_HEIGHT // 2
    scan_button_rect = pygame.Rect(cx_ui - btn_w // 2, cy_ui - btn_h - 5, btn_w, btn_h)
    disassemble_button_rect = pygame.Rect(cx_ui - btn_w // 2, cy_ui + 5, btn_w, btn_h)

    def draw_hologram_button(surface, text, x, y, width, height, time_offset):
        """
        Рисует одну кнопку в стиле голограммы.
        """
        # Создаём прозрачную поверхность кнопки
        btn_surf = pygame.Surface((width, height), pygame.SRCALPHA)

        # Полупрозрачный фон
        bg_color = (*HUD_NEON[:3], HUD_BG_ALPHA)
        btn_surf.fill(bg_color)

        # Неоновая рамка
        rect = pygame.Rect(0, 0, width, height)
        pygame.draw.rect(btn_surf, HUD_NEON, rect, HUD_BORDER_WIDTH)

        # Текст (моноширинный шрифт — стиль «техно»)
        font = pygame.font.SysFont("consolas", 16, bold=True)  # Чуть меньше шрифт
        text_surf = font.render(text, True, HUD_TEXT)
        text_rect = text_surf.get_rect(center=(width // 2, height // 2))
        btn_surf.blit(text_surf, text_rect)

        # Эффект помех (горизонтальные линии)
        noise_intensity = HUD_NOISE_INTENSITY
        for i in range(0, height, 6):
            shift = math.sin(time_offset * 2 + i * 0.5) * noise_intensity
            line_y = i + int(shift)
            if 0 <= line_y < height:
                line_color = (*HUD_GLOW, HUD_NOISE_LINE_ALPHA)
                pygame.draw.line(btn_surf, line_color, (0, line_y), (width, line_y))

        # Лёгкое свечение (bloom-эффект)
        glow_surf = btn_surf.copy()
        glow_color = (*HUD_GLOW, HUD_GLOW_OVERLAY_ALPHA)
        overlay = pygame.Surface((width, height), pygame.SRCALPHA)
        overlay.fill(glow_color)
        glow_surf.blit(overlay, (0, 0), special_flags=pygame.BLEND_ADD)

        # Рисуем готовую кнопку на основной поверхности
        surface.blit(glow_surf, (x, y))

    def draw_hologram_scan_report(surface, ship_name, modules, x, y, time_offset, buttons_rects):
        """
        Рисует отчёт сканирования как набор кнопок модулей.
        buttons_rects: словарь { 'Название': pygame.Rect }, заполняется здесь.
        Возвращает Y-координату низа последней кнопки.
        """
        font_header = pygame.font.SysFont("consolas", 18, bold=True)
        font_body = pygame.font.SysFont("consolas", 14, bold=True)

        # 1. Заголовок
        header_surf = font_header.render(ship_name, True, HUD_NEON)
        surface.blit(header_surf, (x, y))

        # 2. Рисуем кнопки для каждого модуля
        start_y = y + 26
        btn_w = 180
        btn_h = 24
        gap_y = 6

        current_y = start_y

        # Очищаем словарь кнопок перед перерисовкой
        buttons_rects.clear()

        for mod_name, integrity in modules.items():
            # Формируем текст кнопки: "Броня — 32%"
            text = f"{mod_name} — {integrity}%"

            # Создаем Rect для этой кнопки (для проверки кликов)
            btn_rect = pygame.Rect(x, current_y, btn_w, btn_h)
            buttons_rects[mod_name] = btn_rect

            # Рисуем саму кнопку (используем нашу функцию отрисовки)
            # Передаем текст и координаты
            draw_hologram_button(surface, text, x, current_y, btn_w, btn_h, time_offset)

            current_y += btn_h + gap_y

        return current_y

    def draw_repair_cost_menu(surface, wreck, module_name, needed_amount, x, y, time_offset):
        """
        Рисует окно с расчетом стоимости ремонта.
        Показывает требуемое количество и наличие ресурса у игрока.
        """
        font_title = pygame.font.SysFont("consolas", 16, bold=True)
        font_body = pygame.font.SysFont("consolas", 14)

        title_text = f"РЕМОНТ: {module_name}"
        title_surf = font_title.render(title_text, True, HUD_NEON)

        res_icon = resource_surfaces.get(REPAIR_RESOURCE_TYPE)
        if not res_icon:
            res_icon = pygame.Surface((24, 24))
            res_icon.fill((150, 150, 150))

        available = player.inventory.get(REPAIR_RESOURCE_TYPE, 0)
        needed_int = int(needed_amount)

        if available >= needed_int:
            cost_color = HUD_TEXT
            cost_text = f"Требуется: {needed_int} ед."
        else:
            can_repair = int(available / REPAIR_COST_PER_PERCENT)
            cost_color = (255, 200, 80)
            cost_text = f"Требуется: {needed_int} ед. (есть: {available})"

        cost_surf = font_body.render(cost_text, True, cost_color)

        # Подсказка о частичном ремонте
        if available < needed_int and available > 0:
            partial_text = f"Будет восстановлено: +{can_repair}%"
            partial_surf = font_body.render(partial_text, True, (255, 200, 80))
        elif available == 0:
            partial_text = "Недостаточно металла!"
            partial_surf = font_body.render(partial_text, True, (255, 80, 80))
        else:
            partial_text = "Полное восстановление: +100%"
            partial_surf = font_body.render(partial_text, True, (100, 255, 100))

        win_w = 260
        win_h = 110

        win_surf = pygame.Surface((win_w, win_h), pygame.SRCALPHA)
        win_surf.fill((*HUD_NEON[:3], HUD_BG_ALPHA))
        pygame.draw.rect(win_surf, HUD_NEON, (0, 0, win_w, win_h), HUD_BORDER_WIDTH)

        for i in range(0, win_h, 6):
            shift = math.sin(time_offset * 2 + i * 0.5) * HUD_NOISE_INTENSITY
            line_y = i + int(shift)
            if 0 <= line_y < win_h:
                pygame.draw.line(win_surf, (*HUD_GLOW, HUD_NOISE_LINE_ALPHA),
                                 (0, line_y), (win_w, line_y))

        win_surf.blit(title_surf, (10, 8))
        win_surf.blit(res_icon, (10, 30))
        win_surf.blit(cost_surf, (res_icon.get_width() + 20, 33))
        win_surf.blit(partial_surf, (10, 56))

        btn_w, btn_h = 200, 26
        btn_x = (win_w - btn_w) // 2
        btn_y = win_h - btn_h - 8

        btn_surf = pygame.Surface((btn_w, btn_h), pygame.SRCALPHA)
        btn_surf.fill((*HUD_NEON[:3], HUD_BG_ALPHA))
        pygame.draw.rect(btn_surf, HUD_NEON, (0, 0, btn_w, btn_h), HUD_BORDER_WIDTH)

        if available > 0:
            btn_text = font_body.render("РЕМОНТИРОВАТЬ", True, HUD_TEXT)
        else:
            btn_text = font_body.render("НЕТ МЕТАЛЛА", True, (255, 80, 80))

        btn_text_rect = btn_text.get_rect(center=(btn_w // 2, btn_h // 2))
        btn_surf.blit(btn_text, btn_text_rect)
        win_surf.blit(btn_surf, (btn_x, btn_y))

        surface.blit(win_surf, (x, y))

    def draw_repair_progress_bar(surface, wreck, drones, camera, time_offset):
        """Рисует полосу прогресса ремонта над обломком, если активен дрон-ремонтник."""
        # Ищем активный дрон-ремонтник для этого обломка
        active_drone = None
        for rd in drones:
            if rd.target_ship is wreck and rd.state == "REPAIRING":
                active_drone = rd
                break

        if active_drone is None:
            return

        # Расчёт прогресса
        progress = min(1.0, active_drone.elapsed_time / active_drone.total_duration)

        # Координаты обломка на экране
        wreck_sx = int(wreck.x - camera.x)
        wreck_sy = int(wreck.y - camera.y)

        # Размеры полосы
        # Целью дрона может быть и игрок (спрайт original_image), поэтому берём
        # спрайт через getattr, а при его отсутствии используем размер 32.
        target_sprite = getattr(wreck, 'sprite', None) or getattr(wreck, 'original_image', None)
        if target_sprite is None:
            return
        bar_w = target_sprite.get_width()  # Ширина = ширина спрайта корабля
        bar_h = 6
        bar_x = wreck_sx - bar_w // 2
        bar_y = wreck_sy - target_sprite.get_height() // 2 - 20  # Над кораблём

        # Фон полосы (тёмный)
        bg_surf = pygame.Surface((bar_w, bar_h), pygame.SRCALPHA)
        bg_surf.fill((20, 20, 30, 180))
        surface.blit(bg_surf, (bar_x, bar_y))

        # Заполненная часть (неоновый циан)
        fill_w = int(bar_w * progress)
        if fill_w > 0:
            fill_surf = pygame.Surface((fill_w, bar_h), pygame.SRCALPHA)
            fill_surf.fill((*HUD_NEON[:3], 220))
            surface.blit(fill_surf, (bar_x, bar_y))

        # Рамка полосы
        pygame.draw.rect(surface, HUD_NEON, (bar_x, bar_y, bar_w, bar_h), 1)

        # Эффект мерцания (помехи)
        for i in range(0, bar_h, 3):
            shift = math.sin(time_offset * 3 + i * 0.7) * 2
            line_y = bar_y + i + int(shift)
            if bar_y <= line_y < bar_y + bar_h:
                pygame.draw.line(surface, (*HUD_GLOW[:3], 80),
                                 (bar_x, line_y), (bar_x + bar_w, line_y), 1)

        # Текст с процентами
        font = pygame.font.SysFont("consolas", 12, bold=True)
        percent_text = f"{active_drone.module_name}: {int(progress * 100)}%"
        text_surf = font.render(percent_text, True, HUD_NEON)
        text_rect = text_surf.get_rect(midbottom=(wreck_sx, bar_y - 2))
        surface.blit(text_surf, text_rect)

    def draw_storage_ui(surface, wreck, player, resource_surfaces, x, y, time_offset,
                        deposit_rects, withdraw_rects):
        font_header = pygame.font.SysFont("consolas", 18, bold=True)
        font_body = pygame.font.SysFont("consolas", 13, bold=True)

        header_surf = font_header.render("СКЛАД", True, HUD_NEON)
        surface.blit(header_surf, (x, y))

        deposit_rects.clear()
        withdraw_rects.clear()

        resource_order = ["metal", "precious", "crystal", "steel", "mineral", "uranium"]
        resource_names = {
            "metal": "Металл", "precious": "Драг.мет", "crystal": "Кристалл",
            "steel": "Сталь", "mineral": "Минерал", "uranium": "Уран"
        }

        start_y = y + 28
        row_h = 28
        gap_y = 4
        current_y = start_y

        for res_name in resource_order:
            player_count = player.inventory.get(res_name, 0)
            base_count = wreck.storage.get(res_name, 0)

            icon = resource_surfaces.get(res_name)
            if icon:
                small_icon = pygame.transform.smoothscale(icon, (16, 16))
                surface.blit(small_icon, (x, current_y + 3))

            name_surf = font_body.render(resource_names[res_name], True, HUD_TEXT)
            surface.blit(name_surf, (x + 22, current_y + 5))

            player_text = f"{player_count}/{player.max_resource}"
            surface.blit(font_body.render(player_text, True, HUD_TEXT), (x + 80, current_y + 5))

            dep_w, dep_h = 90, 22
            dep_x = x + 140
            dep_y = current_y + 2
            deposit_rects[res_name] = pygame.Rect(dep_x, dep_y, dep_w, dep_h)
            draw_hologram_button(surface, "ПОЛОЖИТЬ", dep_x, dep_y, dep_w, dep_h, time_offset)

            wd_w, wd_h = 90, 22
            wd_x = x + 240
            wd_y = current_y + 2
            withdraw_rects[res_name] = pygame.Rect(wd_x, wd_y, wd_w, wd_h)
            draw_hologram_button(surface, "ЗАБРАТЬ", wd_x, wd_y, wd_w, wd_h, time_offset)

            base_text = f"{base_count}/{wreck.storage_max}"
            surface.blit(font_body.render(base_text, True, HUD_TEXT), (x + 340, current_y + 5))

            current_y += row_h + gap_y

        rep_w, rep_h = 200, 28
        rep_x = x
        rep_y = current_y + 6
        repair_rect = pygame.Rect(rep_x, rep_y, rep_w, rep_h)
        draw_hologram_button(surface, "РЕМОНТ МОДУЛЕЙ", rep_x, rep_y, rep_w, rep_h, time_offset)
        return repair_rect

    def draw_minimap(screen, player, current_sector, debris_list, camera, time_offset):
        """Рисует мини-карту текущей комнаты в правом верхнем углу.

        Радар управляет видимостью объектов:
         - статичные (астероиды, станция, планета, обломки) — всегда на карте;
         - подвижные (амёбы, корабли) — видны только при прямой видимости
           (в пределах камеры) и ещё 5 секунд после того, как пропали из виду;
         - при исправном радаре клавиша R запускает круговое сканирование,
           которое на время показывает все объекты комнаты.
        """
        if player.on_planet_surface or current_sector is None:
            return

        mm_size = 220
        mm_margin = 10
        mm_x = CAMERA_WIDTH - mm_size - mm_margin
        mm_y = mm_margin
        scale = mm_size / ROOM_WIDTH

        # Фон
        mm_surf = pygame.Surface((mm_size, mm_size), pygame.SRCALPHA)
        mm_surf.fill((8, 12, 22, 200))

        # Сетка
        for i in range(1, 4):
            pos = i * mm_size // 4
            pygame.draw.line(mm_surf, (25, 35, 50, 120), (pos, 0), (pos, mm_size))
            pygame.draw.line(mm_surf, (25, 35, 50, 120), (0, pos), (mm_size, pos))

        # Координаты текущей комнаты
        rx = int(player.x // ROOM_WIDTH)
        ry = int(player.y // ROOM_HEIGHT)
        room_ox = rx * ROOM_WIDTH
        room_oy = ry * ROOM_HEIGHT

        def to_mm(wx, wy):
            return int((wx - room_ox) * scale), int((wy - room_oy) * scale)

        # --- ВИДИМОСТЬ ОБЪЕКТОВ (радар) ---
        now = pygame.time.get_ticks() / 1000.0
        radar_ok = getattr(player, 'modules', {}).get('radar', 0) >= 100

        def directly_visible(obj):
            """Объект прямо виден, если попадает в область камеры (что на экране)."""
            x0, y0 = camera.x, camera.y
            x1, y1 = camera.x + camera.width, camera.y + camera.height
            return (x0 <= obj.x <= x1) and (y0 <= obj.y <= y1)

        def is_mobile(obj):
            return isinstance(obj, (ScoutShip, DestroyerShip, SpaceAmoeba))

        def object_visible_now(obj):
            """Решает, показывать ли подвижный объект на карте."""
            visible = directly_visible(obj)
            oid = id(obj)
            if visible:
                radar_last_seen[oid] = now
                return True
            last = radar_last_seen.get(oid, None)
            if last is not None and (now - last) < 5.0:
                return True  # пропал из виду меньше 5 сек назад — ещё виден
            return False

        def scan_covers(obj):
            """True, если объект попадает под текущую волну сканирования.

            Помимо покрытия волной, объект заносится в radar_last_seen,
            чтобы после прохода волны он оставался на карте ещё 5 секунд
            (радар «запоминает» его) и не исчезал мгновенно.
            """
            if not radar_scan_active:
                return False
            if object_visible_now(obj):
                return True
            dist = math.hypot(obj.x - player.x, obj.y - player.y)
            if dist <= radar_scan_radius:
                radar_last_seen[id(obj)] = now
                return True
            return False

        def static_known(obj):
            """True для статичного объекта, если он уже открыт на мини-карте.

            Статичные объекты (астероиды, станция, планета, обломки) на новой
            комнате скрыты, пока их не увидим в поле зрения или не отсканируем.
            После контакта/скана объект остаётся открытым в текущей комнате.
            """
            oid = id(obj)
            # Открываем при прямом наблюдении (в камере)
            if directly_visible(obj):
                radar_known_static[oid] = now
                return True
            # Открываем, если покрыл скан
            if radar_scan_active and radar_ok:
                dist = math.hypot(obj.x - player.x, obj.y - player.y)
                if dist <= radar_scan_radius:
                    radar_known_static[oid] = now
                    return True
            # Уже открыт ранее в этой комнате
            return oid in radar_known_static

        # Объекты попадают на карту, если: статик — только после контакта/скана
        # в этой комнате; подвижный — при прямой видимости/сканировании.
        def should_show(obj):
            if is_mobile(obj):
                if not radar_ok and radar_scan_active:
                    # радар сломан — сканирование не работает, только прямой обзор
                    return object_visible_now(obj)
                if radar_ok and radar_scan_active:
                    return scan_covers(obj) or object_visible_now(obj)
                return object_visible_now(obj)
            return static_known(obj)

        # Астероиды
        if current_sector.asteroids:
            for ast in current_sector.asteroids:
                if getattr(ast, 'marked_for_removal', False):
                    continue
                if not should_show(ast):
                    continue
                mx, my = to_mm(ast.x, ast.y)
                if 0 <= mx < mm_size and 0 <= my < mm_size:
                    if ast.size_px >= 64:
                        pygame.draw.circle(mm_surf, (90, 90, 90), (mx, my), 2)
                    elif ast.size_px >= 32:
                        mm_surf.set_at((mx, my), (70, 70, 70))
                    else:
                        mm_surf.set_at((mx, my), (50, 50, 50))

        # Объекты сектора
        for obj in current_sector.objects:
            if not should_show(obj):
                continue
            mx, my = to_mm(obj.x, obj.y)
            if not (0 <= mx < mm_size and 0 <= my < mm_size):
                continue

            if isinstance(obj, (ScoutShip, DestroyerShip)):
                color = (0, 255, 0) if isinstance(obj, ScoutShip) else (255, 100, 0)
                if getattr(obj, 'is_destroyed', False):
                    color = (70, 70, 70)
                pygame.draw.circle(mm_surf, color, (mx, my), 3)
            elif isinstance(obj, Station):
                # Станция исследована — помечаем для глобальной карты
                _mark_poi_explored(rx, ry, "station", obj.x, obj.y)
                pygame.draw.rect(mm_surf, (255, 200, 0), (mx - 3, my - 3, 6, 6))
            elif isinstance(obj, StaticPlanet):
                _mark_poi_explored(rx, ry, "planet", obj.x, obj.y)
                pygame.draw.circle(mm_surf, (0, 200, 100), (mx, my), 5)
            elif isinstance(obj, StaticShip):
                _mark_poi_explored(rx, ry, "wreck", obj.x, obj.y)
                pygame.draw.circle(mm_surf, (200, 150, 50), (mx, my), 3)
            elif isinstance(obj, SpaceAmoeba):
                pygame.draw.circle(mm_surf, (150, 150, 160), (mx, my), 4)

        # Осколки
        for debris in debris_list:
            if getattr(debris, 'marked_for_removal', False):
                continue
            if not should_show(debris):
                continue
            mx, my = to_mm(debris.x, debris.y)
            if 0 <= mx < mm_size and 0 <= my < mm_size:
                pygame.draw.circle(mm_surf, (120, 100, 80), (mx, my), 2)

        # --- ВОЛНА СКАНИРОВАНИЯ (при исправном радаре и нажатой R) ---
        if radar_scan_active and radar_ok:
            px, py = to_mm(player.x, player.y)
            scan_r_mm = radar_scan_radius * scale
            scan_r_mm = max(scan_r_mm, 4)
            pygame.draw.circle(mm_surf, (0, 255, 180, 70), (px, py),
                               int(scan_r_mm), 1)
            # внешняя рамка волны (менее яркая)
            pygame.draw.circle(mm_surf, (0, 255, 180, 35), (px, py),
                               int(scan_r_mm) + 2, 1)

        # Прямоугольник обзора камеры (камера охватывает WORLD=CAMERA*COSMIC_ZOOM)
        cam_x = (camera.x - room_ox) * scale
        cam_y = (camera.y - room_oy) * scale
        cam_w = camera.width * scale
        cam_h = camera.height * scale
        pygame.draw.rect(mm_surf, (255, 255, 255, 80),
                         (int(cam_x), int(cam_y), int(cam_w), int(cam_h)), 1)

        # Игрок — треугольник по направлению носа
        px, py = to_mm(player.x, player.y)
        rad = math.radians(player.angle)
        tip = (px + math.cos(rad) * 7, py + math.sin(rad) * 7)
        left = (px + math.cos(rad + 2.5) * 5, py + math.sin(rad + 2.5) * 5)
        right = (px + math.cos(rad - 2.5) * 5, py + math.sin(rad - 2.5) * 5)
        pygame.draw.polygon(mm_surf, HUD_NEON[:3], [tip, left, right])

        # Эффект помех (как в остальных UI)
        for i in range(0, mm_size, 6):
            shift = math.sin(time_offset * 2 + i * 0.5) * 1
            line_y = i + int(shift)
            if 0 <= line_y < mm_size:
                pygame.draw.line(mm_surf, (*HUD_GLOW, 15), (0, line_y), (mm_size, line_y))

        # Рамка
        pygame.draw.rect(mm_surf, (*HUD_NEON[:3], 150), (0, 0, mm_size, mm_size), 1)

        screen.blit(mm_surf, (mm_x, mm_y))

        # Подпись комнаты
        room_label = f"[{rx}, {ry}]"
        lbl = font_debug.render(room_label, True, HUD_NEON[:3])
        screen.blit(lbl, (mm_x + 4, mm_y + mm_size + 2))
    game_over_state = 0          # 0 = игра, 1 = ждём 3 секунды, 2 = экран «игра окончена»
    game_over_start_time = 0    # время начала отсчёта
    screen_dim_alpha = 0         # прозрачность затемнения
    menu_dim_alpha = 0.0         # плавное затемнение фона при открытом меню (ремонт/диагностика)

# --- РАДАР: состояние видимости объектов на мини-карте ---
    radar_last_seen = {}       # id(объект) -> время (сек), когда объект был прямо виден
    radar_scan_active = False  # идёт ли круговое сканирование (по клавише R)
    radar_scan_start = 0.0     # время начала сканирования (сек)
    radar_scan_radius = 0.0    # текущий радиус волны сканирования (в мировых px)
    radar_scan_max = math.hypot(ROOM_WIDTH, ROOM_HEIGHT)  # полная диагональ комнаты — волна покрывает всю мини-карту из любой точки
    radar_known_static = {}    # id(статичный объект) -> время (сек), когда он был увиден/отсканирован

# --- ГЛОБАЛЬНАЯ КАРТА: исследованные точки интереса по секторам ---
    # Ключ: (сектор_x, сектор_y) -> список записей {"type": ..., "x": ..., "y": ...},
    # где type — "station" | "planet" | "wreck". Заполняется при контакте/скане.
    explored_poi = {}
    # Открыта ли глобальная карта (клавиша M)
    global_map_open = False
    # Размер сетки глобальной карты (секторов по X и Y)
    GLOBAL_MAP_SIZE = 10

    def _mark_poi_explored(sx, sy, ptype, wx, wy):
        """Помечает точку интереса (станция/планета/осколок) как исследованную."""
        for entry in explored_poi.get((sx, sy), []):
            if entry["type"] == ptype:
                entry["x"] = wx
                entry["y"] = wy
                return
        explored_poi.setdefault((sx, sy), []).append(
            {"type": ptype, "x": wx, "y": wy}
        )

    def _is_in_combat_or_chase():
        """True, если игрок в бою или его преследует враг (запрет открытия карты)."""
        for obj in (current_sector.objects if (current_sector and current_sector.objects) else []):
            if isinstance(obj, (ScoutShip, DestroyerShip)) and not getattr(obj, 'is_destroyed', False):
                if math.hypot(obj.x - player.x, obj.y - player.y) <= 600:
                    return True
        for w in (warden_list or []):
            if not getattr(w, 'is_destroyed', False):
                if math.hypot(w.x - player.x, w.y - player.y) <= 600:
                    return True
        return False

    def _relocate_enemies_between_sectors(gen, cur_room_x, cur_room_y):
        """Переносит разведчиков/истребителей между секторами.

        Если враг (преследующий игрока) вышел за границы своего родного сектора,
        но числится в objects старого сектора, добавляем его в objects того
        сектора, где он физически сейчас, и убираем из остальных. Так он не
        исчезает при переходе игрока через границу."""
        if not gen or not hasattr(gen, 'sectors'):
            return
        sectors = gen.sectors
        # 1. Собрать всех живых врагов из всех сгенерированных секторов.
        enemies = []
        for sec in sectors.values():
            if not getattr(sec, 'objects', None):
                continue
            for obj in sec.objects:
                if isinstance(obj, (ScoutShip, DestroyerShip)) and not getattr(obj, 'is_destroyed', False):
                    enemies.append(obj)
        if not enemies:
            return
        # 2. Для каждого — определить сектор по координатам и переставить.
        for e in enemies:
            erx = int(e.x // ROOM_WIDTH)
            ery = int(e.y // ROOM_HEIGHT)
            if erx == cur_room_x and ery == cur_room_y:
                # Уже в текущем секторе игрока — убеждаемся, что враг в его objects.
                if current_sector and e not in current_sector.objects:
                    current_sector.objects.append(e)
                    # Убираем из других секторов (кроме текущего).
                    for sec in sectors.values():
                        if sec is not current_sector and e in sec.objects:
                            sec.objects.remove(e)
                # Обновим ссылку на сектор врага.
                e.set_sector(current_sector)
            else:
                # Враг в другом секторе: переносим в тот, где он физически.
                key = (erx, ery)
                dest = sectors.get(key)
                if dest is not None and e not in dest.objects:
                    dest.objects.append(e)
                    # Убираем из остальных секторов.
                    for sec in sectors.values():
                        if sec is not dest and e in sec.objects:
                            sec.objects.remove(e)
                    e.set_sector(dest)
            # Примечание: room_left/right/top/bottom (родной дом врага) НЕ меняем,
            # чтобы по окончании преследования он вернулся в свой сектор.

# --- ОПАСНЫЙ СЕКТОР: меню ремонта/диагностики недоступно, если рядом враги или амёбы ---
    def sector_is_dangerous():
        """True, если в текущем секторе рядом с игроком есть враги (корабли, страж) или амёбы."""
        if sector is None:
            return False
        for obj in sector.objects or []:
            if isinstance(obj, (ScoutShip, DestroyerShip)) and not getattr(obj, 'is_destroyed', False):
                if math.hypot(obj.x - player.x, obj.y - player.y) <= 600:
                    return True
            if isinstance(obj, SpaceAmoeba) and not getattr(obj, 'is_destroyed', False):
                if math.hypot(obj.x - player.x, obj.y - player.y) <= 600:
                    return True
        # Орбитальный страж (живёт в отдельном списке)
        for w in warden_list or []:
            if not getattr(w, 'is_destroyed', False):
                if math.hypot(w.x - player.x, w.y - player.y) <= 600:
                    return True
        return False

    def _draw_global_map(surface, time_offset):
        """Рисует глобальную карту (10×10 секторов) в стиле схемы корабля.

        Показывает только исследованные точки интереса (станции, планеты,
        осколки), без астероидов. Всё позади карты затемняется.
        """
        # Затемняем весь экран (как в меню паузы)
        dim = pygame.Surface((CAMERA_WIDTH, CAMERA_HEIGHT), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 140))
        surface.blit(dim, (0, 0))

        half = GLOBAL_MAP_SIZE // 2
        cell = 46                      # размер клетки сектора на экране
        map_w = GLOBAL_MAP_SIZE * cell + 20
        map_h = GLOBAL_MAP_SIZE * cell + 40
        map_x = (CAMERA_WIDTH - map_w) // 2
        map_y = (CAMERA_HEIGHT - map_h) // 2

        # Заголовок
        font_title = pygame.font.SysFont("consolas", 18, bold=True)
        title = font_title.render("ГЛОБАЛЬНАЯ КАРТА", True, (*HUD_NEON[:3], 255))
        surface.blit(title, (map_x + 10, map_y + 4))

        # Тело карты (панель в стиле голограммы)
        body_x = map_x + 10
        body_y = map_y + 30
        body_w = GLOBAL_MAP_SIZE * cell
        body_h = GLOBAL_MAP_SIZE * cell

        panel = pygame.Surface((body_w, body_h), pygame.SRCALPHA)
        panel.fill((*HUD_NEON[:3], 30))
        pygame.draw.rect(panel, (*HUD_NEON[:3], 160), (0, 0, body_w, body_h), 1)

        # Помехи (нетимпичный голографический шум)
        for i in range(0, body_h, 6):
            shift = int(math.sin(time_offset * 2 + i * 0.5) * 2)
            ly = i + shift
            if 0 <= ly < body_h:
                pygame.draw.line(panel, (*HUD_GLOW, 22), (0, ly), (body_w, ly))

        # Сетка секторов
        for i in range(GLOBAL_MAP_SIZE + 1):
            pos = i * cell
            pygame.draw.line(panel, (*HUD_NEON[:3], 70), (pos, 0), (pos, body_h))
            pygame.draw.line(panel, (*HUD_NEON[:3], 70), (0, pos), (body_w, pos))

        # Сектор игрока. Ось Y не инвертируем: вверх в мире (меньший sector_y)
        # должен совпадать с верхом карты, как и лево/право по горизонтали.
        player_sx = int(player.x // ROOM_WIDTH)
        player_sy = int(player.y // ROOM_HEIGHT)
        p_x = body_x + (player_sx + half) * cell
        p_y = body_y + (player_sy + half) * cell
        pygame.draw.rect(panel, (0, 255, 180), (0, 0, body_w, body_h), 1)

        # Исследованные точки интереса
        font_small = pygame.font.SysFont("consolas", 10, bold=True)
        for (sx, sy), entries in explored_poi.items():
            cx = (sx + half) * cell + cell // 2
            cy = (sy + half) * cell + cell // 2
            for entry in entries:
                ptype = entry["type"]
                if ptype == "station":
                    color = (255, 200, 0)
                    marker = "S"
                elif ptype == "planet":
                    color = (0, 220, 120)
                    marker = "P"
                else:
                    color = (200, 150, 50)
                    marker = "W"
                pygame.draw.circle(panel, color, (cx, cy), 5)
                tag = font_small.render(marker, True, (0, 0, 0))
                panel.blit(tag, (cx - tag.get_width() // 2, cy - tag.get_height() // 2))

        surface.blit(panel, (body_x, body_y))

        # Подсветка текущего сектора игрока поверх сетки
        outline = pygame.Rect(body_x + (player_sx + half) * cell,
                              body_y + (player_sy + half) * cell,
                              cell, cell)
        pygame.draw.rect(surface, (0, 255, 180), outline, 2)

        # Подсказка
        hint = pygame.font.SysFont("consolas", 13, bold=True).render(
            "[ M — закрыть карту ]", True, HUD_TEXT[:3])
        surface.blit(hint, (map_x + 10, map_y + map_h - 18))

    # --- СТАРТОВОЕ МЕНЮ: "НОВАЯ ИГРА" / "ЗАГРУЗИТЬ" ---
    def show_start_menu():
        """Показывает стартовый экран. Возвращает выбранный режим.

        "НОВАЯ ИГРА" — сразу новая игра.
        "ЗАГРУЗИТЬ" — открывает окно со списком сейвов (дата/время),
        клик по записи возвращает режим загрузки данной записи.
        Возвращает кортеж (режим, путь_к_сейву): ("new", None) или ("load", path).
        """
        import json, time  # noqa
        menu_running = True
        show_load = False          # открыт ли список сохранений
        save_rects = []            # список (rect, path) для кликов
        back_rect = pygame.Rect(0, 0, 260, 44)
        new_rect = pygame.Rect(0, 0, 260, 44)
        load_rect = pygame.Rect(0, 0, 260, 44)

        def list_saves():
            """Возвращает список (путь, дата_строкой) существующих сейвов, новые первыми."""
            saves = []
            if os.path.exists(save_path):
                try:
                    with open(save_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    date = data.get("save_date", data.get("save_date", "неизвестно"))
                    saves.append((save_path, date))
                except Exception:
                    saves.append((save_path, "повреждён"))
            # Сортируем по времени (если известно) — новые сверху
            try:
                saves.sort(key=lambda s: os.path.getmtime(s[0]), reverse=True)
            except Exception:
                pass
            return saves

        while menu_running:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                    if show_load:
                        show_load = False  # вернуться из списка сейвов
                    else:
                        pygame.quit()
                        sys.exit()
                if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                    if show_load:
                        # Клик по записи сейва -> загрузить
                        for rect, path in save_rects:
                            if rect.collidepoint(ev.pos):
                                return ("load", path)
                        # Кнопка "НАЗАД"
                        if back_rect.collidepoint(ev.pos):
                            show_load = False
                        continue
                    if new_rect.collidepoint(ev.pos):
                        return ("new", None)
                    if load_rect.collidepoint(ev.pos):
                        save_rects = []
                        saves = list_saves()
                        if not saves:
                            return ("new", None)
                        show_load = True

            # --- ФОН (звёзды) ---
            screen.fill((0, 0, 12))
            if backgrounds and "stars" in backgrounds:
                stars = backgrounds["stars"]
                w, h = stars.get_size()
                for x in range(0, CAMERA_WIDTH, w):
                    for y in range(0, CAMERA_HEIGHT, h):
                        screen.blit(stars, (x, y))

            if not show_load:
                # --- ГЛАВНОЕ МЕНЮ ---
                title_font = pygame.font.SysFont("consolas", 42, bold=True)
                title = title_font.render("STELLAR HORIZONS", True, HUD_NEON[:3])
                screen.blit(title, (CAMERA_WIDTH // 2 - title.get_width() // 2, 120))

                sub_font = pygame.font.SysFont("consolas", 18, bold=True)
                sub = sub_font.render("Астероидный пояс", True, (180, 220, 255))
                screen.blit(sub, (CAMERA_WIDTH // 2 - sub.get_width() // 2, 170))

                h_time2 = pygame.time.get_ticks() / 1000.0
                new_rect = pygame.Rect(CAMERA_WIDTH // 2 - 130, 320, 260, 44)
                draw_hologram_button(screen, "НОВАЯ ИГРА", new_rect.x, new_rect.y,
                                     new_rect.w, new_rect.h, h_time2)
                load_rect = pygame.Rect(CAMERA_WIDTH // 2 - 130, 380, 260, 44)
                has_save = float(os.path.getmtime(save_path)) > 0 if os.path.exists(save_path) else False
                if os.path.exists(save_path):
                    draw_hologram_button(screen, "ЗАГРУЗИТЬ", load_rect.x, load_rect.y,
                                         load_rect.w, load_rect.h, h_time2)
                else:
                    draw_hologram_button(screen, "ЗАГРУЗИТЬ (нет сейва)", load_rect.x, load_rect.y,
                                         load_rect.w, load_rect.h, h_time2)

                hint_font = pygame.font.SysFont("consolas", 14, bold=True)
                hint = hint_font.render("Выберите действие мышью", True, (140, 140, 140))
                screen.blit(hint, (CAMERA_WIDTH // 2 - hint.get_width() // 2, 450))
            else:
                # --- ОКНО ЗАГРУЗКИ: список сохранений ---
                win_font = pygame.font.SysFont("consolas", 20, bold=True)
                win_title = win_font.render("ВЫБЕРИТЕ СОХРАНЕНИЕ", True, HUD_NEON[:3])
                screen.blit(win_title, (CAMERA_WIDTH // 2 - win_title.get_width() // 2, 150))

                saves = list_saves()
                save_rects = []
                row_h = 44
                row_gap = 10
                start_y = 220
                for idx, (path, date) in enumerate(saves):
                    rect = pygame.Rect(CAMERA_WIDTH // 2 - 200, start_y + idx * (row_h + row_gap), 400, row_h)
                    save_rects.append((rect, path))
                    # Дата сохранения
                    entry_text = date if date != "неизвестно" else time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(path)))
                    draw_hologram_button(screen, entry_text, rect.x, rect.y, rect.w, rect.h,
                                         pygame.time.get_ticks() / 1000.0)

                back_rect = pygame.Rect(CAMERA_WIDTH // 2 - 120, start_y + len(saves) * (row_h + row_gap) + 10, 240, 40)
                draw_hologram_button(screen, "НАЗАД", back_rect.x, back_rect.y,
                                     back_rect.w, back_rect.h, pygame.time.get_ticks() / 1000.0)

            pygame.display.flip()
            clock.tick(60)

    # Показываем стартовое меню и применяем выбор.
    # show_start_menu возвращает ("new", None) или ("load", путь_к_сейву).
    chosen, chosen_save_path = show_start_menu()
    if chosen == "load":
        if not load_game(chosen_save_path):
            print("[START] Сейв не найден — начинаем новую игру")

    # В игровом цикле системный курсор скрываем — рисуем голографический прицел.
    pygame.mouse.set_visible(False)

    while running:

        # 1. Обработка событий
        e_pressed = False  # однократное нажатие E (эдж-триггер) в этом кадре
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_F3:
                    show_scout_indicator = not show_scout_indicator
                    print(f"[DEBUG] Индикатор разведчика: {'ВКЛ' if show_scout_indicator else 'ВЫКЛ'}")
                if event.key == pygame.K_ESCAPE:
                    if game_over_state == 2:
                        running = False
                    else:
                        paused = not paused
                # Однократное нажатие E: запуск недоимки ресурсов (без удержания).
                if event.key == pygame.K_e and not paused:
                    e_pressed = True
                # Нажатие R: круговое сканирование радара (только при исправном радаре).
                if event.key == pygame.K_r and not paused:
                    radar_scan_active = True
                    radar_scan_start = pygame.time.get_ticks() / 1000.0
                    radar_scan_radius = 0.0
                    print("[RADAR] Сканирование комнаты запущено")
                # Нажатие M: глобальная карта (только вне боя/погони и не в меню).
                if event.key == pygame.K_m and not paused:
                    if global_map_open:
                        global_map_open = False
                    elif not _is_in_combat_or_chase() and not ship_menu.is_open and \
                            not wreck_ship_menu.is_open and not ui_active:
                        global_map_open = True
                        print("[MAP] Глобальная карта открыта")
                # Приближение/отдаление камеры по клавише Z (плавное).
                if event.key == pygame.K_z and not paused:
                    zoom_in = not zoom_in
                    zoom_target = 1.0 if zoom_in else COSMIC_ZOOM
                    print("[ZOOM] Цель зума:", zoom_target)

            if event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 3:  # Правая кнопка — запуск ракеты
                    fire_rocket = True
                if event.button == 1:  # Левая кнопка — UI
                    if paused:
                        if pause_quit_rect.collidepoint(event.pos):
                            running = False
                        if pause_save_rect.collidepoint(event.pos) and pause_save_rect.width > 0:
                            save_game()
                            print("[SAVE] Прогресс сохранён")
                        continue
                    # --- ЛОГИКА КЛИКОВ ПО UI ---

                    # Мировые меню рисуются в зум-буфер (×COSMIC_ZOOM), поэтому
                    # координаты клика пересчитываем в координаты виртуального мира.
                    wpos = (int(event.pos[0] * COSMIC_ZOOM), int(event.pos[1] * COSMIC_ZOOM))

                    # 0. Если открыто меню диагностики корабля
                    if ship_menu.is_open:
                        # Клик «съедается» меню (ремонт, выбор модуля)
                        ship_menu.handle_click(wpos)
                        continue

                    # 0.1. Если открыта схема обломка (после сканирования)
                    if wreck_ship_menu.is_open and ui_active and ui_target_wreck:
                        # Клики по схеме (модули/колонка ремонта) обрабатывает wreck_ship_menu
                        wreck_ship_menu.handle_click(wpos)
                        # Клик по "РАЗОБРАТЬ НА РЕСУРСЫ" обрабатывается далее в ветке меню обломка.
                        # Если клик попал в схему — съедаем его.
                        if (wreck_ship_menu.ship_rect.collidepoint(wpos) or
                                getattr(wreck_ship_menu, 'repair_column_rect', None) and
                                wreck_ship_menu.repair_column_rect.collidepoint(wpos)):
                            continue

                    # 1. Если открыт режим склада
                    if ui_mode == "storage" and ui_active and ui_target_wreck:
                        clicked_action = False

                        for res_name, rect in storage_deposit_rects.items():
                            if rect.collidepoint(wpos):
                                amount = player.inventory.get(res_name, 0)
                                if amount > 0:
                                    actual = ui_target_wreck.deposit_resource(res_name, amount)
                                    if actual > 0:
                                        player.remove_resource(res_name, actual)
                                        print(f"[STORAGE] Положено {actual} {res_name}")
                                clicked_action = True
                                break

                        if not clicked_action:
                            for res_name, rect in storage_withdraw_rects.items():
                                if rect.collidepoint(wpos):
                                    amount = ui_target_wreck.storage.get(res_name, 0)
                                    if amount > 0:
                                        actual = player.add_resource(res_name, amount)
                                        if actual > 0:
                                            ui_target_wreck.withdraw_resource(res_name, actual)
                                            print(f"[STORAGE] Забрано {actual} {res_name}")
                                    clicked_action = True
                                    break

                        if not clicked_action:
                            if storage_repair_switch_rect.collidepoint(wpos):
                                ui_mode = "wreck"
                                repair_menu_active = False
                                repair_target_module = None
                                print("[ACTION] Переключение в режим ремонта")


                    # 1. Если открыто меню ремонта (подменю)
                    elif repair_menu_active and repair_target_module and ui_target_wreck:
                        wreck_sx = int(ui_target_wreck.x - camera.x)
                        wreck_sy = int(ui_target_wreck.y - camera.y)

                        # Координаты окна ремонта (должны совпадать с отрисовкой)
                        h_base_x = wreck_sx + 280
                        h_base_y = wreck_sy - 100

                        win_w, win_h = 260, 110
                        btn_w, btn_h = 200, 26
                        btn_x = (win_w - btn_w) // 2
                        btn_y = win_h - btn_h - 10

                        repair_btn_rect = pygame.Rect(h_base_x + btn_x, h_base_y + btn_y, btn_w, btn_h)

                        if repair_btn_rect.collidepoint(wpos):
                            print(f"[ACTION] Нажата кнопка 'РЕМОНТИРОВАТЬ' для модуля: {repair_target_module}")

                            current_integrity = ui_target_wreck.modules.get(repair_target_module, 0)
                            needed_percent = 100 - current_integrity
                            needed_amount = needed_percent * REPAIR_COST_PER_PERCENT
                            available_metal = player.inventory.get(REPAIR_RESOURCE_TYPE, 0)

                            if available_metal <= 0:
                                print(f"[ERROR] Нет металла для ремонта '{repair_target_module}'.")
                                return  # Прерываем обработку клика

                            # Сколько реально можем починить
                            if available_metal >= needed_amount:
                                actual_repair_percent = needed_percent
                                actual_cost = int(needed_amount)
                            else:
                                actual_repair_percent = int(available_metal / REPAIR_COST_PER_PERCENT)
                                actual_cost = int(actual_repair_percent * REPAIR_COST_PER_PERCENT)

                            repair_key = (id(ui_target_wreck), repair_target_module)

                            # Дрон один на корабле: если занят (сканирует или
                            # чинит) — ремонт не запускаем.
                            if is_drone_busy():
                                print(f"[WARNING] Дрон занят! Дождитесь его возвращения.")
                            elif repair_key in active_repairs:
                                print(f"[WARNING] Модуль '{repair_target_module}' уже чинится другим дроном!")
                            else:
                                # --- ВОТ ЗДЕСЬ мы реально запускаем ремонт ---
                                player.remove_resource(REPAIR_RESOURCE_TYPE, actual_cost)

                                new_drone = RepairDrone(
                                    player.x,
                                    player.y,
                                    ui_target_wreck,
                                    repair_target_module,
                                    drone_sprite,
                                    return_target=player,
                                    repair_amount=actual_repair_percent
                                )
                                repair_drones.append(new_drone)
                                active_repairs[repair_key] = True

                                if actual_repair_percent < needed_percent:
                                    print(
                                        f"[SUCCESS] Частичный ремонт '{repair_target_module}': +{actual_repair_percent}% за {actual_cost} металла")
                                else:
                                    print(
                                        f"[SUCCESS] Полный ремонт '{repair_target_module}': +{actual_repair_percent}% за {actual_cost} металла")

                                repair_menu_active = False
                                repair_target_module = None
                                repair_needed_amount = 0


                        else:
                            # Клик мимо кнопки — закрываем подменю
                            repair_menu_active = False
                            repair_target_module = None

                    # 2. Если открыто основное меню корабля (отсканировано)
                    elif ui_active and ui_target_wreck and ui_target_wreck.is_scanned:
                        wreck_sx = int(ui_target_wreck.x - camera.x)
                        wreck_sy = int(ui_target_wreck.y - camera.y)
                        h_base_x = wreck_sx + 60
                        h_base_y = wreck_sy - 80

                        btn_w = 180
                        btn_h = 24
                        gap_y = 6
                        current_y = h_base_y + 26

                        clicked_module = None

                        # Проходим по всем модулям и проверяем попадание клика
                        for mod_name in ui_target_wreck.modules.keys():
                            rect = pygame.Rect(h_base_x, current_y, btn_w, btn_h)
                            if rect.collidepoint(wpos):
                                clicked_module = mod_name
                                break
                            current_y += btn_h + gap_y

                        if clicked_module:
                            # --- ЛОГИКА ОТКРЫТИЯ ПОДМЕНЮ СТОИМОСТИ ---
                            current_integrity = ui_target_wreck.modules[clicked_module]

                            if current_integrity >= 100:
                                print(f"[INFO] Модуль '{clicked_module}' уже полностью исправен.")
                            else:
                                needed_percent = 100 - current_integrity
                                needed_amount = needed_percent * REPAIR_COST_PER_PERCENT

                                repair_menu_active = True
                                repair_target_module = clicked_module
                                repair_needed_amount = needed_amount
                                print(
                                    f"[INFO] Требуется {needed_amount} металла для ремонта '{clicked_module}' до 100%")

                        elif disassemble_button_rect.collidepoint(wpos):
                            wreck = ui_target_wreck
                            for res_name, res_amount in wreck.resources.items():
                                player.add_resource(res_name, res_amount)
                            wreck.is_disassembled = True
                            if ui_target_sector and wreck in ui_target_sector.objects:
                                ui_target_sector.objects.remove(wreck)
                            ui_active = False
                            print("[ACTION] Обломок разобран на ресурсы")

                        # --- Кнопка "СЕСТЬ ЗА ШТУРВАЛ" ---
                        elif pilot_button_rect.collidepoint(wpos) and pilot_button_rect.width > 0:
                            print("[ACTION] НАЖАТА КНОПКА 'СЕСТЬ ЗА ШТУРВАЛ'!")
                            # Запоминаем данные старого корабля игрока.
                            old_sprite = getattr(player, '_left_ship_sprite', None)
                            old_pos = getattr(player, '_left_ship_pos', (player.x, player.y))
                            old_angle = getattr(player, '_left_ship_angle', player.angle)
                            # Пересадка на отремонтированный корабль-обломок.
                            player.enter_ship(ui_target_wreck)
                            # Старый корабль игрока остаётся на месте как брошенный корабль.
                            if old_sprite is not None and ui_target_sector:
                                # Убираем отремонтированный осколок (мы на него пересели).
                                if ui_target_wreck in ui_target_sector.objects:
                                    ui_target_sector.objects.remove(ui_target_wreck)
                                # Добавляем старый корабль игрока как объект сектора.
                                left_ship = StaticShip(old_sprite, old_pos[0], old_pos[1], angle=old_angle)
                                left_ship.ship_name = "Брошенный корабль"
                                ui_target_sector.objects.append(left_ship)
                            ui_active = False
                            ui_target_wreck = None


                    # 3. Если не отсканировано
                    elif ui_active and ui_target_wreck and not ui_target_wreck.is_scanned:
                        if scan_button_rect.collidepoint(wpos):
                            # Дрон один на корабле: если занят (сканирует или
                            # чинит) — скан-дрон не запускаем.
                            if is_drone_busy():
                                print("[WARNING] Дрон занят — дождитесь его.")
                            else:
                                drone = ScanDrone(player.x, player.y, ui_target_wreck,
                                                  drone_sprite, scan_sprites, return_target=player)
                                drones.append(drone)
                                ui_active = False
                                print("[ACTION] Дрон-сканер запущен")
                        elif disassemble_button_rect.collidepoint(wpos):
                            pass  # Логика разборки без сканирования

        keys = pygame.key.get_pressed()
        if not paused:
            # --- ЛОГИКА КНОПКИ ДЕЙСТВИЯ (E) ---
            interaction_target = None

        # --- ПЛАНЕТА / СТАНЦИЯ / ОБЛОМОК / ДОБЫЧА ---
        # Планета, станция, обломок реагируют на удержание E (посадка/стыковка/меню).
        # Добыча ресурсов запускается ТОЛЬКО по однократному нажатию E (e_pressed),
        # далее сбор идёт автоматически, пока астероид не добыт полностью.
        hold_e = keys[pygame.K_e]

        if (not ui_active and not ship_menu.is_open and not player.on_planet_surface and not player.is_landing and not player.is_docking and not player.is_docked and not player.is_destroyed and
                (hold_e or e_pressed)):

            room_x = int(player.x // ROOM_WIDTH)
            room_y = int(player.y // ROOM_HEIGHT)
            sector = generator.get_sector(room_x, room_y, asteroid_sprites,
                                          wreck_sprite=wreck_sprite, planet_sprite=planet_sprite,
                                          station_sprite=station_sprite)

            near_planet = None

            # 1. Приоритет: Планета (посадка)
            if sector and sector.objects:
                for obj in sector.objects:
                    if isinstance(obj, StaticPlanet):
                        dist_sq = (obj.x - player.x) ** 2 + (obj.y - player.y) ** 2
                        radius_sq = obj.highlight_radius ** 2
                        if dist_sq <= radius_sq:
                            near_planet = obj
                            break

            if near_planet:
                last_space_pos = (player.x, player.y)
                player.start_landing(near_planet)
                interaction_target = near_planet
            else:
                # 2. Станция (стыковка)
                near_station = None
                if sector and sector.objects:
                    for obj in sector.objects:
                        if isinstance(obj, Station):
                            dist_sq = (obj.x - player.x) ** 2 + (obj.y - player.y) ** 2
                            radius_sq = obj.highlight_radius ** 2
                            if dist_sq <= radius_sq:
                                near_station = obj
                                break

                if near_station:
                    player.start_docking(near_station)
                    interaction_target = near_station
                    print("[ACTION] Стыковка со станцией")
                else:
                    # 3. Обломок корабля (меню сканирования/разборки)
                    near_wreck = None
                    if sector and sector.objects:
                        for obj in sector.objects:
                            if isinstance(obj, StaticShip) and not obj.is_disassembled:
                                dist_sq = (obj.x - player.x) ** 2 + (obj.y - player.y) ** 2
                                radius_sq = obj.highlight_radius ** 2
                                if dist_sq <= radius_sq:
                                    near_wreck = obj
                                    break

                    if near_wreck:
                        ui_active = True
                        ui_target_wreck = near_wreck
                        ui_target_sector = sector
                        interaction_target = near_wreck
                        ui_mode = "wreck"
                        # Меню "склад" для обломка убрано — открывается схема обломка
                        # (как у игрока). В опасном секторе (враги, страж, амёбы рядом)
                        # меню ремонта недоступно.
                        if near_wreck.is_scanned and wreck_schema_sprite is not None and not sector_is_dangerous():
                            wreck_ship_menu.open_wreck(
                                wreck_schema_sprite,
                                near_wreck,
                                player,
                                (player.x - camera.x, player.y - camera.y),
                                title="СХЕМА ОБЛОМКА"
                            )
                        print("[ACTION] Меню обломка корабля открыто")
                    else:
                        # 4. Добыча астероида
                        closest_asteroid = None
                        closest_dist_sq = float('inf')

                        if sector and sector.asteroids:
                            for ast in sector.asteroids:
                                dx = ast.x - player.x
                                dy = ast.y - player.y
                                d_sq = dx * dx + dy * dy

                                if d_sq <= (150 ** 2):
                                    if (ast.type_key.startswith("ast_mod04") or ast.type_key.startswith(
                                            "ast_mod01")) and ast.size_px == 16:
                                        if d_sq < closest_dist_sq:
                                            closest_dist_sq = d_sq
                                            closest_asteroid = ast

                        # Поиск ближайшего осколка (если астероид не найден)
                        if not closest_asteroid and debris_list:
                            closest_debris = None
                            closest_debris_dist_sq = float('inf')
                            for debris in debris_list:
                                if debris.marked_for_removal:
                                    continue
                                dx = debris.x - player.x
                                dy = debris.y - player.y
                                d_sq = dx * dx + dy * dy
                                if d_sq <= (150 ** 2) and d_sq < closest_debris_dist_sq:
                                    closest_debris_dist_sq = d_sq
                                    closest_debris = debris
                            if closest_debris:
                                closest_asteroid = closest_debris
                        # Поиск ближайшего кристалла
                        if not closest_asteroid and crystals:
                            closest_crystal = None
                            closest_crystal_dist_sq = float('inf')
                            for crystal in crystals:
                                if crystal.marked_for_removal:
                                    continue
                                dx = crystal.x - player.x
                                dy = crystal.y - player.y
                                d_sq = dx * dx + dy * dy
                                if d_sq <= (150 ** 2) and d_sq < closest_crystal_dist_sq:
                                    closest_crystal_dist_sq = d_sq
                                    closest_crystal = crystal
                            if closest_crystal:
                                closest_asteroid = closest_crystal


                        if closest_asteroid and e_pressed:
                            started = player.try_start_collection(closest_asteroid)
                            if started:
                                print(f"[ACTION] Добыча начата с {closest_asteroid.type_key}")
                            interaction_target = closest_asteroid
                        # --- МЕНЮ ДИАГНОСТИКИ КОРАБЛЯ (предистория) ---
                        # Открывается по E, если рядом нет объектов для взаимодействия и врагов.
                        # Только по однократному нажатию — чтобы не открывалось при удержании.
                        elif not ship_menu.is_open and e_pressed:
                            # В опасном секторе (враги, страж, амёбы рядом) меню ремонта недоступно
                            if not sector_is_dangerous():
                                # В режиме zoom (камера приближена) меню ремонта корабля запрещено.
                                if zoom_in:
                                    zoom_block_msg_time = pygame.time.get_ticks()
                                    print("[SHIP] Меню диагностики запрещено в режиме zoom")
                                else:
                                    ship_menu.open(
                                        player,
                                        (player.x - camera.x, player.y - camera.y)
                                    )
                                    print("[SHIP] Открыта диагностика корабля")

        # Лазер добычи держится на сбираемом объекте, пока идёт автономный сбор
        # (запущен по однократному нажатию E). Без этого белая линия пропала бы.
        if (not player.on_planet_surface and not player.is_landing and
                not player.is_docking and not player.is_docked and
                player.is_collecting and player.collecting_asteroid is not None):
            interaction_target = player.collecting_asteroid

        # --- КНОПКА ОТКАТА (Q) ---
        if keys[pygame.K_q] and ship_menu.is_open:
            ship_menu.close()
            print("[SHIP] Меню диагностики закрыто")
        if keys[pygame.K_q] and ui_active:
            ui_active = False
            ui_target_wreck = None
            ui_target_sector = None
            repair_menu_active = False
            repair_target_module = None
            ui_mode = "wreck"
            if wreck_ship_menu.is_open:
                wreck_ship_menu.close()
            print("[ACTION] Меню обломка закрыто")

        if keys[pygame.K_q] and (player.is_docking or player.is_docked):
            player.stop_docking()
            print("[ACTION] Отстыковка от станции")

        if keys[pygame.K_q] and player.on_planet_surface:
            player.exit_planet(*last_space_pos)
            print("[ACTION] Выход в космос")

        # Вращение и ускорение — ТОЛЬКО в космосе
        if not player.on_planet_surface and not player.is_landing and not player.is_docking and not player.is_docked and not player.is_destroyed and not ui_active and not ship_menu.is_open:

            if keys[pygame.K_a]:
                player.rotate(-1)
            if keys[pygame.K_d]:
                player.rotate(1)
            if keys[pygame.K_w]:
                player.accelerate()

# СТРЕЛЬБА (Пробел) — пули летят по направлению курсора независимо от носа корабля
        if keys[pygame.K_SPACE] and not player.is_docking and not player.is_docked and not player.is_destroyed and not ui_active and not ship_menu.is_open:
            if not player.on_planet_surface:
                # Курсор в мировых координатах зум-буфера; игрок в буфере — по центру.
                # Множитель масштаба: при зуме (zoom_in) буфер = окно, иначе ×COSMIC_ZOOM.
                mx, my = pygame.mouse.get_pos()
                # Курсор в мировых координатах зум-буфера; игрок в буфере — по центру.
                # Множитель масштаба = текущий плавный зум (zoom_level).
                mx, my = pygame.mouse.get_pos()
                wx = mx * zoom_level
                wy = my * zoom_level
                cw = CAMERA_WIDTH * zoom_level
                ch = CAMERA_HEIGHT * zoom_level
                aim_angle = math.degrees(math.atan2(wy - ch / 2.0,
                                                    wx - cw / 2.0))
            else:
                aim_angle = player.angle
            player.shoot(bullet_sprite, aim_angle=aim_angle)

        # --- ЛОГИКА ИГРЫ (физика, коллизии, генерация) ---

        room_x = 0
        room_y = 0
        local_x = 0
        local_y = 0
        current_sector = None
        check_objects = []

        if not player.on_planet_surface:
            room_x = int(player.x // ROOM_WIDTH)
            room_y = int(player.y // ROOM_HEIGHT)
            local_x = player.x % ROOM_WIDTH
            local_y = player.y % ROOM_HEIGHT

            # Запомненные статичные объекты на мини-карте НЕ сбрасываются при
            # смене комнаты: сектора кэшируются (id объектов стабильны), поэтому
            # при возврате в уже исследованный сектор астероиды/станция/осколок
            # снова видны, если их видели или сканировали ранее. В новом секторе
            # объекты имеют новые id и скрыты до контакта/скана.
            should_preload = False
            if (local_x < trigger_distance_x or local_x > ROOM_WIDTH - trigger_distance_x or
                    local_y < trigger_distance_y or local_y > ROOM_HEIGHT - trigger_distance_y):
                should_preload = True

            if should_preload:
                generator.preload_neighbors(room_x, room_y, asteroid_sprites, wreck_sprite=wreck_sprite,
                                            planet_sprite=planet_sprite, station_sprite=station_sprite)

            current_sector = generator.get_sector(room_x, room_y, asteroid_sprites, wreck_sprite=wreck_sprite,
                                                  planet_sprite=planet_sprite, station_sprite=station_sprite)

            # --- ПЕРЕНОС ПРЕСЛЕДУЮЩИХ ВРАГОВ МЕЖДУ СЕКТОРАМИ ---
            # Если разведчик/истребитель покинул свой родной сектор (преследует
            # игрока за границей), переносим его в objects сектора, где он сейчас
            # физически находится, чтобы он не исчезал при переходе игрока.
            _relocate_enemies_between_sectors(generator, room_x, room_y)

            # --- КАРАВАН ТРАНСПОРТНИКОВ В СЕКТОРЕ (-2, -2) ---
            # Появляется, когда игрок входит в сектор.
            if room_x == -2 and room_y == -2 and not convoy_spawned and not player.on_planet_surface:
                convoy_spawned = True
                convoy_alive = True
                convoy_spawn_done = False
                convoy_last_seen = pygame.time.get_ticks() / 1000.0
                convoy_ships.clear()
                convoy_interceptors.clear()
                # Случайное направление движения каравана
                conv_angle = random.uniform(0, 360)
                convoy_center_x = room_x * ROOM_WIDTH + ROOM_WIDTH // 2
                convoy_center_y = room_y * ROOM_HEIGHT + ROOM_HEIGHT // 2
                convoy_count = random.randint(5, 8)
                for i in range(convoy_count):
                    # Слегка разбрасываем транспортники вокруг центра каравана
                    off_x = random.uniform(-300, 300)
                    off_y = random.uniform(-300, 300)
                    tr = TransportShip(
                        x=convoy_center_x + off_x,
                        y=convoy_center_y + off_y,
                        idle_sprite=transport_idle,
                        movement_sprites=transport_anim,
                        sector_x=room_x,
                        sector_y=room_y,
                        room_width=ROOM_WIDTH,
                        room_height=ROOM_HEIGHT,
                        flight_angle=conv_angle + random.uniform(-15, 15)
                    )
                    tr.set_sector(current_sector)
                    convoy_ships.append(tr)
                print(f"[CONVOY] Караван из {len(convoy_ships)} транспортников создан в секторе ({room_x}, {room_y})")

            # Жизненный цикл каравана (если создан)
            if convoy_spawned and convoy_alive:
                now_s = pygame.time.get_ticks() / 1000.0
                # Проверка: игрок видит/сканировал караван в этом секторе?
                player_here = (room_x == -2 and room_y == -2)
                seen_convoy = False
                if player_here:
                    for tr in convoy_ships:
                        if not tr.is_destroyed:
                            in_view = (camera.x <= tr.x <= camera.x + camera.width and
                                       camera.y <= tr.y <= camera.y + camera.height)
                            if in_view or math.hypot(tr.x - player.x, tr.y - player.y) <= 400:
                                seen_convoy = True
                                break
                if seen_convoy:
                    convoy_last_seen = now_s
                elif convoy_last_seen is not None and (now_s - convoy_last_seen) >= 60.0:
                    # Не сканирован и не виден 1 минуту (игрок в секторе) — караван исчезает.
                    if player_here and current_sector:
                        convoy_ships.clear()
                        convoy_alive = False
                        print("[CONVOY] Караван исчез (не виден 1 минуту)")

            # Спавн истребителей после нападения на караван (через 10 секунд)
            if convoy_spawned and convoy_alive and not convoy_spawn_done:
                any_alerted = any(getattr(tr, 'alerted', False) for tr in convoy_ships)
                if any_alerted:
                    # ждём 10 секунд с момента первой атаки
                    alert_start = min(tr.alert_time for tr in convoy_ships if getattr(tr, 'alerted', False))
                    if (pygame.time.get_ticks() / 1000.0 - alert_start) >= 10.0:
                        convoy_spawn_done = True
                        if room_x == -2 and room_y == -2 and current_sector:
                            for _ in range(5):
                                ix = room_x * ROOM_WIDTH + random.randint(200, ROOM_WIDTH - 200)
                                iy = room_y * ROOM_HEIGHT + random.randint(200, ROOM_HEIGHT - 200)
                                inter = DestroyerShip(
                                    x=ix, y=iy,
                                    idle_sprite=interceptor_idle,
                                    movement_sprites=interceptor_anim,
                                    sector_x=room_x,
                                    sector_y=room_y,
                                    room_width=ROOM_WIDTH,
                                    room_height=ROOM_HEIGHT,
                                )
                                inter.set_sector(current_sector)
                                convoy_interceptors.append(inter)
                                current_sector.objects.append(inter)
                            print("[CONVOY] Истребители вызваны караваном (5 шт) — атакуют игрока")

            # --- ПЕРЕНОС ОСКОЛКОВ QUICK SHUTTLE ИЗ sector.objects В debris_list ---
            if current_sector and current_sector.objects:
                for obj in current_sector.objects[:]:
                    if isinstance(obj, ShipDebris):
                        debris_list.append(obj)
                        current_sector.objects.remove(obj)
                        print(f"[DEBUG] Осколок Quick Shuttle перенесён в debris_list")


            if current_sector and current_sector.asteroids:
                check_objects = current_sector.asteroids

        # --- ЗАХВАТ ЦЕЛИ ДЛЯ РАКЕТЫ ---
        locked_target = None
        if current_sector and not player.on_planet_surface and not player.is_landing and not player.is_docking and not player.is_docked and not player.is_destroyed and not ui_active and not ship_menu.is_open:

            for obj in current_sector.objects:
                if isinstance(obj, (ScoutShip, DestroyerShip)) and not obj.is_destroyed:
                    dx = obj.x - player.x
                    dy = obj.y - player.y
                    dist = math.hypot(dx, dy)
                    if dist <= 500:
                        target_angle = math.degrees(math.atan2(dy, dx))
                        angle_diff = target_angle - player.angle
                        while angle_diff > 180:
                            angle_diff -= 360
                        while angle_diff < -180:
                            angle_diff += 360
                        if abs(angle_diff) <= 60:
                            locked_target = obj
                            break

        # --- ЗАПУСК РАКЕТЫ ---
        if fire_rocket:
            fire_rocket = False
            if not player.on_planet_surface and not player.is_landing and not player.is_docking and not player.is_docked and not player.is_destroyed and not ui_active and not ship_menu.is_open:
                # Ракетный отсек цел — можно запускать ракеты
                if player.modules.get("rockets", 100) > 0:
                    rocket = Rocket(
                        x=player.x,
                        y=player.y,
                        angle=player.angle,
                        target=locked_target
                    )
                    rocket.set_sprites(rocket_sprites)
                    rockets.append(rocket)

        # ВАЖНО: Вызываем update игрока, передавая список объектов.
        hit_asteroid = player.update(world_objects=check_objects)

        # --- ЛОГИКА GAME OVER ---
        if player.is_destroyed and game_over_state == 0:
            game_over_state = 1
            game_over_start_time = pygame.time.get_ticks()

        if game_over_state == 1:
            elapsed = (pygame.time.get_ticks() - game_over_start_time) / 1000.0
            screen_dim_alpha = min(160, int(160 * (elapsed / 3.0)))
            if elapsed >= 3.0:
                game_over_state = 2
                screen_dim_alpha = 160

        if game_over_state == 2:
            screen_dim_alpha = 160


        if hit_asteroid:
            # --- ЕДИНАЯ ФИЗИКА СТОЛКНОВЕНИЙ ДЛЯ ВСЕХ АСТЕРОИДОВ ---
            momentum_x = player.last_vx * player_mass
            momentum_y = player.last_vy * player_mass

            if abs(momentum_x) < 0.01 and abs(momentum_y) < 0.01:
                # Корабль почти стоял — слабый случайный толчок
                push_x = random.uniform(-0.5, 0.5) * 0.1
                push_y = random.uniform(-0.5, 0.5) * 0.1
            else:
                # Передача импульса от корабля к астероиду
                push_x = momentum_x / hit_asteroid.mass
                push_y = momentum_y / hit_asteroid.mass

            hit_asteroid.apply_knockback(push_x, push_y)

            # Отдача кораблю (зависит от массы астероида)
            recoil_factor = 0.2
            player.velocity.x -= push_x * (hit_asteroid.mass / player_mass) * recoil_factor
            player.velocity.y -= push_y * (hit_asteroid.mass / player_mass) * recoil_factor

        # --- ПОПАДАНИЕ ПУЛЬ ПО АСТЕРОИДАМ ---
        new_fragments = []
        if current_sector and current_sector.asteroids:
            for bullet in player.bullets[:]:
                if not bullet.is_active():
                    continue
                for ast in current_sector.asteroids:
                    if ast.marked_for_removal:
                        continue
                    if bullet.rect.colliderect(ast.rect):
                        ast.take_damage(bullet.damage)
                        if bullet in player.bullets:
                            player.bullets.remove(bullet)
                            explosions.append(Explosion(bullet.x, bullet.y, sparks_sprites))

                        if ast.hp <= 0:
                            ast.marked_for_removal = True
                            if player.collecting_asteroid is ast:
                                player.stop_collection()
                            fragments = ast.spawn_fragments(asteroid_sprites)
                            for frag in fragments:
                                if frag is not None:
                                    new_fragments.append(frag)
                        break
        # --- ПОПАДАНИЕ ПУЛЬ ПО ТЕСТОВОМУ КОРАБЛЮ ИЗ ЧАСТЕЙ ---
        if current_sector and current_sector.objects:
            from game_objects.comp_test_ship import CompTestShip
            for bullet in player.bullets[:]:
                if not bullet.is_active():
                    continue
                for obj in current_sector.objects:
                    if not isinstance(obj, CompTestShip) or obj.is_destroyed:
                        continue
                    if obj.hit(bullet.rect):
                        if bullet in player.bullets:
                            player.bullets.remove(bullet)
                            explosions.append(Explosion(bullet.x, bullet.y, sparks_sprites))
                        # Анимированный взрыв спрайтов expl_01_anim ТОЛЬКО при
                        # разрушении модуля (HP <= 0), в позиции модуля.
                        if obj.destroyed_this_hit and anim_explosion_sprites \
                                and obj.destroyed_this_pos:
                            ex_x, ex_y = obj.destroyed_this_pos
                            explosions.append(Explosion(ex_x, ex_y,
                                                        anim_explosion_sprites, frame_delay=4))
                        break

        # --- ПОПАДАНИЕ ПУЛЬ ПО АМЁБЕ ---
        if current_sector and current_sector.objects:
            for bullet in player.bullets[:]:
                if not bullet.is_active():
                    continue
                for obj in current_sector.objects:
                    if isinstance(obj, SpaceAmoeba) and not obj.is_destroyed:
                        if bullet.rect.colliderect(obj.rect):
                            obj.take_damage(bullet.damage)
                            if bullet in player.bullets:
                                player.bullets.remove(bullet)
                                explosions.append(Explosion(bullet.x, bullet.y, sparks_sprites))
                            break

        # --- ПОПАДАНИЕ ПУЛЬ ПО ТРАНСПОРТНИКАМ КАРАВАНА ---
        # Удар по транспортнику = нападение на караван (тревога + спавн истребителей).
        if current_sector and current_sector.objects:
            for bullet in player.bullets[:]:
                if not bullet.is_active():
                    continue
                for tr in convoy_ships[:]:
                    if tr.is_destroyed:
                        continue
                    if bullet.rect.colliderect(tr.rect):
                        tr.take_damage(bullet.damage)
                        if bullet in player.bullets:
                            player.bullets.remove(bullet)
                            explosions.append(Explosion(bullet.x, bullet.y, sparks_sprites))
                        if tr.is_destroyed and tr in current_sector.objects:
                            current_sector.objects.remove(tr)
                        break

        # --- ПОПАДАНИЕ ПУЛЬ ПО ВРАЖЕСКИМ КОРАБЛЯМ (разведчик/истребитель) ---
        if current_sector and current_sector.objects:
            for bullet in player.bullets[:]:
                if not bullet.is_active():
                    continue
                for obj in current_sector.objects:
                    if not isinstance(obj, (ScoutShip, DestroyerShip)) or obj.is_destroyed:
                        continue
                    if bullet.rect.colliderect(obj.rect):
                        obj.take_damage(bullet.damage)
                        # Стрелок обнаружен: истребитель поворачивается к нему
                        # (даже если выстрел сзади) и вступает в бой.
                        obj.on_shot_damaged(player)
                        if bullet in player.bullets:
                            player.bullets.remove(bullet)
                            explosions.append(Explosion(bullet.x, bullet.y, sparks_sprites))
                        # Если враг уничтожен — спавним осколки
                        if obj.is_destroyed:
                            debris_sprites = None
                            if isinstance(obj, DestroyerShip):
                                debris_sprites = destroyer_debris_sprites
                            elif isinstance(obj, ScoutShip):
                                debris_sprites = scout_debris_sprites
                            if debris_sprites:
                                for debris_sprite in debris_sprites:
                                    debris = ShipDebris(obj.x, obj.y, debris_sprite)
                                    debris_list.append(debris)
                            # Анимированный взрыв expl_01_anim при разрушении (HP <= 0)
                            if obj.just_destroyed and anim_explosion_sprites:
                                explosions.append(Explosion(obj.x, obj.y,
                                                            anim_explosion_sprites, frame_delay=4))
                        break

        # --- ОБНОВЛЕНИЕ РАКЕТ ---
        for rocket in rockets[:]:
            rocket.update()
            if rocket.check_hit():
                rad = math.radians(rocket.angle)
                ex = rocket.x + math.cos(rad) * 20
                ey = rocket.y + math.sin(rad) * 20
                explosions.append(Explosion(ex, ey, explosion_sprites))

                target = rocket.target
                was_destroyed = target.is_destroyed
                target.take_damage(100)

                # Если корабль только что уничтожен — спавним осколки
                if not was_destroyed and target.is_destroyed:
                    debris_sprites = []

                    if isinstance(target, WardenShip) and orbital_warden_debris_sprites:
                        # Для Стража используем его уникальные 19 осколков
                        debris_sprites = orbital_warden_debris_sprites
                        print("[ACTION] Орбитальный страж разрушен на осколки!")

                    elif isinstance(target, DestroyerShip) and destroyer_debris_sprites:
                        debris_sprites = destroyer_debris_sprites

                    elif isinstance(target, ScoutShip) and scout_debris_sprites:
                        debris_sprites = scout_debris_sprites

                    if debris_sprites:
                        for debris_sprite in debris_sprites:
                            debris = ShipDebris(target.x, target.y, debris_sprite)
                            debris_list.append(debris)
                        if current_sector and target in current_sector.objects:
                            current_sector.objects.remove(target)

                    # Анимированный взрыв expl_01_anim при разрушении разведчика/истребителя
                    if isinstance(target, (ScoutShip, DestroyerShip)) \
                            and target.just_destroyed and anim_explosion_sprites:
                        explosions.append(Explosion(target.x, target.y,
                                                    anim_explosion_sprites, frame_delay=4))

                rockets.remove(rocket)
            elif not rocket.is_active():
                rockets.remove(rocket)

        # --- ОБНОВЛЕНИЕ ВЗРЫВОВ ---
        for exp in explosions[:]:
            exp.update()
            if exp.done:
                explosions.remove(exp)

        # --- ОБНОВЛЕНИЕ ОСКОЛКОВ ---
        for debris in debris_list[:]:
            debris.update()
            if debris.marked_for_removal:
                debris_list.remove(debris)

        # --- ОБНОВЛЕНИЕ ДРОНОВ ---

        # 1. Обычные дроны (сканеры и т.д.)
        for drone in drones[:]:
            drone.update()
            if drone.done:
                drones.remove(drone)

        # 2. Ремонтные дроны (с очисткой словаря active_repairs)
        for rd in repair_drones[:]:
            rd.update()

            # ГЛАВНОЕ: Проверяем флаг завершения работы дрона
            if rd.done:
                # Удаляем дрон из списка
                repair_drones.remove(rd)

                # Формируем ключ, который использовали при создании дрона
                repair_key = (id(rd.target_ship), rd.module_name)

                # Удаляем запись из словаря активных ремонтов
                # .pop(key, None) безопасно удалит ключ, если он есть, и не вызовет ошибку, если его нет
                active_repairs.pop(repair_key, None)

                print(f"[DEBUG] Ремонт дроном завершен. Ключ удален: {repair_key}")

        # Добавляем фрагменты в сектор
        if new_fragments and current_sector:
            current_sector.asteroids.extend(new_fragments)

        # ОЧИСТКА УДАЛЕННЫХ АСТЕРОИДОВ
        if current_sector and current_sector.asteroids:
            current_sector.asteroids = [
                ast for ast in current_sector.asteroids if not ast.marked_for_removal
            ]
        # ОЧИСТКА АМЁБЫ (только когда fully_destroyed)
        if current_sector and current_sector.objects:
            current_sector.objects = [
                obj for obj in current_sector.objects
                if not (isinstance(obj, SpaceAmoeba) and obj.fully_destroyed)
            ]
            # ОЧИСТКА РАЗВЕДЧИКОВ, ПОЛНОСТЬЮ РАСТВОРЁННЫХ В АМЁБЕ
            current_sector.objects = [
                obj for obj in current_sector.objects
                if not (isinstance(obj, ScoutShip) and getattr(obj, 'fully_digested', False))
            ]
        # --- СПАВН ОРБИТАЛЬНОГО СТРАЖА В КОМНАТЕ (1, 0) ---
        if room_x == 1 and room_y == 0 and not warden_spawned and not player.on_planet_surface:
            warden_spawned = True

            room_center_x = 1 * ROOM_WIDTH + ROOM_WIDTH // 2
            room_center_y = 0 * ROOM_HEIGHT + ROOM_HEIGHT // 2

            dx = room_center_x - player.x
            dy = room_center_y - player.y
            dist = math.hypot(dx, dy)
            if dist > 0:
                dx /= dist
                dy /= dist

            spawn_x = room_center_x + dx * (ROOM_WIDTH // 2 + 300)
            spawn_y = room_center_y + dy * (ROOM_HEIGHT // 2 + 300)

            flight_angle = math.degrees(math.atan2(-dy, -dx))

            warden = WardenShip(
                x=spawn_x,
                y=spawn_y,
                idle_sprite=warden_idle,
                movement_sprites=warden_anim,
                direction_angle=flight_angle
            )
            warden_list.append(warden)
            warden.set_asteroid_sprites(asteroid_sprites)
            print(f"[DEBUG] Орбитальный страж создан в комнате (1, 0)")

        # --- ОБНОВЛЕНИЕ ОРБИТАЛЬНОГО СТРАЖА ---
        for warden in warden_list[:]:
            w_room_x = int(warden.x // ROOM_WIDTH)
            w_room_y = int(warden.y // ROOM_HEIGHT)
            w_sector = generator.get_sector(w_room_x, w_room_y, asteroid_sprites,
                                            wreck_sprite=wreck_sprite, planet_sprite=planet_sprite,
                                            station_sprite=station_sprite)
            warden.set_sector(w_sector)
            warden.update(camera_rect=camera)

            # Собираем осколки от тарана и добавляем в сектор стража
            if warden.pending_fragments:
                w_sector.asteroids.extend(warden.pending_fragments)
                warden.pending_fragments.clear()

            if w_sector and hasattr(w_sector, 'asteroids') and w_sector.asteroids:
                w_sector.asteroids = [
                    ast for ast in w_sector.asteroids if not ast.marked_for_removal
                ]

            # Уничтожение стража — взрыв + удаление
            if warden.is_destroyed:
                explosions.append(Explosion(warden.x, warden.y, explosion_sprites))

                # Спавним 19 осколков Орбитального Стража
                if orbital_warden_debris_sprites:
                    for debris_sprite in orbital_warden_debris_sprites:
                        debris = ShipDebris(warden.x, warden.y, debris_sprite)
                        debris_list.append(debris)
                    print(
                        f"[ACTION] Орбитальный страж разрушен при таране — {len(orbital_warden_debris_sprites)} осколков добавлено")

                warden_list.remove(warden)
                continue

            if warden.should_despawn:
                warden_list.remove(warden)
                print("[DEBUG] Орбитальный страж исчез (вне поля зрения 15 сек)")

        # --- ОБНОВЛЕНИЕ ТРАНСПОРТНИКОВ КАРАВАНА (движутся сквозь сектора) ---
        for tr in convoy_ships[:]:
            # Синхронизируем сектор транспортника с его текущей позицией
            tr_sx = int(tr.x // ROOM_WIDTH)
            tr_sy = int(tr.y // ROOM_HEIGHT)
            tr_sector = generator.get_sector(tr_sx, tr_sy, asteroid_sprites,
                                             wreck_sprite=wreck_sprite, planet_sprite=planet_sprite,
                                             station_sprite=station_sprite)
            tr.set_sector(tr_sector)
            tr.update()
        # Истребители каравана направлены на игрока и обновляются в цикле объектов,
        # но добавим отдельный проход, чтобы они точно преследовали игрока.
        for inter in convoy_interceptors[:]:
            if inter.is_destroyed:
                continue
            inter.update(target=player)

        # --- ОБНОВЛЕНИЕ КРИСТАЛЛОВ ---
        for crystal in crystals[:]:
            crystal.update()

        # --- СПАВН КРИСТАЛЛОВ ИЗ АМЁБЫ ---
        if current_sector and current_sector.objects:
            for obj in current_sector.objects:
                if isinstance(obj, SpaceAmoeba) and obj.pending_crystal_count > 0:
                    for _ in range(obj.pending_crystal_count):
                        cx = obj.x + random.uniform(-40, 40)
                        cy = obj.y + random.uniform(-40, 40)
                        crystals.append(Crystal(cx, cy, crystal_sprite))
                    obj.pending_crystal_count = 0

        # --- ОЧИСТКА СОБРАННЫХ КРИСТАЛЛОВ ---
        crystals = [c for c in crystals if not c.marked_for_removal]

        # --- ПЛАВНЫЙ ЗУМ (клавиша Z) ---
        # zoom_level плавно стремится к zoom_target; размер камеры и буфера мира
        # пересоздаётся под промежуточный масштаб здесь, ДО центрирования камеры,
        # чтобы позиция игрока оставалась в центре без рывков.
        if abs(zoom_level - zoom_target) > 0.0005:
            if zoom_level < zoom_target:
                zoom_level = min(zoom_target, zoom_level + zoom_speed)
            else:
                zoom_level = max(zoom_target, zoom_level - zoom_speed)
            vw = max(CAMERA_WIDTH, int(round(CAMERA_WIDTH * zoom_level)))
            vh = max(CAMERA_HEIGHT, int(round(CAMERA_HEIGHT * zoom_level)))
            if world_surf.get_size() != (vw, vh):
                world_surf = pygame.Surface((vw, vh), pygame.SRCALPHA)
            camera.width = vw
            camera.height = vh
        else:
            # Пришли к цели — приводим окончательные размеры
            vw = max(CAMERA_WIDTH, int(round(CAMERA_WIDTH * zoom_target)))
            vh = max(CAMERA_HEIGHT, int(round(CAMERA_HEIGHT * zoom_target)))
            if world_surf.get_size() != (vw, vh):
                world_surf = pygame.Surface((vw, vh), pygame.SRCALPHA)
                camera.width, camera.height = vw, vh

        # Движение камеры
        if player.on_planet_surface:
            target_x = max(0, min(player.x - CAMERA_WIDTH // 2, PLANET_ROOM_WIDTH - CAMERA_WIDTH))
            target_y = max(0, min(player.y - CAMERA_HEIGHT // 2, PLANET_ROOM_HEIGHT - CAMERA_HEIGHT))
            camera.topleft = (target_x, target_y)
        else:
            target_x = player.x - camera.width // 2
            target_y = player.y - camera.height // 2
            camera.topleft = (target_x, target_y)

        # --- ОТРИСОВКА ---
        if player.on_planet_surface:
            screen.fill((135, 206, 235))
            player.draw(screen, camera.topleft, interaction_target=None)
        else:
            # Игровая сцена космоса рисуется в увеличенный буфер (зум out),
            # затем сжимается в окно ниже в финальном блоке. Размер буфера и
            # camera уже выставлен блоком плавного зума выше (перед движением).
            # Прозрачный фон: звёзды рисуются отдельно на финальном экране (не
            # масштабируются зумом и не «уезжают», оставаясь фоном бесконечности).

            # Очищаем буфер ПРОЗРАЧНЫМ цветом каждый кадр, иначе на прозрачном
            # SRCALPHA-поверх невычищенный предыдущий кадр «наслаивается» и
            # движущиеся объекты оставляют шлейфы. Звёзды поверх не пишутся —
            # их рисуют на финальном экране после сжатия буфера.
            world_surf.fill((0, 0, 0, 0))

            all_objects = []
            if current_sector:
                if hasattr(current_sector, 'asteroids') and current_sector.asteroids:
                    all_objects.extend(current_sector.asteroids)
                if hasattr(current_sector, 'objects') and current_sector.objects:
                    all_objects.extend(current_sector.objects)

            for obj in all_objects:
                if isinstance(obj, list):
                    continue

                if hasattr(obj, 'update') and not paused:
                    if isinstance(obj, DestroyerShip):
                        obj.update(target=player)
                    elif isinstance(obj, SpaceAmoeba):
                        obj.update(target=player)
                    elif isinstance(obj, CompTestShip):
                        obj.update(target=player)
                    else:
                        obj.update()

                show_highlight = False
                if (hasattr(obj, 'x') and hasattr(obj, 'y') and hasattr(obj, 'highlight_radius')):
                    dist_sq = (obj.x - player.x) ** 2 + (obj.y - player.y) ** 2
                    radius_sq = obj.highlight_radius ** 2
                    if dist_sq <= radius_sq:
                        show_highlight = True

                if hasattr(obj, 'draw'):
                    if isinstance(obj, (StaticShip, StaticPlanet, Station)):
                        obj.draw(world_surf, camera, show_highlight=show_highlight)
                    elif isinstance(obj, CompTestShip):
                        obj.draw(world_surf, camera, player=player)
                    else:
                        obj.draw(world_surf, camera)

            # --- СЕРАЯ ОКРУЖНОСТЬ ВОКРУГ MOD04 АСТЕРОИДОВ ---
            if current_sector and current_sector.asteroids:
                for ast in current_sector.asteroids:
                    if (ast.type_key.startswith("ast_mod04") or ast.type_key.startswith(
                            "ast_mod01")) and ast.size_px == 16:
                        dist_sq = (ast.x - player.x) ** 2 + (ast.y - player.y) ** 2
                        if dist_sq <= 150 ** 2:
                            sx = int(ast.x - camera.x)
                            sy = int(ast.y - camera.y)
                            pygame.draw.circle(world_surf, (128, 128, 128), (sx, sy), 32, 1)

            # --- СЕРАЯ ОКРУЖНОСТЬ ВОКРУГ ОСКОЛКОВ ---
            for debris in debris_list:
                if debris.marked_for_removal:
                    continue
                dist_sq = (debris.x - player.x) ** 2 + (debris.y - player.y) ** 2
                if dist_sq <= 150 ** 2:
                    sx = int(debris.x - camera.x)
                    sy = int(debris.y - camera.y)
                    pygame.draw.circle(world_surf, (128, 128, 128), (sx, sy), 40, 1)
            # --- СЕРАЯ ОКРУЖНОСТЬ ВОКРУГ КРИСТАЛЛОВ ---
            for crystal in crystals:
                if crystal.marked_for_removal:
                    continue
                dist_sq = (crystal.x - player.x) ** 2 + (crystal.y - player.y) ** 2
                if dist_sq <= 150 ** 2:
                    sx = int(crystal.x - camera.x)
                    sy = int(crystal.y - camera.y)
                    pygame.draw.circle(world_surf, (128, 128, 128), (sx, sy), 32, 1)

            for bullet in player.bullets:
                bullet.draw(world_surf, camera)

            # --- ПРИЦЕЛЬНАЯ ПОДСКАЗКА ---
            if locked_target:
                sx = int(locked_target.x - camera.x)
                sy = int(locked_target.y - camera.y)
                # Прозрачная поверхность 80×80
                reticle = pygame.Surface((80, 80), pygame.SRCALPHA)
                # Неоновый квадрат, толщина 1px, полупрозрачный
                pygame.draw.rect(reticle, (*HUD_NEON[:3], 120), (0, 0, 80, 80), 1)
                # Неоновая точка в центре
                pygame.draw.circle(reticle, (*HUD_NEON[:3], 160), (40, 40), 2)
                world_surf.blit(reticle, (sx - 40, sy - 40))

            # --- РАКЕТЫ ---
            for rocket in rockets:
                rocket.draw(world_surf, camera)

            # Когда создаешь ракеты (или в цикле спавна):
            for r in rockets:
                if trail_sprite:
                    r.set_trail_sprite(trail_sprite)

            # --- ВЗРЫВЫ ---
            for exp in explosions:
                exp.draw(world_surf, camera)

            # --- ОСКОЛКИ ---
            for debris in debris_list:
                debris.draw(world_surf, camera)

            # --- КРИСТАЛЛЫ ---
            for crystal in crystals:
                if not crystal.marked_for_removal:
                    crystal.draw(world_surf, camera)

            # --- ДРОНЫ ---
            for drone in drones:
                drone.draw(world_surf, camera)

            # --- ОРБИТАЛЬНЫЙ СТРАЖ ---
            for warden in warden_list:
                warden.draw(world_surf, camera)

            # --- ТРАНСПОРТНИКИ КАРАВАНА (рисуются всегда, даже вне текущего сектора) ---
            for tr in convoy_ships:
                tr.draw(world_surf, camera)

            # --- ПУЛИ ИСТРЕБИТЕЛЯ ---
            if not paused:
                for obj in all_objects:
                    if isinstance(obj, DestroyerShip):
                        for bullet in obj.bullets[:]:
                            bullet.update()
                            if not bullet.is_active():
                                obj.bullets.remove(bullet)
                            elif bullet.rect.colliderect(player.rect):
                                player.take_damage(
                                    bullet.damage,
                                    attacker_pos=(bullet.x, bullet.y),
                                    attack_dir=(-bullet.velocity.x, -bullet.velocity.y))
                                obj.bullets.remove(bullet)
                        for bullet in obj.bullets:
                            bullet.draw(world_surf, camera)

                        # --- МЕНЮ ОБЛОМКА (голографические кнопки) ---

            # --- ПУЛИ ЭСМИНЦА (CompTestShip) ---
            if not paused:
                for obj in all_objects:
                    if not isinstance(obj, CompTestShip) or obj.is_destroyed:
                        continue
                    obj.update_bullets()
                    for bullet in obj.bullets[:]:
                        if bullet.rect.colliderect(player.rect):
                            player.take_damage(
                                bullet.damage,
                                attacker_pos=(bullet.x, bullet.y),
                                attack_dir=(-bullet.velocity.x, -bullet.velocity.y))
                            if bullet in obj.bullets:
                                obj.bullets.remove(bullet)
                    obj.draw_bullets(world_surf, camera)
                    # Отрисовка дронов-ремонтников (ПОСЛЕ всех кораблей, но ДО UI)
            # Отрисовка дронов-ремонтников (ПОСЛЕ всех кораблей, но ДО UI)
            for rd in repair_drones:
                rd.draw(world_surf, camera)

            # Полоса прогресса ремонта (если активен дрон-ремонтник)
            h_time = pygame.time.get_ticks() / 1000.0
            for rd in repair_drones:
                if rd.target_ship and not getattr(rd.target_ship, 'is_disassembled', False):
                    draw_repair_progress_bar(world_surf, rd.target_ship, repair_drones, camera, h_time)
                    break

            # --- ПЛАВНОЕ ЗАТЕМНЕНИЕ ФОНА, когда открыто меню ---
            # Затемняем только игровой фон (world_surf), UI меню рисует поверх него и остаётся ярким.
            # Цвет/прозрачность — как в меню паузы (чёрный, 140).
            menu_open = (ship_menu.is_open or wreck_ship_menu.is_open or
                         (ui_active and ui_target_wreck) or repair_menu_active)
            menu_dim_target = 140 if menu_open else 0
            if menu_dim_alpha < menu_dim_target:
                menu_dim_alpha = min(menu_dim_target, menu_dim_alpha + 4)
            else:
                menu_dim_alpha = max(0, menu_dim_alpha - 4)
            if menu_dim_alpha > 1:
                dim_surf = pygame.Surface((camera.width, camera.height), pygame.SRCALPHA)
                dim_surf.fill((0, 0, 0, int(menu_dim_alpha)))
                world_surf.blit(dim_surf, (0, 0))

            if ui_active and ui_target_wreck:
                if ui_target_wreck.is_disassembled or (
                        ui_target_sector and ui_target_wreck not in ui_target_sector.objects
                ):
                    ui_active = False
                    ui_target_wreck = None
                    if wreck_ship_menu.is_open:
                        wreck_ship_menu.close()
                else:
                    wreck_sx = int(ui_target_wreck.x - camera.x)
                    wreck_sy = int(ui_target_wreck.y - camera.y)
                    h_time = pygame.time.get_ticks() / 1000.0
                    module_buttons_rects = {}

                    if ui_mode == "storage":
                        # --- РЕЖИМ СКЛАДА ---
                        h_base_x = wreck_sx + 60
                        h_base_y = wreck_sy - 100
                        storage_repair_switch_rect = draw_storage_ui(
                            world_surf, ui_target_wreck, player, resource_surfaces,
                            h_base_x, h_base_y, h_time,
                            storage_deposit_rects, storage_withdraw_rects
                        )

                    elif not ui_target_wreck.is_scanned:
                        # --- ЭТАП 1: меню сканирования ---
                        h_btn_w, h_btn_h = 180, 30
                        h_base_x = wreck_sx + 60
                        h_base_y = wreck_sy - h_btn_h - 4
                        scan_button_rect = pygame.Rect(h_base_x, h_base_y, h_btn_w, h_btn_h)
                        disassemble_button_rect = pygame.Rect(0, 0, 0, 0)
                        draw_hologram_button(world_surf, "СКАНИРОВАНИЕ",
                                             h_base_x, h_base_y, h_btn_w, h_btn_h, h_time)
                    else:
                        # --- ЭТАП 2: отчёт сканирования (схема обломка) ---
                        # Рисуем голографическую схему обломка с модулями и колонкой ремонта.
                        if wreck_schema_sprite is not None:
                            # Ключевые модули для активации "СЕСТЬ ЗА ШТУРВАЛ"
                            hull_ok = ui_target_wreck.modules.get("Корпус", 0) >= 100
                            engines_ok = ui_target_wreck.modules.get("Двигатель", 0) >= 30

                            # В опасном секторе (враги, страж, амёбы рядом) меню ремонта недоступно
                            if not wreck_ship_menu.is_open and not sector_is_dangerous():
                                wreck_ship_menu.open_wreck(
                                    wreck_schema_sprite,
                                    ui_target_wreck,
                                    player,
                                    (ui_target_wreck.x - camera.x, ui_target_wreck.y - camera.y),
                                    title="СХЕМА ОБЛОМКА"
                                )
                            wreck_ship_menu.draw(world_surf, mouse_pos=wpos)
                            module_buttons_rects = {}  # кнопки-модули старым способом не нужны

                            # Координаты схемы для позиционирования остальных кнопок
                            sch = wreck_ship_menu.ship_rect
                            h_base_x = sch.right + 40
                            h_btn_w, h_btn_h = 200, 30

                            # Кнопка "СЕСТЬ ЗА ШТУРВАЛ" — ПОД схемой корабля,
                            # чтобы не перекрывать её.
                            base_y = sch.bottom + 20
                            disassemble_button_rect = pygame.Rect(0, 0, 0, 0)
                            scan_button_rect = pygame.Rect(0, 0, 0, 0)
                            storage_switch_rect = pygame.Rect(0, 0, 0, 0)

                            # "СЕСТЬ ЗА ШТУРВАЛ"
                            pilot_button_rect = pygame.Rect(0, 0, 0, 0)
                            by = base_y
                            if hull_ok and engines_ok:
                                pilot_button_rect = pygame.Rect(sch.x, by, h_btn_w, h_btn_h)
                                draw_hologram_button(world_surf, "СЕСТЬ ЗА ШТУРВАЛ",
                                                     sch.x, by, h_btn_w, h_btn_h, h_time)
                        else:
                            # Запасной вариант — старый список кнопок модулей
                            h_base_x = wreck_sx + 60
                            h_base_y = wreck_sy - 80
                            last_btn_y = draw_hologram_scan_report(
                                world_surf, ui_target_wreck.ship_name,
                                ui_target_wreck.modules,
                                h_base_x, h_base_y, h_time, module_buttons_rects
                            )
                            h_btn_w, h_btn_h = 200, 30
                            disassemble_button_rect = pygame.Rect(0, 0, 0, 0)
                            scan_button_rect = pygame.Rect(0, 0, 0, 0)
                            storage_switch_rect = pygame.Rect(0, 0, 0, 0)

                            # "СЕСТЬ ЗА ШТУРВАЛ"
                            pilot_button_rect = pygame.Rect(0, 0, 0, 0)
                            if hull_ok and engines_ok:
                                pilot_y = last_btn_y + HUD_GAP
                                pilot_button_rect = pygame.Rect(h_base_x, pilot_y, h_btn_w, h_btn_h)
                                draw_hologram_button(world_surf, "СЕСТЬ ЗА ШТУРВАЛ",
                                                     h_base_x, pilot_y, h_btn_w, h_btn_h, h_time)

                    # --- ОТРИСОВКА МЕНЮ РЕМОНТА (если активно) ---
                    if repair_menu_active and repair_target_module:
                        repair_menu_x = wreck_sx + 280
                        repair_menu_y = wreck_sy - 100

                        draw_repair_cost_menu(
                            world_surf,
                            ui_target_wreck,
                            repair_target_module,
                            repair_needed_amount,
                            repair_menu_x,
                            repair_menu_y,
                            h_time
                        )

            # ОТРИСОВКА ИГРОКА
            player.draw(world_surf, camera.topleft, interaction_target=interaction_target)

            # --- МЕНЮ ДИАГНОСТИКИ/РЕМОНТА КОРАБЛЯ (предистория) ---
            # Рисуется в мировой буфер (координаты виртуального мира), затем зум-сжимается.
            if ship_menu.is_open:
                ship_menu.draw(world_surf, mouse_pos=pygame.mouse.get_pos())

            # --- ПРЕДУПРЕЖДЕНИЕ ОБ УТЕЧКЕ ТОПЛИВА (красная голограмма над кораблём) ---
            # --- СЖАТИЕ ЗУМ-БУФЕРА В ОКНО (отдаление камеры в COSMIC_ZOOM раз) ---
            # Буфер world_surf пересоздаётся каждый кадр в начале ветки else;
            # локальная scaled_view не перетирает постоянный буфер.

            # Звёздный фон рисуем на финальный экран (не масштабируем под zoom):
            # они остаются фоном бесконечности — не двигаются и не приближаются
            # при нажатии Z. Пустые места мира прозрачны, поэтому звёзды видно.
            screen.fill((0, 0, 20))
            if backgrounds and "stars" in backgrounds:
                stars = backgrounds["stars"]
                w, h = stars.get_size()
                # Очень медленный параллакс: звёзды почти неподвижны при zoom и
                # лишь чуть-чуть дрейфуют от движения корабля по миру (мир огромен).
                # Привязка к мировой координате игрока, а не к camera — zoom на неё
                # не влияет.
                spd = 0.02
                px = -int((player.x % w) * spd)
                py = -int((player.y % h) * spd)
                for bx in range(-1, CAMERA_WIDTH // w + 2):
                    for by in range(-1, CAMERA_HEIGHT // h + 2):
                        screen.blit(stars, (px + bx * w, py + by * h))

            scaled_view = pygame.transform.smoothscale(world_surf, (CAMERA_WIDTH, CAMERA_HEIGHT))
            screen.blit(scaled_view, (0, 0))

            # --- ГЛОБАЛЬНАЯ КАРТА (клавиша M) ---
            if global_map_open and not player.on_planet_surface:
                _draw_global_map(screen, h_time)

            # --- DEBUG: ИНДИКАТОР НАПРАВЛЕНИЯ ---
            if show_scout_indicator:

                enemies = []
                for key, sect in generator.sectors.items():
                    if hasattr(sect, 'objects') and sect.objects:
                        for obj in sect.objects:
                            if isinstance(obj, (ScoutShip, DestroyerShip)):
                                label = "Scout" if isinstance(obj, ScoutShip) else "Destroyer"
                                color = (0, 255, 0) if isinstance(obj, ScoutShip) else (255, 100, 0)
                                enemies.append((obj.x, obj.y, label, color))

                psx = player.x - camera.x
                psy = player.y - camera.y

                for ex, ey, label, color in enemies:
                    dx = ex - player.x
                    dy = ey - player.y
                    dist = math.hypot(dx, dy)

                    if dist > 80:
                        ndx = dx / dist
                        ndy = dy / dist
                        arrow_len = 100
                        ax = psx + ndx * arrow_len
                        ay = psy + ndy * arrow_len

                        pygame.draw.line(screen, color, (psx, psy), (ax, ay), 2)

                        angle = math.atan2(ndy, ndx)
                        tri = 12
                        p2 = (ax - math.cos(angle - 0.4) * tri,
                              ay - math.sin(angle - 0.4) * tri)
                        p3 = (ax - math.cos(angle + 0.4) * tri,
                              ay - math.sin(angle + 0.4) * tri)
                        pygame.draw.polygon(screen, color, [(ax, ay), p2, p3])

                        dist_text = f"{label}: {int(dist)}px"
                        ts = font_debug.render(dist_text, True, color)
                        screen.blit(ts, (ax + 8, ay - 8))
                    else:
                        pygame.draw.circle(screen, color, (int(psx), int(psy)), 40, 2)
                        near_text = font_debug.render(f"{label.upper()} HERE", True, color)
                        screen.blit(near_text, (psx - 45, psy - 55))

        # --- ОТЛАДКА (текст поверх экрана) ---
        if not player.on_planet_surface:
            rx = int(player.x // ROOM_WIDTH)
            ry = int(player.y // ROOM_HEIGHT)
            room_text = f"Room: {rx}, {ry}"
        else:
            room_text = "Room: Planet"

        count = 0
        if current_sector and current_sector.asteroids:
            count = sum(1 for a in current_sector.asteroids if not isinstance(a, list))

        if player.on_planet_surface:
            mode_text = "PLANET"
        elif player.is_docking:
            mode_text = "DOCKING"
        elif player.is_docked:
            mode_text = "DOCKED"
        else:
            mode_text = "SPACE"

        info_text = (
            f"{room_text} | "
            f"Mode: {mode_text} | "
            f"HP: {player.hp}/{player.max_hp} | "
            f"Pos: {int(player.x)}, {int(player.y)} | "
            f"Angle: {int(player.angle)} | "
            f"Asteroids: {count} | Bullets: {len(player.bullets)}"
        )
        text_surf = font_debug.render(info_text, True, (255, 255, 255))
        screen.blit(text_surf, (10, 10))

        # --- ИНФОРМАЦИОННОЕ СООБЩЕНИЕ: меню ремонта запрещено в режиме zoom ---
        if zoom_block_msg_time:
            elapsed = pygame.time.get_ticks() - zoom_block_msg_time
            if elapsed < 2500:
                zoom_msg_font = pygame.font.SysFont("consolas", 18, bold=True)
                zoom_msg = zoom_msg_font.render(
                    "МЕНЮ РЕМОНТА НЕДОСТУПНО В РЕЖИМЕ ZOOM (нажмите Z отдаления)",
                    True, (255, 200, 80))
                zoom_msg_rect = zoom_msg.get_rect(
                    center=(CAMERA_WIDTH // 2, 20 + zoom_msg.get_height() // 2))
                # Подложка для читаемости поверх фона.
                bg = pygame.Surface((zoom_msg_rect.width + 24, zoom_msg_rect.height + 10),
                                    pygame.SRCALPHA)
                bg.fill((0, 0, 0, 150))
                screen.blit(bg, (zoom_msg_rect.x - 12, zoom_msg_rect.y - 5))
                screen.blit(zoom_msg, zoom_msg_rect)
            else:
                zoom_block_msg_time = 0

        # # Визуализация границ комнат (для отладки)
        # if not player.on_planet_surface:
        #     for key, sector in generator.sectors.items():
        #         sx, sy = key
        #         rect = pygame.Rect(sx * ROOM_WIDTH, sy * ROOM_HEIGHT, ROOM_WIDTH, ROOM_HEIGHT)
        #         draw_rect = rect.copy()
        #         draw_rect.x -= camera.x
        #         draw_rect.y -= camera.y
        #         if draw_rect.colliderect(screen.get_rect()):
        #             color = (0, 255, 0) if sector.is_generated else (255, 0, 0)
        #             pygame.draw.rect(screen, color, draw_rect, 2)

        # --- HUD (ресурсы) ---
        hud_start_x = 10
        draw_hud(
            screen=screen,
            player=player,
            font=font_hud,
            resource_surfaces=resource_surfaces,
            start_x=hud_start_x,
            y_offset=30
        )

        # --- ПОЛОСКИ СОСТОЯНИЯ (справа внизу) ---
        bar_width = 200
        bar_height = 8
        bar_gap = 6
        bar_right_margin = 10
        bar_bottom_margin = 10
        bar_x = CAMERA_WIDTH - bar_width - bar_right_margin

        font_bar = pygame.font.SysFont('consolas', 11, bold=True)

        # Цвета: (фон, заливка, текст)
        bars = [
            ("HP", player.hp, player.max_hp, (40, 0, 0), (255, 0, 0), (255, 200, 200)),
            ("ENERGY", player.energy, player.max_energy, (0, 0, 40), (0, 150, 255), (180, 220, 255)),
            ("FUEL", player.fuel, player.max_fuel, (40, 20, 0), (180, 100, 30), (255, 200, 150)),
        ]

        for i, (label, value, max_val, bg_color, fill_color, text_color) in enumerate(bars):
            bar_y = CAMERA_HEIGHT - bar_height - bar_bottom_margin - i * (bar_height + bar_gap)

            pygame.draw.rect(screen, bg_color, (bar_x, bar_y, bar_width, bar_height))
            ratio = max(0, value / max_val) if max_val > 0 else 0
            fill_w = int(bar_width * ratio)
            if fill_w > 0:
                pygame.draw.rect(screen, fill_color, (bar_x, bar_y, fill_w, bar_height))
            pygame.draw.rect(screen, (100, 100, 100), (bar_x, bar_y, bar_width, bar_height), 1)

            label_surf = font_bar.render(f"{label} {int(value)}/{max_val}", True, text_color)
            label_rect = label_surf.get_rect(midleft=(bar_x + 4, bar_y + bar_height // 2))
            screen.blit(label_surf, label_rect)
        # --- МИНИ-КАРТА ---
        h_time = pygame.time.get_ticks() / 1000.0

        # Обновляем волну радарного сканирования (если активна)
        radar_ok = player.modules.get('radar', 0) >= 100
        if radar_scan_active and radar_ok and not paused:
            elapsed = h_time - radar_scan_start
            radar_scan_radius = min(radar_scan_max, elapsed * radar_scan_max / 2.5)
            if elapsed >= 2.5:
                radar_scan_active = False
        elif not radar_ok:
            radar_scan_active = False

        draw_minimap(screen, player, current_sector, debris_list, camera, h_time)

        # --- ЭКРАН GAME OVER ---
        if game_over_state > 0:
            # Затемнение всего экрана
            if screen_dim_alpha > 0:
                dim_surf = pygame.Surface((CAMERA_WIDTH, CAMERA_HEIGHT), pygame.SRCALPHA)
                dim_surf.fill((0, 0, 0, screen_dim_alpha))
                screen.blit(dim_surf, (0, 0))

            # Текст и рамка — только когда экран полностью затемнён
            if game_over_state == 2:
                pulse = (math.sin(h_time * 2) + 1) / 2
                text_alpha = int(180 + pulse * 75)

                font_go = pygame.font.SysFont("consolas", 52, bold=True)
                sub_font = pygame.font.SysFont("consolas", 18, bold=True)

                # Рендерим тексты, чтобы измерить размер
                text_surf = font_go.render("ИГРА ОКОНЧЕНА!", True, HUD_NEON[:3])
                sub_surf = sub_font.render("[ нажмите ESC для выхода ]", True, HUD_TEXT[:3])

                text_w = text_surf.get_width()
                text_h = text_surf.get_height()
                sub_h = sub_surf.get_height()

                # Рамка вокруг текста + подсказки
                frame_padding = 30
                frame_w = max(text_w, sub_surf.get_width()) + frame_padding * 2
                frame_h = text_h + sub_h + frame_padding * 2 + 20
                frame_x = (CAMERA_WIDTH - frame_w) // 2
                frame_y = (CAMERA_HEIGHT - frame_h) // 2

                # Полупрозрачный фон рамки
                frame_surf = pygame.Surface((frame_w, frame_h), pygame.SRCALPHA)
                frame_surf.fill((*HUD_NEON[:3], 40))

                # Помехи — только внутри рамки
                for i in range(0, frame_h, 4):
                    shift = math.sin(h_time * 3 + i * 0.3) * 2
                    line_y = i + int(shift)
                    if 0 <= line_y < frame_h:
                        pygame.draw.line(frame_surf, (*HUD_GLOW, 18),
                                         (0, line_y), (frame_w, line_y))

                # Неоновая рамка
                pygame.draw.rect(frame_surf, (*HUD_NEON[:3], 180),
                                 (0, 0, frame_w, frame_h), HUD_BORDER_WIDTH)

                screen.blit(frame_surf, (frame_x, frame_y))

                # Многослойное свечение текста
                for layer in range(5, 0, -1):
                    glow_surf = font_go.render("ИГРА ОКОНЧЕНА!", True, HUD_GLOW[:3])
                    glow_surf.set_alpha(15 + layer * 8)
                    glow_rect = glow_surf.get_rect(
                        center=(CAMERA_WIDTH // 2, frame_y + frame_padding + text_h // 2))
                    screen.blit(glow_surf, glow_rect)

                # Чёткий текст
                text_surf.set_alpha(text_alpha)
                text_rect = text_surf.get_rect(
                    center=(CAMERA_WIDTH // 2, frame_y + frame_padding + text_h // 2))
                screen.blit(text_surf, text_rect)

                # Подсказка
                sub_pulse = (math.sin(h_time * 1.5) + 1) / 2
                sub_alpha = int(80 + sub_pulse * 60)
                sub_surf.set_alpha(sub_alpha)
                sub_rect = sub_surf.get_rect(
                    center=(CAMERA_WIDTH // 2, frame_y + frame_padding + text_h + 20 + sub_h // 2))
                screen.blit(sub_surf, sub_rect)

        # --- МЕНЮ ПАУЗЫ ---
        if paused:
            dim = pygame.Surface((CAMERA_WIDTH, CAMERA_HEIGHT), pygame.SRCALPHA)
            dim.fill((0, 0, 0, 140))
            screen.blit(dim, (0, 0))

            h_time = pygame.time.get_ticks() / 1000.0

            font_pause = pygame.font.SysFont("consolas", 36, bold=True)
            title_surf = font_pause.render("ПАУЗА", True, HUD_NEON[:3])
            title_rect = title_surf.get_rect(center=(CAMERA_WIDTH // 2, CAMERA_HEIGHT // 2 - 80))
            screen.blit(title_surf, title_rect)

            btn_w, btn_h = 260, 40
            btn_x = CAMERA_WIDTH // 2 - btn_w // 2

            # Кнопка "ВЫЙТИ ИЗ ИГРЫ" — активная
            btn_y_quit = CAMERA_HEIGHT // 2 - 20
            pause_quit_rect = pygame.Rect(btn_x, btn_y_quit, btn_w, btn_h)
            draw_hologram_button(screen, "ВЫЙТИ ИЗ ИГРЫ", btn_x, btn_y_quit, btn_w, btn_h, h_time)

            # Кнопка "СОХРАНИТЬ" — активная
            btn_y_save = CAMERA_HEIGHT // 2 + 30
            pause_save_rect = pygame.Rect(btn_x, btn_y_save, btn_w, btn_h)
            draw_hologram_button(screen, "СОХРАНИТЬ", btn_x, btn_y_save, btn_w, btn_h, h_time)

        # --- ГОЛОГРАФИЧЕСКИЙ КУРСОР-ПРИЦЕЛ (поверх всего, в т.ч. в паузе) ---
        draw_hologram_cursor(screen)

        pygame.display.flip()

        clock.tick(60)

    pygame.quit()
    sys.exit()

if __name__ == "__main__":
    main()