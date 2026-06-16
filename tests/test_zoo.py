import pytest
from django.core.exceptions import ValidationError
from core.models import Cell, Phytoplankton, Zooplankton


class TestZooplankton:
    """Тесты модели Zooplankton"""

    @pytest.fixture
    def water_cell(self, db):
        return Cell.objects.create(x=0, y=0, terrain='water')

    @pytest.fixture
    def land_cell(self, db):
        return Cell.objects.create(x=1, y=0, terrain='land')

    # Создание
    def test_create_default(self, water_cell):
        org = Zooplankton.objects.create(
            cell=water_cell, energy=8.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        assert org.trait == 20  # хищник по умолчанию
        assert org.energy == 8.0
        assert org.reserve == 0.0
        assert org.alive is True
        assert org.cell_count == 1
        assert org.speed == 1
        assert org.parasite_target_phyto is None
        assert org.parasite_target_zoo is None

    def test_create_with_trait(self, water_cell):
        for trait in [20, 21, 22, 23, 24]:
            org = Zooplankton.objects.create(
                cell=water_cell, energy=8.0, birth_hour=0,
                max_age=72, run_id=1, trait=trait,
            )
            assert org.trait == trait

    # Валидация
    @pytest.mark.parametrize('trait', [20, 21, 22, 23, 24])
    def test_valid_traits(self, water_cell, trait):
        org = Zooplankton(
            cell=water_cell, energy=8.0, birth_hour=0,
            max_age=72, run_id=1, trait=trait,
        )
        org.full_clean()

    def test_invalid_trait(self, water_cell):
        org = Zooplankton(
            cell=water_cell, energy=8.0, birth_hour=0,
            max_age=72, run_id=1, trait=10,  # фито-trait
        )
        with pytest.raises(ValidationError):
            org.full_clean()

    def test_negative_energy(self, water_cell):
        org = Zooplankton(
            cell=water_cell, energy=-5.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        with pytest.raises(ValidationError):
            org.full_clean()

    # Тип
    def test_is_zoo(self, water_cell):
        org = Zooplankton.objects.create(
            cell=water_cell, energy=8.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        assert org.is_phyto is False
        assert org.is_zoo is True
        assert org.is_cannibal is True
        assert org.organism_type == 'zoo'

    # Жизненный цикл
    def test_alive_by_default(self, water_cell):
        org = Zooplankton.objects.create(
            cell=water_cell, energy=8.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        assert org.alive is True

    def test_die(self, water_cell):
        org = Zooplankton.objects.create(
            cell=water_cell, energy=8.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        org.die(hour=50, cause='starvation')
        assert org.alive is False
        assert org.death_hour == 50
        assert org.death_cause == 'starvation'

    def test_str(self, water_cell):
        org = Zooplankton.objects.create(
            cell=water_cell, energy=12.3, birth_hour=0,
            max_age=72, run_id=1, trait=22,
        )
        assert 'Zoo' in str(org)
        assert '22' in str(org)
        assert '12.3' in str(org)

    # Связь с клеткой
    def test_cell_relation(self, water_cell):
        org = Zooplankton.objects.create(
            cell=water_cell, energy=8.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        assert org.cell == water_cell
        assert water_cell.zoo.count() == 1

    def test_cascade_delete(self, water_cell):
        org = Zooplankton.objects.create(
            cell=water_cell, energy=8.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        water_cell.delete()
        assert Zooplankton.objects.filter(id=org.id).count() == 0

    # Паразит
    def test_parasite_targets_default(self, water_cell):
        org = Zooplankton.objects.create(
            cell=water_cell, energy=8.0, birth_hour=0,
            max_age=72, run_id=1, trait=23,
        )
        assert org.parasite_target_phyto is None
        assert org.parasite_target_zoo is None

    def test_parasite_target_phyto_set(self, water_cell):
        prey = Phytoplankton.objects.create(
            cell=water_cell, energy=10.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        parasite = Zooplankton.objects.create(
            cell=water_cell, energy=8.0, birth_hour=1,
            max_age=72, run_id=1, trait=23,
            parasite_target_phyto=prey,
        )
        assert parasite.parasite_target_phyto == prey
        assert parasite.parasite_target_zoo is None

    def test_parasite_target_zoo_set(self, water_cell):
        host = Zooplankton.objects.create(
            cell=water_cell, energy=8.0, birth_hour=0,
            max_age=72, run_id=1, trait=20,
        )
        parasite = Zooplankton.objects.create(
            cell=water_cell, energy=8.0, birth_hour=1,
            max_age=72, run_id=1, trait=23,
            parasite_target_zoo=host,
        )
        assert parasite.parasite_target_zoo == host
        assert parasite.parasite_target_phyto is None

    # Свойства
    def test_can_migrate(self, water_cell):
        org = Zooplankton.objects.create(
            cell=water_cell, energy=8.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        assert org.can_migrate is True

    def test_is_on_land(self, water_cell, land_cell):
        water_org = Zooplankton.objects.create(
            cell=water_cell, energy=8.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        land_org = Zooplankton.objects.create(
            cell=land_cell, energy=8.0, birth_hour=1,
            max_age=72, run_id=1,
        )
        assert water_org.is_on_land is False
        assert land_org.is_on_land is True

    def test_has_trait(self, water_cell):
        org = Zooplankton.objects.create(
            cell=water_cell, energy=8.0, birth_hour=0,
            max_age=72, run_id=1, trait=22,
        )
        assert org.has_trait(22) is True
        assert org.has_trait(20) is False

    # run_id
    def test_run_id_default(self, water_cell):
        org = Zooplankton.objects.create(
            cell=water_cell, energy=8.0, birth_hour=0, max_age=72,
        )
        assert org.run_id == 1

    def test_run_id_custom(self, water_cell):
        org = Zooplankton.objects.create(
            cell=water_cell, energy=8.0, birth_hour=0,
            max_age=72, run_id=42,
        )
        assert org.run_id == 42