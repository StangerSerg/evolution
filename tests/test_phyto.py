import pytest
from django.core.exceptions import ValidationError
from core.models import Cell, Phytoplankton


class TestPhytoplankton:
    """Тесты модели Phytoplankton"""

    @pytest.fixture
    def water_cell(self, db):
        return Cell.objects.create(x=0, y=0, terrain='water')

    @pytest.fixture
    def land_cell(self, db):
        return Cell.objects.create(x=1, y=0, terrain='land')

    # Создание

    def test_create_default(self, water_cell):
        org = Phytoplankton.objects.create(
            cell=water_cell, energy=12.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        assert org.trait == 10  # без свойства
        assert org.energy == 12.0
        assert org.reserve == 0.0
        assert org.alive is True
        assert org.cell_count == 1
        assert org.speed == 1

    def test_create_with_trait(self, water_cell):
        for trait in [11, 12, 13, 14]:
            org = Phytoplankton.objects.create(
                cell=water_cell, energy=10.0, birth_hour=0,
                max_age=72, run_id=1, trait=trait,
            )
            assert org.trait == trait

    def test_create_without_trait(self, water_cell):
        org = Phytoplankton.objects.create(
            cell=water_cell, energy=10.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        assert org.trait == 10

    # Валидация

    @pytest.mark.parametrize('trait', [10, 11, 12, 13, 14])
    def test_valid_traits(self, water_cell, trait):
        org = Phytoplankton(
            cell=water_cell, energy=10.0, birth_hour=0,
            max_age=72, run_id=1, trait=trait,
        )
        org.full_clean()

    def test_invalid_trait(self, water_cell):
        org = Phytoplankton(
            cell=water_cell, energy=10.0, birth_hour=0,
            max_age=72, run_id=1, trait=20,  # зоо-trait
        )
        with pytest.raises(ValidationError):
            org.full_clean()

    def test_negative_energy(self, water_cell):
        org = Phytoplankton(
            cell=water_cell, energy=-5.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        with pytest.raises(ValidationError):
            org.full_clean()

    # Тип

    def test_is_phyto(self, water_cell):
        org = Phytoplankton.objects.create(
            cell=water_cell, energy=10.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        assert org.is_phyto is True
        assert org.is_zoo is False
        assert org.organism_type == 'phyto'

    # Жизненный цикл
    def test_alive_by_default(self, water_cell):
        org = Phytoplankton.objects.create(
            cell=water_cell, energy=10.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        assert org.alive is True

    def test_die(self, water_cell):
        org = Phytoplankton.objects.create(
            cell=water_cell, energy=10.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        org.die(hour=50, cause='starvation')
        assert org.alive is False
        assert org.death_hour == 50
        assert org.death_cause == 'starvation'

    def test_str_alive(self, water_cell):
        org = Phytoplankton.objects.create(
            cell=water_cell, energy=15.5, birth_hour=0,
            max_age=72, run_id=1, trait=12,
        )
        assert 'Phyto' in str(org)
        assert '12' in str(org)
        assert '15.5' in str(org)

    # Связь с клеткой
    def test_cell_relation(self, water_cell):
        org = Phytoplankton.objects.create(
            cell=water_cell, energy=10.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        assert org.cell == water_cell
        assert water_cell.phyto.count() == 1

    def test_cascade_delete(self, water_cell):
        org = Phytoplankton.objects.create(
            cell=water_cell, energy=10.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        water_cell.delete()
        assert Phytoplankton.objects.filter(id=org.id).count() == 0

    # Свойства
    def test_can_migrate(self, water_cell):
        org = Phytoplankton.objects.create(
            cell=water_cell, energy=10.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        assert org.can_migrate is True

    def test_is_on_land(self, water_cell, land_cell):
        water_org = Phytoplankton.objects.create(
            cell=water_cell, energy=10.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        land_org = Phytoplankton.objects.create(
            cell=land_cell, energy=10.0, birth_hour=1,
            max_age=72, run_id=1,
        )
        assert water_org.is_on_land is False
        assert land_org.is_on_land is True

    def test_has_trait(self, water_cell):
        org = Phytoplankton.objects.create(
            cell=water_cell, energy=10.0, birth_hour=0,
            max_age=72, run_id=1, trait=12,
        )
        assert org.has_trait(12) is True
        assert org.has_trait(11) is False

    # Резерв
    def test_reserve_default_zero(self, water_cell):
        org = Phytoplankton.objects.create(
            cell=water_cell, energy=10.0, birth_hour=0,
            max_age=72, run_id=1,
        )
        assert org.reserve == 0.0

    def test_reserve_custom(self, water_cell):
        org = Phytoplankton.objects.create(
            cell=water_cell, energy=10.0, reserve=5.0,
            birth_hour=0, max_age=72, run_id=1, trait=14,
        )
        assert org.reserve == 5.0

    # run_id
    def test_run_id_default(self, water_cell):
        org = Phytoplankton.objects.create(
            cell=water_cell, energy=10.0, birth_hour=0, max_age=72,
        )
        assert org.run_id == 1

    def test_run_id_custom(self, water_cell):
        org = Phytoplankton.objects.create(
            cell=water_cell, energy=10.0, birth_hour=0,
            max_age=72, run_id=42,
        )
        assert org.run_id == 42