import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from core.models import Cell, Phytoplankton, Zooplankton


class TestCell:
    """Тесты модели Cell"""

    # Создание

    def test_create_water_cell(self, db):
        cell = Cell.objects.create(x=0, y=0, terrain='water')
        assert cell.terrain == 'water'
        assert cell.oxygen == 10.0
        assert cell.co2 == 10.0
        assert cell.salt == 10.0
        assert cell.organic == 0.0
        assert str(cell) == "Cell(0, 0) — Вода"

    def test_create_land_cell(self, db):
        cell = Cell.objects.create(x=10, y=5, terrain='land')
        assert cell.terrain == 'land'
        assert cell.oxygen == 10.0

    def test_default_values(self, db):
        cell = Cell.objects.create(x=0, y=0, terrain='water')
        assert cell.silicon == 50.0
        assert cell.alkalinity == 0.0
        assert cell.minerals == 0.0

    # Валидация

    def test_unique_coordinates(self, db):
        Cell.objects.create(x=0, y=0, terrain='water')
        with pytest.raises(IntegrityError):
            Cell.objects.create(x=0, y=0, terrain='land')

    @pytest.mark.parametrize('terrain', ['water', 'land'])
    def test_valid_terrain(self, db, terrain):
        cell = Cell.objects.create(x=0, y=0, terrain=terrain)
        cell.full_clean()

    def test_invalid_terrain(self, db):
        cell = Cell(x=0, y=0, terrain='air')
        with pytest.raises(ValidationError):
            cell.full_clean()

    def test_negative_coordinates(self, db):
        cell = Cell(x=-1, y=0, terrain='water')
        with pytest.raises(ValidationError):
            cell.full_clean()

    def test_oxygen_range(self, db):
        cell = Cell(x=0, y=0, terrain='water', oxygen=150)
        with pytest.raises(ValidationError):
            cell.full_clean()

        cell.oxygen = -5
        with pytest.raises(ValidationError):
            cell.full_clean()

    # Свойства

    def test_is_water(self, db):
        water = Cell.objects.create(x=0, y=0, terrain='water')
        land = Cell.objects.create(x=1, y=0, terrain='land')
        assert water.is_water is True
        assert water.is_land is False
        assert land.is_water is False
        assert land.is_land is True

    # Прозрачность

    def test_water_clarity_clear(self, db):
        cell = Cell.objects.create(x=0, y=0, terrain='water', organic=0)
        assert cell.water_clarity == 1.0

    def test_water_clarity_murky(self, db):
        cell = Cell.objects.create(x=0, y=0, terrain='water', organic=50)
        assert cell.water_clarity == 0.5

    def test_water_clarity_opaque(self, db):
        cell = Cell.objects.create(x=0, y=0, terrain='water', organic=100)
        assert cell.water_clarity == 0.1  # минимум

    def test_water_clarity_minimum(self, db):
        cell = Cell.objects.create(x=0, y=0, terrain='water', organic=200)
        assert cell.water_clarity == 0.1

    # phyto_score

    def test_phyto_score_clean_water(self, db):
        cell = Cell.objects.create(x=0, y=0, terrain='water', co2=80, organic=0)
        assert cell.phyto_score == 80.0  # только co2

    def test_phyto_score_murky_water(self, db):
        cell = Cell.objects.create(x=0, y=0, terrain='water', co2=80, organic=50)
        assert cell.phyto_score == 80.0 - 50 * 0.3  # co2 - organic*0.3

    def test_phyto_score_with_predators(self, db):
        cell = Cell.objects.create(x=0, y=0, terrain='water', co2=80)
        zoo = Zooplankton.objects.create(
            cell=cell, energy=8.0, birth_hour=0,
            max_age=72, run_id=1, trait=20,
        )
        # co2 - predators*10 = 80 - 1*10 = 70
        assert cell.phyto_score == 70.0

    def test_phyto_score_land(self, db):
        cell = Cell.objects.create(x=0, y=0, terrain='land')
        assert cell.phyto_score == -999

    # Соседи

    def test_get_neighbors(self, db):
        cells = {}
        for x in range(3):
            for y in range(3):
                cells[(x, y)] = Cell.objects.create(x=x, y=y, terrain='water')

        center = cells[(1, 1)]
        neighbors = center.get_neighbors(cells)
        assert len(neighbors) == 4

    def test_corner_neighbors(self, db):
        cells = {}
        for x in range(3):
            for y in range(3):
                cells[(x, y)] = Cell.objects.create(x=x, y=y, terrain='water')

        corner = cells[(0, 0)]
        neighbors = corner.get_neighbors(cells)
        assert len(neighbors) == 2

    # Заполненность

    def test_is_full_empty(self, db):
        cell = Cell.objects.create(x=0, y=0, terrain='water')
        assert cell.is_full() is False

    def test_is_full_with_phyto(self, db):
        cell = Cell.objects.create(x=0, y=0, terrain='water')
        for i in range(50):
            Phytoplankton.objects.create(
                cell=cell, energy=10.0, birth_hour=i,
                max_age=72, run_id=1,
            )
        assert cell.is_full(capacity=50) is True

    def test_get_organisms_count(self, db):
        cell = Cell.objects.create(x=0, y=0, terrain='water')
        Phytoplankton.objects.create(cell=cell, energy=10.0, birth_hour=0, max_age=72, run_id=1)
        Zooplankton.objects.create(cell=cell, energy=8.0, birth_hour=1, max_age=72, run_id=1, trait=20)
        assert cell.get_organisms_count() == 2

    # Связи

    def test_phyto_relation(self, db):
        cell = Cell.objects.create(x=0, y=0, terrain='water')
        org = Phytoplankton.objects.create(cell=cell, energy=10.0, birth_hour=0, max_age=72, run_id=1)
        assert cell.phyto.count() == 1
        assert cell.phyto.first() == org

    def test_zoo_relation(self, db):
        cell = Cell.objects.create(x=0, y=0, terrain='water')
        org = Zooplankton.objects.create(cell=cell, energy=8.0, birth_hour=0, max_age=72, run_id=1, trait=20)
        assert cell.zoo.count() == 1
        assert cell.zoo.first() == org