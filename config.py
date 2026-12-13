# config.py

# Размеры мира и экрана
ROOM_WIDTH = 4000
ROOM_HEIGHT = 4000
CAMERA_WIDTH = 1280
CAMERA_HEIGHT = 720

# Отдаление камеры: игровая сцена рисуется в буфер размером CAMERA*ZOOM,
# затем сжимается в окно. COSMIC_ZOOM = 1.5 → в 1.5 раза больше космоса видно.
COSMIC_ZOOM = 1.5
WORLD_WIDTH = int(CAMERA_WIDTH * COSMIC_ZOOM)
WORLD_HEIGHT = int(CAMERA_HEIGHT * COSMIC_ZOOM)

# Параметры комнаты «на поверхности планеты»
PLANET_ROOM_WIDTH = 1280
PLANET_ROOM_HEIGHT = 720

# Цвета
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)

# Физика корабля
SHIP_ACCELERATION = 0.2
SHIP_FRICTION = 0.98

# Параметры генерации (сигма для нормального распределения)
# ЭТОТ ПАРАМЕТР НУЖЕН ФАЙЛУ world/sector.py
SIGMA = 300

# Классы кораблей (размеры и мощность)
SHIP_CLASSES = {
    1: {"size": (512, 512), "power": 5.0},
    2: {"size": (256, 256), "power": 3.5},
    3: {"size": (128, 128), "power": 2.0},
    4: {"size": (64, 64), "power": 1.2},
    5: {"size": (32, 32), "power": 0.8},
}

RESOURCE_ICONS = {
    "metal": "assets/resources/res_metal_base.png",
    "precious": "assets/resources/res_metal_noble.png",
    "steel": "assets/resources/res_steel.png",
    "crystal": "assets/resources/res_crystal.png",
    "mineral": "assets/resources/res_mineral.png",
    "uranium": "assets/resources/res_uranium.png",
}
ASTEROID_TYPES = {
    "normal": ["mod01", "mod02", "mod03"],
    "resource": ["mod04", "mod05", "mod06"]
}

ASTEROID_SIZES = {
    "small": 16,
    "medium": 32,
    "large": 64,
    "extra_large": 128
}
# Стоимость ремонта
# 1 единица ресурса восстанавливает 1% целостности модуля
REPAIR_COST_PER_PERCENT = 1.0
# Тип ресурса, требуемый для ремонта корпуса (должен совпадать с ключом в player.inventory)
REPAIR_RESOURCE_TYPE = "metal"
# Настройки ремонта обломков
# Расход топлива: 5 единиц за минуту = 5/60 за секунду.
# Замедлен в 3 раза по требованию (топливо кончается слишком быстро).
FUEL_CONSUMPTION_PER_SEC = (5.0 / 60.0) / 3.0
# Расход энергии на выстрел
ENERGY_PER_SHOT = 10.0
# Регенерация энергии: 1 единица в секунду
ENERGY_REGEN_PER_SEC = 5.0

# --- КРИТИЧЕСКИЕ ПОВРЕЖДЕНИЯ (утечка топлива) ---
# Порог целостности корпуса/двигателя, ниже которого возникает утечка топлива.
FUEL_LEAK_TEMPLATE_THRESHOLD = 30
# Сколько топлива «утекает» в секунду из-за утечки
FUEL_LEAK_RATE = 3.0
# Фатальное повреждение корпуса: при целостности корпуса не выше этого порога
# корабль необратимо гибнет (топливо пусто за ~5 сек, энергии нет, HP падает).
HULL_FATAL_THRESHOLD = 0
# Скорость ухода топлива в фатальном состоянии (100 за ~5 сек)
HULL_FATAL_FUEL_RATE = 20.0
# Скорость падения HP в фатальном состоянии
HULL_FATAL_HP_RATE = 8.0
# Как часто показывать предупреждение об утечке (в секундах)
FUEL_LEAK_WARN_INTERVAL = 60.0
