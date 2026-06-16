from django.db import models
from django.core.validators import MinValueValidator
from .cell import Cell


class AbstractMicrobe(models.Model):
    """Абстрактный микроб"""
    TRAIT_CHOICES = []
    cell = models.ForeignKey(Cell, on_delete=models.CASCADE)
    alive = models.BooleanField(default=True)
    energy = models.FloatField(default=12.0, validators=[MinValueValidator(0.0)])
    reserve = models.FloatField(default=0.0, validators=[MinValueValidator(0.0)])
    cell_count = models.IntegerField(default=1, validators=[MinValueValidator(1)])
    speed = models.IntegerField(default=1, validators=[MinValueValidator(1)])
    birth_hour = models.IntegerField(validators=[MinValueValidator(0)])
    max_age = models.IntegerField(validators=[MinValueValidator(1)])
    death_hour = models.IntegerField(null=True, blank=True)
    death_cause = models.CharField(max_length=20, null=True, blank=True)
    run_id = models.IntegerField(default=1)

    class Meta:
        abstract = True

    def die(self, hour: int, cause: str):
        self.alive = False
        self.death_hour = hour
        self.death_cause = cause

    @property
    def can_migrate(self) -> bool:
        return True

    @property
    def is_on_land(self) -> bool:
        return self.cell is not None and self.cell.is_land


class Phytoplankton(AbstractMicrobe):
    TRAIT_CHOICES = [
        (10, 'Эукариот'),
        (11, 'Выносливость'),
        (12, 'Быстрый рост'),
        (13, 'Синергия'),
        (14, 'Аккумулятор'),
    ]
    trait = models.IntegerField(choices=TRAIT_CHOICES, default=10)
    cell = models.ForeignKey(Cell, on_delete=models.CASCADE, related_name='phyto')

    class Meta:
        verbose_name = 'Фитопланктон'
        verbose_name_plural = 'Фитопланктон'
        indexes = [
            models.Index(fields=['alive']),
            models.Index(fields=['cell']),
            models.Index(fields=['run_id']),
        ]

    def __str__(self):
        return f"Phyto(trait={self.trait}, energy={self.energy:.1f})"

    @property
    def is_phyto(self) -> bool:
        return True

    @property
    def is_zoo(self) -> bool:
        return False

    @property
    def organism_type(self) -> str:
        return 'phyto'

    def has_trait(self, tid: int) -> bool:
        return self.trait == tid


class Zooplankton(AbstractMicrobe):
    TRAIT_CHOICES = [
        (20, 'Хищник'),
        (21, 'Падальщик'),
        (22, 'Универсал'),
        (23, 'Паразит'),
        (24, 'Фильтратор'),
    ]
    trait = models.IntegerField(choices=TRAIT_CHOICES, default=20)
    parasite_target_phyto = models.ForeignKey(
        Phytoplankton, null=True, blank=True, on_delete=models.SET_NULL, related_name='parasites'
    )
    parasite_target_zoo = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.SET_NULL, related_name='parasites_zoo'
    )
    cell = models.ForeignKey(Cell, on_delete=models.CASCADE, related_name='zoo')

    class Meta:
        verbose_name = 'Зоопланктон'
        verbose_name_plural = 'Зоопланктон'
        indexes = [
            models.Index(fields=['alive']),
            models.Index(fields=['cell']),
            models.Index(fields=['run_id']),
        ]

    def __str__(self):
        return f"Zoo(trait={self.trait}, energy={self.energy:.1f})"

    @property
    def is_phyto(self) -> bool:
        return False

    @property
    def is_zoo(self) -> bool:
        return True

    @property
    def organism_type(self) -> str:
        return 'zoo'

    @property
    def is_cannibal(self) -> bool:
        return True

    def has_trait(self, tid: int) -> bool:
        return self.trait == tid