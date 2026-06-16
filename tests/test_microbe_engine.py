import pytest
from unittest import mock
from core.world_state import WorldState
from core.chronicler import Chronicler
from core.models import Cell, Phytoplankton, Zooplankton, DeadOrganism
from engines.carbon.microbe import MicrobeEngine


class TestMicrobeEngine:
    """Тесты MicrobeEngine v2.0"""

    @pytest.fixture
    def engine(self):
        return MicrobeEngine()

    @pytest.fixture
    def world(self, db):
        ws = WorldState(run_id=1)
        ws.chronicler = Chronicler(run_id=1, save_to_db=False)
        for y in range(4):
            for x in range(4):
                terrain = 'water' if y < 2 else 'land'
                ws.cells[(x, y)] = Cell.objects.create(x=x, y=y, terrain=terrain)
        ws.chronicler.set_hour(0)
        return ws

    # Метаданные
    def test_engine_metadata(self, engine):
        assert engine.name == "carbon_microbe"
        assert engine.version == "2.0"
        assert engine.dependencies == []

    # Спавн
    def test_spawn_phyto(self, engine, world):
        cell = world.get_water_cells()[0]
        engine._spawn_phyto(world, cell)
        assert Phytoplankton.objects.filter(alive=True).count() == 1
        org = Phytoplankton.objects.first()
        assert org.trait == 10
        assert org.energy == 12.0

    def test_spawn_zoo(self, engine, world):
        cell = world.get_water_cells()[0]
        engine._spawn_zoo(world, cell)
        assert Zooplankton.objects.filter(alive=True).count() == 1
        org = Zooplankton.objects.first()
        assert org.trait in [20, 21, 22, 23, 24]
        assert org.energy == 8.0

    def test_spawn_random_uses_gas_ratio(self, engine, world, monkeypatch):
        """При CO₂=90%, O₂=10% → шанс фито = 0.9"""
        cell = world.get_water_cells()[0]
        cell.oxygen = 10.0
        cell.co2 = 90.0
        cell.save()

        monkeypatch.setattr('random.random', lambda: 0.5)
        engine._spawn_random(world, cell)
        assert Phytoplankton.objects.count() == 1
        assert Zooplankton.objects.count() == 0

    # Фитопланктон: день
    def test_phyto_day_gain(self, engine, world):
        cell = world.get_water_cells()[0]
        org = Phytoplankton.objects.create(cell=cell, energy=10.0, birth_hour=0, max_age=72, run_id=1)
        engine._process_phyto(org, is_day=True)
        assert org.energy > 10.0

    def test_phyto_day_oxygen_production(self, engine, world):
        cell = world.get_water_cells()[0]
        cell.oxygen = 10.0
        cell.save()
        org = Phytoplankton.objects.create(cell=cell, energy=10.0, birth_hour=0, max_age=72, run_id=1)
        engine._process_phyto(org, is_day=True)
        cell.refresh_from_db()
        assert cell.oxygen > 10.0

    def test_phyto_fast_growth_bonus(self, engine, world):
        cell = world.get_water_cells()[0]
        normal = Phytoplankton.objects.create(cell=cell, energy=10.0, birth_hour=0, max_age=72, run_id=1, trait=10)
        fast = Phytoplankton.objects.create(cell=cell, energy=10.0, birth_hour=1, max_age=72, run_id=1, trait=12)
        engine._process_phyto(normal, is_day=True)
        engine._process_phyto(fast, is_day=True)
        assert fast.energy - 10.0 > normal.energy - 10.0

    # Фитопланктон: ночь
    def test_phyto_night_loss(self, engine, world):
        cell = world.get_water_cells()[0]
        org = Phytoplankton.objects.create(cell=cell, energy=10.0, birth_hour=0, max_age=72, run_id=1)
        engine._process_phyto(org, is_day=False)
        assert org.energy < 10.0

    def test_phyto_endurance_night(self, engine, world):
        cell = world.get_water_cells()[0]
        org = Phytoplankton.objects.create(cell=cell, energy=10.0, birth_hour=0, max_age=72, run_id=1, trait=11)
        old_energy = org.energy
        engine._process_phyto(org, is_day=False)
        assert org.energy == old_energy - 0.5

    # Зоопланктон: дыхание и смерть
    def test_zoo_respiration(self, engine, world):
        cell = world.get_water_cells()[0]
        cell.oxygen = 50.0
        cell.co2 = 10.0
        cell.save()
        org = Zooplankton.objects.create(cell=cell, energy=15.0, birth_hour=0, max_age=72, run_id=1, trait=20)
        engine._process_zoo(org, ws=world)
        cell.refresh_from_db()
        assert cell.oxygen < 50.0
        assert cell.co2 > 10.0

    def test_zoo_dies_from_asphyxiation(self, engine, world):
        cell = world.get_water_cells()[0]
        cell.oxygen = 0.0
        cell.save()
        org = Zooplankton.objects.create(cell=cell, energy=10.0, birth_hour=0, max_age=72, run_id=1, trait=20)
        engine._process_zoo(org, ws=world)
        org.refresh_from_db()
        assert org.alive is False
        assert org.death_cause == 'asphyxiation'

    # Зоопланктон: кормление
    def test_zoo_hunts_when_hungry(self, engine, world):
        cell = world.get_water_cells()[0]
        prey = Phytoplankton.objects.create(cell=cell, energy=10.0, birth_hour=0, max_age=72, run_id=1)
        hunter = Zooplankton.objects.create(cell=cell, energy=11.0, birth_hour=0, max_age=72, run_id=1, trait=20)
        engine._process_zoo(hunter, ws=world)
        hunter.refresh_from_db()
        assert hunter.energy > 11.0
        prey.refresh_from_db()
        assert prey.alive is False

    def test_zoo_does_not_hunt_when_full(self, engine, world):
        cell = world.get_water_cells()[0]
        prey = Phytoplankton.objects.create(cell=cell, energy=10.0, birth_hour=0, max_age=72, run_id=1)
        hunter = Zooplankton.objects.create(cell=cell, energy=15.0, birth_hour=0, max_age=72, run_id=1, trait=20)
        engine._process_zoo(hunter, ws=world)
        prey.refresh_from_db()
        assert prey.alive is True

    # Деление
    def test_phyto_division(self, engine, world):
        cell = world.get_water_cells()[0]
        org = Phytoplankton.objects.create(cell=cell, energy=24.0, birth_hour=0, max_age=72, run_id=1)
        engine._check_division(org, is_phyto=True, ws=world, events=[])
        assert Phytoplankton.objects.filter(alive=True).count() == 2
        org.refresh_from_db()
        assert org.energy == 12.0

    def test_zoo_division(self, engine, world):
        cell = world.get_water_cells()[0]
        org = Zooplankton.objects.create(cell=cell, energy=24.0, birth_hour=0, max_age=72, run_id=1, trait=20)
        engine._check_division(org, is_phyto=False, ws=world, events=[])
        assert Zooplankton.objects.filter(alive=True).count() == 2
        org.refresh_from_db()
        assert org.energy == 12.0

    # Смерть
    def test_death_by_starvation(self, engine, world):
        cell = world.get_water_cells()[0]
        org = Phytoplankton.objects.create(cell=cell, energy=0.5, birth_hour=0, max_age=72, run_id=1)
        engine._process_phyto(org, is_day=False)
        engine._check_death(org, ws=world)
        org.refresh_from_db()
        assert org.alive is False
        assert org.death_cause == 'starvation'

    def test_death_by_old_age(self, engine, world):
        cell = world.get_water_cells()[0]
        org = Phytoplankton.objects.create(cell=cell, energy=10.0, birth_hour=0, max_age=1, run_id=1)
        world.hour = 2
        engine._check_death(org, ws=world)
        org.refresh_from_db()
        assert org.alive is False
        assert org.death_cause == 'old_age'

    def test_accumulator_survives_starvation(self, engine, world):
        cell = world.get_water_cells()[0]
        org = Phytoplankton.objects.create(cell=cell, energy=0.0, reserve=5.0, birth_hour=0, max_age=72, run_id=1, trait=14)
        engine._check_death(org, ws=world)
        org.refresh_from_db()
        assert org.alive is True

    # Падаль
    def test_kill_creates_dead(self, engine, world):
        cell = world.get_water_cells()[0]
        org = Phytoplankton.objects.create(cell=cell, energy=10.0, birth_hour=0, max_age=72, run_id=1)
        engine._kill(world, org, 'test')
        assert DeadOrganism.objects.count() == 1

    # Гниение
    def test_decay_dead(self, engine, world):
        cell = world.get_water_cells()[0]
        DeadOrganism.objects.create(
            organism_type='phyto', energy=10.0, x=0, y=0,
            cause='old_age', hour_of_death=0, run_id=1,
        )
        engine._decay_dead(world, current_hour=15)
        cell.refresh_from_db()
        assert cell.organic > 0.0

    # Статистика
    def test_get_statistics(self, engine, world):
        cell = world.get_water_cells()[0]
        Phytoplankton.objects.create(cell=cell, energy=10.0, birth_hour=0, max_age=72, run_id=1)
        Zooplankton.objects.create(cell=cell, energy=8.0, birth_hour=1, max_age=72, run_id=1, trait=20)
        stats = engine.get_statistics(world)
        assert stats['phyto'] == 1
        assert stats['zoo'] == 1
        assert stats['total'] == 2