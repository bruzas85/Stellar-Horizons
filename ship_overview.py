# ship_overview.py
# Голографическое меню диагностики и ремонта корабля игрока.
#
# Открывается по клавише E (когда рядом нет объектов взаимодействия и врагов).
# Рисует процедурную схему корабля (силуэт спрайта игрока в увеличенном масштабе),
# модули с процентами целостности (повреждённые подсвечены красным),
# выносные линии к описанию и кнопку ремонта при наведении мышью.
#
# Меню закрепляется в момент открытия (anchor) справа от корабля и не дрожит.

import pygame
import math

from ui_config import HUD_NEON, HUD_GLOW, HUD_TEXT, HUD_BG_ALPHA, HUD_BORDER_WIDTH, \
    HUD_NOISE_INTENSITY, HUD_NOISE_LINE_ALPHA, HUD_GLOW_OVERLAY_ALPHA
from config import REPAIR_COST_PER_PERCENT

# Русские названия модулей (порядок = порядок отображения)
MODULE_ORDER = ["hull", "engine", "radar", "weapons", "cargo"]
MODULE_NAMES = {
    "hull": "Корпус",
    "engine": "Двигатель",
    "radar": "Радар",
    "weapons": "Вооружение",
    "cargo": "Грузовой отсек",
}

# Относительные позиции модулей на схеме корабля.
# Координаты: доля от ширины/высоты увеличенного силуэта, центр = (0, 0).
# Схема повёрнута на 90° против часовой стрелки, поэтому нос корабля смотрит ВЛЕВО:
#  - корпус — центр
#  - двигатель — в хвосте, который после поворота ушёл ВПРАВО (+x)
#  - радар — в рубке слева (-x)
#  - вооружение — верхняя кромка корабля (после поворота сверху, -y)
#  - грузовой отсек — нижняя часть корабля (+y)
MODULE_POSITIONS = {
    "hull": (0.0, 0.0),
    "engine": (0.55, 0.0),
    "radar": (-0.5, -0.3),
    "weapons": (0.0, -0.6),
    "cargo": (0.0, 0.6),
}

# Направление, куда «отлетает» выносная линия от модуля (для чертёжного вида):
#   (+1, 0) — вправо,   (0, -1) — вверх,   (0, +1) — вниз,   (-1, 0) — влево
CALL_DIRECTION = {
    "hull": (1, 0),
    "engine": (1, 0),
    "radar": (-1, 0),
    "weapons": (0, -1),
    "cargo": (0, 1),
}

# Русские названия ресурсов для таблицы ремонта
RESOURCE_NAMES = {
    "metal": "Металл",
    "precious": "Драг.мет",
    "steel": "Сталь",
    "crystal": "Кристалл",
    "mineral": "Минерал",
    "uranium": "Уран",
}

# Рецепт ремонта: для каждого модуля — какие ресурсы и сколько нужно на 100% ремонта.
# Уран, драг.металлы и сталь в ремонте не используются.
# Радар (по заданию): кристалл 5, металл 10, минерал 25.
REPAIR_RECIPES = {
    "hull": {"metal": 40},
    "engine": {"metal": 40},
    "radar": {"crystal": 5, "metal": 10, "mineral": 25},
    "weapons": {"metal": 40},
    "cargo": {"crystal": 40},
}


def recipe_for_module(mod_key, integrity):
    """Возвращает словарь {ресурс: нужное_количество} для ремонта до 100%.

    Стоимость пропорциональна недостающей целостности (недостающее / 100).
    Для обломка модули названы по-русски — переводим их на рецепты по смыслу.
    """
    key = module_recipe_key(mod_key)
    base = REPAIR_RECIPES.get(key, {"metal": 40})
    need_percent = max(0, 100 - integrity) / 100.0
    return {res: max(1, int(round(qty * need_percent))) for res, qty in base.items()}


def module_recipe_key(mod_key):
    """Приводит ключ модуля к виду REPAIR_RECIPES (русские ключи обломка — к английским)."""
    return {
        "Корпус": "hull",
        "Двигатель": "engine",
        "Броня": "weapons",
        "Вооружение": "weapons",
    }.get(mod_key, mod_key)


def recipe_available(recipe, inventory):
    """True, если по каждому ресурсу рецепта в запасе достаточно."""
    for res, qty in recipe.items():
        if inventory.get(res, 0) < qty:
            return False
    return True

# Палитра: (цвет здорового, цвет повреждённого, цвет текста)
HEALTHY_COLOR = (0, 255, 200)   # циан
DAMAGED_COLOR = (150, 45, 45)   # тусклый красный (повреждённые модули — потусклее)
HOVER_COLOR = (255, 220, 80)    # жёлтый при наведении
# Яркий красный — для подсвеченного курсором повреждённого модуля на схеме
HOVER_DAMAGED_COLOR = (255, 45, 45)

# --- КОНФИГУРАЦИЯ СХЕМЫ ОБЛОМКА (корабль из наброска, нос вправо) ---
# Модули StaticShip после сканирования имеют русские ключи:
#   {"Броня", "Корпус", "Двигатель", "Вооружение"}
# Трёх владельцев модулей: порядок, позиции и направления берутся по этим ключам.
WRECK_MODULE_ORDER = ["Броня", "Корпус", "Двигатель", "Вооружение"]
WRECK_MODULE_NAMES = {
    "Броня": "Броня",
    "Корпус": "Корпус",
    "Двигатель": "Двигатель",
    "Вооружение": "Вооружение",
    "Радар": "Радар",
    "Грузовой отсек": "Грузовой отсек",
}
# Позиции и направления выносок для обломка (нос наброска смотрит вправо).
WRECK_MODULE_POSITIONS = {
    "Корпус": (0.0, 0.0),
    "Двигатель": (0.55, 0.0),
    "Броня": (-0.5, -0.3),
    "Вооружение": (0.0, -0.6),
}
WRECK_CALL_DIRECTION = {
    "Корпус": (1, 0),
    "Двигатель": (1, 0),
    "Броня": (-1, 0),
    "Вооружение": (0, 1),
}


class ShipOverviewMenu:
    def __init__(self):
        # Состояние меню
        self.is_open = False
        self.player = None
        self.anchor = (0, 0)          # левый верх схемы (экранные координаты)
        self.ship_center = (0, 0)     # центр схемы на экране
        self.ship_rect = pygame.Rect(0, 0, 0, 0)

        # Параметры схемы
        self.ship_w = 280             # ширина схемы (увеличенный масштаб)
        self.ship_h = 260             # высота схемы
        self.contour_surface = None   # кешированный неоновый силуэт корабля

        # Интерактив
        self.buttons = {}             # {module_key: pygame.Rect} — зоны клика по модулям
        self.module_centers = {}      # {module_key: (px, py)} — центры модулей на схеме
        self.hover_module = None      # модуль под курсором
        self.selected_module = None   # модуль, выбранный первым кликом (дрон вылетает по второму клику)

        # Анимация
        self.time_offset = 0.0

        # --- ВЛАДЕЛЬЦЫ И КОНФИГУРАЦИЯ МОДУЛЕЙ ---
        # owner — объект, у которого есть .modules (игрок или обломок StaticShip).
        # resource_owner — объект с .inventory и .remove_resource (обычно игрок).
        # Значения по умолчанию — конфиг игрока.
        self.owner = None
        self.resource_owner = None
        self.module_order = MODULE_ORDER
        self.module_names = MODULE_NAMES
        self.module_positions = MODULE_POSITIONS
        self.call_direction = CALL_DIRECTION
        self.is_wreck_mode = False
        # Колбэк, вызываемый после успешного ремонта модуля (для запуска дрона-ремонтника).
        # main.py подключает сюда вызов создания RepairDrone.
        self.on_repaired = None

    # ----------------------------------------------------------------
    #  Получение неонового «солуэта» корабля из спрайта игрока
    # ----------------------------------------------------------------
    def _build_contour(self, ship_sprite, w, h):
        """Создаёт голографический (неоновый) контур корабля из его спрайта.

        Схема повёрнута на 90° против часовой стрелки (нос корабля смотрит влево):
        спрайт сначала масштабируется и поворачивается, затем обводится контуром.
        """
        if ship_sprite is None:
            surf = pygame.Surface((w, h), pygame.SRCALPHA)
            # Если спрайта нет — рисуем схематичный корабль (процедурный)
            self._draw_schematic_ship(surf, w, h)
            return surf

        # Масштабируем спрайт под размер схемы
        try:
            scaled = pygame.transform.smoothscale(ship_sprite, (w, h))
        except ValueError:
            scaled = ship_sprite

        # Поворот на 90° против часовой стрелки — нос корабля смотрит влево
        scaled = pygame.transform.rotate(scaled, 90)

        # Маска для выделения контура
        try:
            mask = pygame.mask.from_surface(scaled)
        except Exception:
            surf = pygame.Surface(scaled.get_size(), pygame.SRCALPHA)
            self._draw_schematic_ship(surf, *scaled.get_size())
            return surf

        surf = pygame.Surface(scaled.get_size(), pygame.SRCALPHA)

        # Рисуем неоновый контур: для каждой точки маски, у которой сосед — пустота
        outline_color = (*HUD_NEON, 220)
        inner_color = (*HUD_NEON, 40)
        sw, sh = scaled.get_size()
        for x in range(sw):
            for y in range(sh):
                if not mask.get_at((x, y)):
                    continue
                # Проверяем соседей
                is_edge = (
                    x == 0 or y == 0 or x == sw - 1 or y == sh - 1 or
                    not mask.get_at((max(0, x - 1), y)) or
                    not mask.get_at((min(sw - 1, x + 1), y)) or
                    not mask.get_at((x, max(0, y - 1))) or
                    not mask.get_at((x, min(sh - 1, y + 1)))
                )
                if is_edge:
                    surf.set_at((x, y), outline_color)
                else:
                    surf.set_at((x, y), inner_color)
        return surf

    def _draw_schematic_ship(self, surf, w, h):
        """Процедурный схематичный корабль, если спрайт недоступен."""
        cx, cy = w // 2, h // 2
        line = (*HUD_NEON, 220)
        # Простой корабль: нос (треугольник) + корпус + хвост
        nose = (cx, cy - h // 2 + 10)
        left = (cx - w // 2 + 16, cy + h // 2 - 20)
        right = (cx + w // 2 - 16, cy + h // 2 - 20)
        tail = (cx, cy + h // 2 - 6)
        pygame.draw.line(surf, line, nose, left, 2)
        pygame.draw.line(surf, line, nose, right, 2)
        pygame.draw.line(surf, line, left, tail, 2)
        pygame.draw.line(surf, line, right, tail, 2)

    def open(self, player, ship_screen_pos):
        """Открывает меню. ship_screen_pos — позиция корабля на экране."""
        self.player = player
        self.owner = player
        self.resource_owner = player
        self.is_wreck_mode = False
        self.is_open = True
        self.menu_title = "ДИАГНОСТИКА КОРАБЛЯ"

        # Конфиг игрока
        self.module_order = MODULE_ORDER
        self.module_names = MODULE_NAMES
        self.module_positions = MODULE_POSITIONS
        self.call_direction = CALL_DIRECTION

        # Закрепляем меню справа от корабля (схема сдвинута на 15 px левее)
        ship_x, ship_y = ship_screen_pos
        self.ship_center = (ship_x, ship_y)
        self.ship_rect = pygame.Rect(0, 0, self.ship_w, self.ship_h)
        self.ship_rect.center = (ship_x + 317, ship_y - 40)
        self.anchor = (self.ship_rect.x, self.ship_rect.y)

        # Кешируем контур (спрайт корабля игрока)
        sprite = player.original_image if player else None
        self.contour_surface = self._build_contour(sprite, self.ship_w, self.ship_h)
        cw, ch = self.contour_surface.get_size()
        self.ship_rect = pygame.Rect(0, 0, cw, ch)
        self.ship_rect.center = (ship_x + 317, ship_y - 40)
        self.anchor = (self.ship_rect.x, self.ship_rect.y)

        self._rebuild_buttons()
        self._select_first_damaged()

    def _select_first_damaged(self):
        """Выбирает первый повреждённый модуль, чтобы панель ресурсов была видна сразу."""
        if self.owner is None:
            return
        self.hover_module = None
        self.selected_module = None
        for mod_key in self.module_order:
            if self.owner.modules.get(mod_key, 0) < 100:
                self.selected_module = mod_key
                self.hover_module = mod_key
                break

    def open_wreck(self, wreck_sprite, owner, resource_owner, ship_screen_pos, title="ДИАГНОСТИКА ОБЛОМКА"):
        """
        Открывает схему обломка корабля.
        wreck_sprite — спрайт (неповреждённого) осколка для контура схемы;
        owner — объект StaticShip (у него .modules);
        resource_owner — объект с .inventory и .remove_resource (игрок).
        """
        self.owner = owner
        self.resource_owner = resource_owner
        self.is_wreck_mode = True
        self.is_open = True
        self.menu_title = title

        # Конфиг модулей обломка
        self.module_order = WRECK_MODULE_ORDER
        self.module_names = WRECK_MODULE_NAMES
        self.module_positions = WRECK_MODULE_POSITIONS
        self.call_direction = WRECK_CALL_DIRECTION

        ship_x, ship_y = ship_screen_pos
        self.ship_center = (ship_x, ship_y)
        self.ship_rect = pygame.Rect(0, 0, self.ship_w, self.ship_h)
        self.ship_rect.center = (ship_x + 317, ship_y - 40)
        self.anchor = (self.ship_rect.x, self.ship_rect.y)

        # Контур схемы обломка — из предоставленного спрайта
        self.contour_surface = self._build_contour(wreck_sprite, self.ship_w, self.ship_h)
        cw, ch = self.contour_surface.get_size()
        self.ship_rect = pygame.Rect(0, 0, cw, ch)
        self.ship_rect.center = (ship_x + 317, ship_y - 40)
        self.anchor = (self.ship_rect.x, self.ship_rect.y)

        self._rebuild_buttons()
        self._select_first_damaged()

    def _rebuild_buttons(self):
        """Пересчитывает кликабельные зоны модулей на схеме."""
        self.buttons.clear()
        self.module_centers.clear()
        rect = self.ship_rect
        for mod_key in self.module_order:
            rx, ry = self.module_positions.get(mod_key, (0.0, 0.0))
            # Центр модуля в экранных координатах схемы
            px = rect.centerx + int(rx * (rect.width / 2))
            py = rect.centery + int(ry * (rect.height / 2))

            # Зона клика (небольшая область, чтобы было легко навести)
            area = pygame.Rect(0, 0, 34, 34)
            area.center = (px, py)
            self.buttons[mod_key] = area
            # Центр храним отдельно (pygame.Rect не принимает произвольные атрибуты)
            self.module_centers[mod_key] = (px, py)

        self.hover_module = None

    def close(self):
        self.is_open = False
        self.owner = None
        self.resource_owner = None
        self.player = None
        self.hover_module = None

    # ----------------------------------------------------------------
    #  Обработка ввода
    # ----------------------------------------------------------------
    def update_hover(self, mouse_pos):
        """Обновляет подсвеченный модуль и кнопку ремонта по позиции курсора.

        Подсветка модуля на схеме срабатывает и при наведении на его фигуру,
        и при наведении на кнопку с его названием в правой колонке.
        """
        if not self.is_open:
            return

        self.hover_module = None

        # Наведение на фигуру модуля на схеме
        for mod_key, area in self.buttons.items():
            if area.collidepoint(mouse_pos):
                self.hover_module = mod_key
                break

        # Наведение на кнопку с названием модуля в правой колонке —
        # подсвечивает соответствующий модуль на схеме
        if self.hover_module is None:
            for mod_key, btn_rect, _ in getattr(self, "repair_buttons", []):
                if btn_rect.collidepoint(mouse_pos):
                    self.hover_module = mod_key
                    break

    def handle_click(self, mouse_pos):
        """
        Обрабатывает клик. Возвращает True, если клик «съеден» меню,
        False — если клик мимо (можно закрыть).
        """
        if not self.is_open or self.owner is None:
            return False

        # Клик по кнопке в правой колонке ремонта — только выделение модуля.
        # Дрон-ремонтник запускается отдельной кнопкой «РЕМОНТИРОВАТЬ».
        for mod_key, btn_rect, _ in getattr(self, "repair_buttons", []):
            if btn_rect.collidepoint(mouse_pos):
                self.selected_module = mod_key
                self.hover_module = mod_key
                return True

        # Клик по кнопке "РЕМОНТИРОВАТЬ" под панелью ресурсов (если она видна)
        if getattr(self, "repair_panel_btn_rect", None) and self.repair_panel_btn_rect.collidepoint(mouse_pos):
            mod_key = self.hover_module
            if mod_key:
                self.selected_module = None
                self._do_repair(mod_key)
            return True

        # Клик по модулю — фиксируем как hover (для показа кнопки ремонта)
        hit_module = None
        for mod_key, area in self.buttons.items():
            if area.collidepoint(mouse_pos):
                hit_module = mod_key
                break

        if hit_module:
            self.hover_module = hit_module
            return True

        # Клик где-то по схеме или колонке ремонта — остаёмся открытыми
        if self.ship_rect.collidepoint(mouse_pos):
            return True
        if getattr(self, "repair_column_rect", None) and self.repair_column_rect.collidepoint(mouse_pos):
            return True

        return False

    def _do_repair(self, module_key):
        """Ремонтирует модуль за ресурсы (1 ресурс = 1% целостности).

        owner.modules — модули (игрок или обломок);
        resource_owner — владелец ресурсов (.inventory и .remove_resource).
        """
        owner = self.owner
        resource_owner = self.resource_owner

        if not module_key or module_key not in owner.modules:
            return

        current = owner.modules[module_key]
        if current >= 100:
            return

        # Рецепт ремонта: список (ресурс, нужно) для текущего уровня целостности
        recipe = recipe_for_module(module_key, current)

        # Проверяем, что всех ресурсов достаточно
        if not recipe_available(recipe, resource_owner.inventory):
            return  # не хватает какого-то ресурса

        # Списываем все ресурсы рецепта
        for res_name, qty in recipe.items():
            resource_owner.remove_resource(res_name, qty)
        # Модуль восстанавливается на недостающий процент
        repaired = 100 - current

        # Если подключён колбэк on_repaired (main.py) — ремонт выполняет дрон-ремонтник
        # со временем (искры-сварка). Мгновенно модуль не меняем, чтобы дрон корректно
        # повышал целостность на протяжении полёта. Это работает и для обломка, и для игрока.
        if self.on_repaired is not None:
            try:
                self.on_repaired(module_key, repaired)
            except Exception as e:
                print(f"[ERROR] Ошибка запуска дрона-ремонтника: {e}")
            return

        # Запасной вариант (без дрона): мгновенный ремонт
        owner.modules[module_key] = min(100, owner.modules[module_key] + repaired)
        if hasattr(owner, 'is_scanned') and module_key == "hull":
            owner.is_scanned = True  # пересчитает модули/спрайт
        else:
            updater = getattr(owner, '_update_sprite_by_hull', None)
            if updater:
                try:
                    updater()
                except Exception:
                    pass

        print(
            f"[SHIP] Отремонтирован модуль '{self.module_names.get(module_key, module_key)}' "
            f"+{repaired}% → {owner.modules[module_key]}%"
        )

    # ----------------------------------------------------------------
    #  Отрисовка
    # ----------------------------------------------------------------
    def _draw_ship_contour(self, surface):
        """Рисует силуэт корабля с цветом по состоянию корпуса.

        - корпус повреждён (не выбран): силуэт тускло-красный, фон еле красноватый;
        - на кнопку «корпус» наведены/нажали (selected/hover): ярко-красный, фон без изменений;
        - корпус цел: обычный неоновый силуэт.
        """
        hull_key = "hull"
        wreck_hull_keys = ("Корпус",)
        # Ключ корпуса для текущего владельца (для обломка — русский «Корпус»)
        if hull_key not in self.owner.modules:
            for k in wreck_hull_keys:
                if k in self.owner.modules:
                    hull_key = k
                    break

        hull_integrity = self.owner.modules.get(hull_key, 100)
        hull_damaged = hull_integrity < 100
        hull_selected = (self.selected_module in (hull_key, "hull", "Корпус") or
                         self.hover_module in (hull_key, "hull", "Корпус"))

        # Решаем, нужен ли красный силуэт
        if not hull_damaged or self.contour_surface is None:
            surface.blit(self.contour_surface, (self.ship_rect.x, self.ship_rect.y))
            return

        cw, ch = self.contour_surface.get_size()
        tinted = pygame.Surface((cw, ch), pygame.SRCALPHA)

        if hull_selected:
            # Ярко-красный силуэт, фон без изменений (прозрачный)
            outline = (255, 60, 60, 230)
            inner = (255, 40, 40, 90)
            inner_bg = (255, 30, 30, 6)      # фон меняется слабо, почти незаметно
        else:
            # Тускло-красный силуэт + еле красноватый фон
            outline = (160, 80, 80, 200)
            inner = (120, 60, 60, 60)
            inner_bg = (140, 40, 40, 14)     # лёгкая красноватая заливка фона

        # Проходим по пикселям контура: обводка, внутренность, фон перекрашиваем.
        sw, sh = cw, ch
        for x in range(sw):
            for y in range(sh):
                r, g, b, a = self.contour_surface.get_at((x, y))
                if a == 0:
                    continue
                # Пиксель фона (заливка) — еле красноватый; контур обводки — тусклый/яркий.
                if r > 120 and g > 120 and b > 130 and a < 120:
                    tinted.set_at((x, y), (inner_bg[0], inner_bg[1], inner_bg[2], a))
                else:
                    col = outline if a > 150 else inner
                    tinted.set_at((x, y), (col[0], col[1], col[2], a))

        surface.blit(tinted, (self.ship_rect.x, self.ship_rect.y))

    def draw(self, surface, mouse_pos=None):
        if not self.is_open:
            return

        self.time_offset = pygame.time.get_ticks() / 1000.0
        if mouse_pos is not None:
            self.update_hover(mouse_pos)

        # Фоновая подложка-голограмма
        self._draw_glow_backdrop(surface)

        # Схема корабля (контур) — цвет зависит от состояния корпуса:
        #  - корпус повреждён: силуэт тускло-красный, фон еле красноватый;
        #  - нажата кнопка «корпус» (selected/hover): ярко-красный, фон без изменений;
        #  - иначе — обычный неоновый (зелёно-циановый).
        self._draw_ship_contour(surface)

        # Модули с выносками (название + процент)
        for mod_key in self.module_order:
            self._draw_module(surface, mod_key)

        # Колонка кнопок ремонта справа от схемы
        self._draw_repair_buttons_column(surface)

        # Кнопка ремонта (если есть hover и выноска вправо) — показывается под модулем
        # Показываем и по hover-модулю, и по выбранному (selected) модулю,
        # чтобы панель ресурсов была видна и при наведении, и сразу после открытия.
        if self.hover_module is None and self.selected_module is not None:
            self.hover_module = self.selected_module
        active_module = self.hover_module

        # Таблица ресурсов справа от кнопки модуля — видна при наведении ИЛИ выборе
        if active_module:
            self._draw_resources_panel(surface)

    def _draw_module(self, surface, mod_key):
        area = self.buttons.get(mod_key)
        if area is None:
            return
        px, py = self.module_centers[mod_key]
        integrity = self.owner.modules.get(mod_key, 0)
        damaged = integrity < 100

        # Цвет маркера и линии модуля.
        # Повреждённые модули в покое — тускло-красные (DAMAGED_COLOR).
        # При наведении на модуль/его кнопку, а ТАКЖЕ при клике по кнопке модуля
        # (selected_module) модуль становится ЯРКО-КРАСНЫМ,
        # чтобы было понятно, какой именно модуль ремонтируем.
        if mod_key == self.hover_module or mod_key == self.selected_module:
            color = HOVER_DAMAGED_COLOR if damaged else HOVER_COLOR
        else:
            color = DAMAGED_COLOR if damaged else HEALTHY_COLOR

        # --- Фигура модуля (по типу модуля) ---
        # При наведении (hover) фигура подсвечивается ярче и крупнее.
        self._draw_module_shape(surface, mod_key, px, py, color,
                                highlighted=(mod_key == self.hover_module))

    def _draw_module_shape(self, surface, mod_key, px, py, color, highlighted=False):
        """Рисует модуль характерной фигурой (не точкой)."""
        # При наведении фигура рисуется крупнее и ярче.
        flash = 1.35 if highlighted else 1.0
        if mod_key == "hull":
            # Корпус — ромб по центру
            r = int(12 * flash)
            pts = [(px, py - r), (px + r, py), (px, py + r), (px - r, py)]
            pygame.draw.polygon(surface, (*color, 220), pts, 0)
            pygame.draw.polygon(surface, color, pts, 1)
        elif mod_key == "engine":
            # Двигатель — треугольник (сопло) с хвостом вправо
            r = int(10 * flash)
            pts = [(px - r, py - int(8 * flash)), (px - r, py + int(8 * flash)),
                   (px + int(12 * flash), py)]
            pygame.draw.polygon(surface, (*color, 220), pts, 0)
            pygame.draw.polygon(surface, color, pts, 1)
        elif mod_key == "radar":
            # Радар — круг с двумя дугами-«тарелками»
            r = int(9 * flash)
            pygame.draw.circle(surface, (*color, 220), (px, py), r)
            pygame.draw.circle(surface, color, (px, py), r, 1)
            rr = int(13 * flash)
            pygame.draw.arc(surface, color, (px - rr, py - rr, rr * 2, rr * 2), 1.0, 2.5, 2)
            pygame.draw.arc(surface, color, (px - rr, py - rr, rr * 2, rr * 2), 3.9, 5.4, 2)
        elif mod_key == "weapons":
            # Вооружение — две пушки (линии с прицельными точками)
            r = int(6 * flash)
            for sx in (-r, r):
                pygame.draw.line(surface, (*color, 220),
                                 (px + sx - int(6 * flash), py - int(8 * flash)),
                                 (px + sx + int(6 * flash), py - int(8 * flash)),
                                 max(2, int(3 * flash)))
                pygame.draw.circle(surface, color, (px + sx, py - int(8 * flash)), 2)
            pygame.draw.rect(surface, color,
                             (px - int(10 * flash), py - int(2 * flash),
                              int(20 * flash), int(4 * flash)), 1)
        elif mod_key == "cargo":
            # Грузовой отсек — коробка / контейнер
            rect = pygame.Rect(px - int(10 * flash), py - int(8 * flash),
                               int(20 * flash), int(16 * flash))
            pygame.draw.rect(surface, (*color, 220), rect)
            pygame.draw.rect(surface, color, rect, 1)
            pygame.draw.line(surface, color, (px - int(10 * flash), py), (px + int(10 * flash), py), 1)
            pygame.draw.line(surface, color, (px, py - int(8 * flash)), (px, py + int(8 * flash)), 1)

    def _draw_repair_buttons_column(self, surface):
        """Колонка кнопок с названиями модулей справа от схемы (в 10 px).

        Для каждого модуля рисуется кнопка-модуль. При наведении на кнопку
        соответствующий модуль на схеме подсвечивается (задаётся через self.hover_module).
        Повреждённые модули помечены красным и кликабельны для ремонта; исправные
        отображаются зелёным/цианом и просто показывают состояние.
        """
        # --- Кнопки с названиями модулей — справа от схемы, в 5 пикселях ---
        col_x = self.ship_rect.right + 5
        col_y = self.ship_rect.top

        font = pygame.font.SysFont("consolas", 14, bold=True)

        self.repair_buttons = []

        # Заголовок колонки
        head = font.render("МОДУЛИ", True, HUD_NEON)
        surface.blit(head, (col_x, col_y - 22))

        y = col_y
        btn_w, btn_h = 190, 30
        for mod_key in self.module_order:
            integrity = self.owner.modules.get(mod_key, 0)
            damaged = integrity < 100

            # Рецепт ремонта этого модуля (для проверки достаточности ресурсов
            # и окраса кнопки: ресурсов хватает — кнопку можно нажать).
            recipe = recipe_for_module(mod_key, integrity)
            can_afford = recipe_available(recipe, self.resource_owner.inventory)

            btn_rect = pygame.Rect(col_x, y, btn_w, btn_h)

            # Текст кнопки: "Корпус — 45%"
            mod_label = self.module_names.get(mod_key, mod_key)
            label = f"{mod_label} — {int(integrity)}%"

            # Кнопка голографическая:
            #  - повреждённый модуль — кнопка красноватая (рамка/подсветка кнопки),
            #    текст обычный, без изменения цвета;
            #  - исправный модуль — кнопка цианово-голографическая.
            # При наведении на кнопку (hover_module) она ярко подсвечивается;
            # выбранная первым кликом (selected_module) подсвечивается белым/светлым,
            # чтобы было видно, какой модуль сейчас выбран для повторного нажатия.
            hovered = (mod_key == self.hover_module)
            selected = (mod_key == self.selected_module)
            if damaged:
                btn_tint = (255, 60, 60)      # красноватая кнопка
            else:
                btn_tint = HUD_NEON           # обычная циановая
            if selected:
                btn_tint = (255, 255, 255)    # белая кнопка-выделение
            elif hovered:
                btn_tint = (255, 230, 90)     # жёлтая кнопка при наведении

            btn_surf = pygame.Surface((btn_w, btn_h), pygame.SRCALPHA)
            btn_surf.fill((80, 80, 80, 70) if selected else
                          ((60, 60, 60, 60) if hovered else
                           ((255, 60, 60, 40) if damaged else (*HUD_NEON[:3], HUD_BG_ALPHA))))
            pygame.draw.rect(btn_surf, btn_tint, (0, 0, btn_w, btn_h),
                             HUD_BORDER_WIDTH + (1 if (hovered or selected) else 0))

            # Лёгкая красноватая заливка для повреждённых кнопок
            if damaged and not hovered and not selected:
                fill_overlay = pygame.Surface((btn_w, btn_h), pygame.SRCALPHA)
                fill_overlay.fill((255, 40, 40, 45))
                btn_surf.blit(fill_overlay, (0, 0))

            # Помехи
            for i in range(0, btn_h, 6):
                shift = math.sin(self.time_offset * 2 + i * 0.5) * HUD_NOISE_INTENSITY
                line_y = i + int(shift)
                if 0 <= line_y < btn_h:
                    pygame.draw.line(btn_surf, (*HUD_GLOW, HUD_NOISE_LINE_ALPHA),
                                     (0, line_y), (btn_w, line_y))
            # Свечение
            glow_surf = btn_surf.copy()
            overlay = pygame.Surface((btn_w, btn_h), pygame.SRCALPHA)
            glow_alpha = int(HUD_GLOW_OVERLAY_ALPHA * (1.3 if hovered else 0.6))
            overlay.fill((*HUD_GLOW, glow_alpha))
            glow_surf.blit(overlay, (0, 0), special_flags=pygame.BLEND_ADD)
            surface.blit(glow_surf, (col_x, y))

            # Текст — обычный, белый (без цветовых изменений), как в стандартных кнопках
            text_color = HUD_TEXT
            text_surf = font.render(label, True, text_color)
            text_rect = text_surf.get_rect(center=(btn_w // 2, btn_h // 2))
            btn_surf.blit(text_surf, text_rect)
            surface.blit(btn_surf, (col_x, y))

            # Храним все модули (для подсветки при наведении и кликов ремонта)
            self.repair_buttons.append((mod_key, btn_rect, recipe))
            y += btn_h + 8

        # Сохраняем прямоугольник колонки для кликов
        if self.repair_buttons:
            self.repair_column_rect = pygame.Rect(
                col_x, col_y, btn_w, y - col_y
            )

    def _draw_resources_panel(self, surface):
        """Рисует таблицу необходимых ресурсов справа от кнопки наведённого модуля."""
        mod_key = self.hover_module
        if not mod_key or mod_key not in self.owner.modules:
            return
        integrity = self.owner.modules[mod_key]
        # Рецепт ремонта модуля с пересчётом по недостающей целостности
        recipe = recipe_for_module(mod_key, integrity)
        can_afford = recipe_available(recipe, self.resource_owner.inventory)

        # Расположение таблицы: справа от кнопки модуля (за колонкой кнопок),
        # но не выходя за пределы экрана (панель должна быть видна).
        btn_col_right = self.ship_rect.right + 5 + 190  # правый край колонки кнопок
        panel_x = btn_col_right + 14
        panel_y = self.ship_rect.top

        # Заголовок панели: название модуля
        font_head = pygame.font.SysFont("consolas", 14, bold=True)
        title = self.module_names.get(mod_key, mod_key)
        title_surf = font_head.render(f"РЕМОНТ: {title}", True, (255, 120, 120))

        font = pygame.font.SysFont("consolas", 13, bold=True)

        # Строки: по одному ресурсу рецепта «есть / нужно»
        rows = []
        for res_name, need in recipe.items():
            res_label = RESOURCE_NAMES.get(res_name, res_name)
            have = self.resource_owner.inventory.get(res_name, 0)
            rows.append((f"{res_label}: {have} / {need}", have >= need))

        # Статус: хватает всех ресурсов или нет
        status = "ДОСТАТОЧНО" if can_afford else "НЕ ХВАТАЕТ"
        status_color = (120, 255, 120) if can_afford else (255, 120, 120)
        status_surf = font.render(status, True, status_color)

        # Ширина панели под самый широкий элемент, но не уже удобного минимума
        row_surfs = [font.render(text, True, (255, 255, 255)) for text, _ in rows]
        pad = 14
        panel_w = max(210,
                      title_surf.get_width() + 2 * pad,
                      status_surf.get_width() + 2 * pad,
                      *[s.get_width() + 2 * pad for s in row_surfs])
        line_h = 22
        n_rows = max(1, len(rows))

        # Кнопка ремонта появляется под панелью, если ресурсов достаточно.
        # Кнопка шире и выше, но не выходит за края рамки (отступ = pad).
        btn_h = 40 if can_afford else 0
        btn_w = panel_w - 2 * pad
        bottom_pad = 22 if can_afford else 10
        panel_h = 14 + line_h * (n_rows + 1) + (btn_h + bottom_pad if can_afford else bottom_pad)

        # Не выходим за правый край экрана
        screen_w = surface.get_width()
        if panel_x + panel_w > screen_w - 8:
            panel_x = max(8, screen_w - panel_w - 8)

        panel = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
        panel.fill((20, 8, 8, 210))
        pygame.draw.rect(panel, (255, 90, 90), (0, 0, panel_w, panel_h), 2)

        panel.blit(title_surf, (pad, 8))
        y = 8 + line_h
        for text, enough in rows:
            color = (255, 255, 255) if enough else (255, 150, 150)
            s = font.render(text, True, color)
            panel.blit(s, (pad, y))
            y += line_h
        panel.blit(status_surf, (pad, y))
        y += line_h

        # Кнопка "РЕМОНТИРОВАТЬ" под панелью (если достаточно ресурсов)
        self.repair_panel_btn_rect = None
        if can_afford:
            btn_x = (panel_w - btn_w) // 2
            btn_y = y + 6
            self.repair_panel_btn_rect = pygame.Rect(panel_x + btn_x, panel_y + btn_y, btn_w, btn_h)

            btn_surf = pygame.Surface((btn_w, btn_h), pygame.SRCALPHA)
            btn_surf.fill((*HUD_NEON[:3], HUD_BG_ALPHA))
            pygame.draw.rect(btn_surf, HUD_NEON, (0, 0, btn_w, btn_h), HUD_BORDER_WIDTH)
            btn_font = pygame.font.SysFont("consolas", 13, bold=True)
            btn_label = btn_font.render("РЕМОНТИРОВАТЬ", True, HUD_TEXT)
            btn_label_rect = btn_label.get_rect(center=(btn_w // 2, btn_h // 2))
            btn_surf.blit(btn_label, btn_label_rect)
            panel.blit(btn_surf, (btn_x, btn_y))

        surface.blit(panel, (panel_x, panel_y))

    def _draw_glow_backdrop(self, surface):
        """Рисует полупрозрачную светящуюся подложку вокруг схемы."""
        r = self.ship_rect
        pad = 26
        bg_rect = pygame.Rect(r.x - pad, r.y - pad,
                              r.width + pad * 2, r.height + pad * 2)

        bg = pygame.Surface((bg_rect.width, bg_rect.height), pygame.SRCALPHA)
        bg.fill((*HUD_NEON[:3], 26))

        # Неоновая рамка
        pygame.draw.rect(bg, (*HUD_NEON, 130), (0, 0, bg_rect.width, bg_rect.height), HUD_BORDER_WIDTH)

        # Помехи (линии)
        for i in range(0, bg_rect.height, 8):
            shift = math.sin(self.time_offset * 2 + i * 0.4) * 2
            line_y = i + int(shift)
            if 0 <= line_y < bg_rect.height:
                pygame.draw.line(bg, (*HUD_GLOW, 16), (0, line_y), (bg_rect.width, line_y))

        surface.blit(bg, (bg_rect.x, bg_rect.y))

        # Заголовок
        font = pygame.font.SysFont("consolas", 16, bold=True)
        title = getattr(self, "menu_title", "ДИАГНОСТИКА КОРАБЛЯ")
        title_surf = font.render(title, True, HUD_NEON)
        surface.blit(title_surf, (bg_rect.x + 8, bg_rect.y - 20))