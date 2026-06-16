from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator


class Cell(models.Model):
    TERRAIN_CHOICES = [
        ('water', 'Вода'),
        ('land', 'Суша'),
    ]

    x = models.IntegerField(validators=[MinValueValidator(0)])
    y = models.IntegerField(validators=[MinValueValidator(0)])
    terrain = models.CharField(max_length=10, choices=TERRAIN_CHOICES)

    # Химия
    oxygen = models.FloatField(default=15.0, validators=[MinValueValidator(0.0), MaxValueValidator(100.0)])
    co2 = models.FloatField(default=15.0, validators=[MinValueValidator(0.0), MaxValueValidator(100.0)])
    salt = models.FloatField(default=10.0, validators=[MinValueValidator(0.0), MaxValueValidator(100.0)])
    organic = models.FloatField(default=0.0, validators=[MinValueValidator(0.0), MaxValueValidator(100.0)])

    # Заглушки для будущих биохимий
    silicon = models.FloatField(default=50.0, validators=[MinValueValidator(0.0)])
    alkalinity = models.FloatField(default=0.0, validators=[MinValueValidator(0.0)])
    minerals = models.FloatField(default=0.0, validators=[MinValueValidator(0.0)])

    class Meta:
        unique_together = ('x', 'y')
        verbose_name = 'Ячейка'
        verbose_name_plural = 'Ячейки'
        ordering = ['y', 'x']

    def __str__(self):
        t = 'Вода' if self.terrain == 'water' else 'Суша'
        return f"Cell({self.x}, {self.y}) — {t}"

    @property
    def is_water(self) -> bool:
        return self.terrain == 'water'

    @property
    def is_land(self) -> bool:
        return self.terrain == 'land'

    @property
    def water_clarity(self) -> float:
        """Прозрачность воды: 0.1–1.0"""
        return max(0.1, 1.0 - self.organic / 100.0)

    def get_neighbors(self, cells_dict: dict) -> list:
        neighbors = []
        for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
            n = cells_dict.get((self.x + dx, self.y + dy))
            if n:
                neighbors.append(n)
        return neighbors

    def get_organisms_count(self) -> int:
        phyto = self.phyto.filter(alive=True).count() if hasattr(self, 'phyto') else 0
        zoo = self.zoo.filter(alive=True).count() if hasattr(self, 'zoo') else 0
        return phyto + zoo

    def is_full(self, capacity: int = 100) -> bool:
        return self.get_organisms_count() >= capacity

    def total_organisms(self) -> int:
        return self.phyto.filter(alive=True).count() + self.zoo.filter(alive=True).count()

    @property
    def phyto_score(self) -> float:
        """Оценка привлекательности клетки для фитопланктона"""
        if not self.is_water:
            return -999
        predators = self.zoo.filter(alive=True).count() if hasattr(self, 'zoo') else 0
        return self.co2 - self.organic - predators * 10