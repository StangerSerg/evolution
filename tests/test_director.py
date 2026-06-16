import pytest
from core.evolution_director import EvolutionDirector
from core.models import Cell, Phytoplankton, DeadOrganism


class TestEvolutionDirector:
    """Тесты EvolutionDirector — проверяем веса, а не случайный выбор"""

    @pytest.fixture
    def director(self):
        return EvolutionDirector()

    @pytest.fixture
    def cell(self, db):
        return Cell.objects.create(x=0, y=0, terrain='water')

    # Валидность
    def test_choose_phyto_returns_valid_trait(self, director, cell):
        trait = director.choose_trait(cell, is_phyto=True)
        assert trait in [10, 11, 12, 13, 14]

    def test_choose_zoo_returns_valid_trait(self, director, cell):
        trait = director.choose_trait(cell, is_phyto=False)
        assert trait in [20, 21, 22, 23, 24]

    # Выносливость (11): мутная вода
    def test_endurance_weight_murky_water(self, director, cell):
        """Выносливость доминирует при низкой прозрачности"""
        cell.organic = 90.0  # clarity = 0.1
        cell.save()
        weights = director._calculate_phyto_weights(cell)
        assert weights[11] > weights[10]  # выносливость > пустой
        assert weights[11] > weights[12]  # выносливость > быстрый рост в мутной воде
        assert weights[11] > 2.0  # сильный бонус

    def test_endurance_weight_clear_water(self, director, cell):
        """Выносливость невыгодна в чистой воде"""
        cell.organic = 0.0  # clarity = 1.0
        cell.save()
        weights = director._calculate_phyto_weights(cell)
        assert weights[11] < weights[12]  # быстрый рост предпочтительнее
        assert weights[11] < 1.0  # штраф

    # Быстрый рост (12): CO2 + чистая вода
    def test_fast_growth_weight_ideal(self, director, cell):
        """Быстрый рост доминирует при высоком CO₂ и чистой воде"""
        cell.co2 = 90.0
        cell.organic = 0.0  # clarity = 1.0
        cell.oxygen = 50.0  # чтобы выносливость не мешала
        cell.save()
        weights = director._calculate_phyto_weights(cell)
        assert weights[12] > weights[11]  # быстрый рост > выносливость
        assert weights[12] > 2.0  # сильный бонус

    def test_fast_growth_weight_murky(self, director, cell):
        """Быстрый рост получает штраф в мутной воде"""
        cell.co2 = 90.0
        cell.organic = 80.0  # clarity = 0.2
        cell.save()
        weights = director._calculate_phyto_weights(cell)
        assert weights[12] < weights[11]  # выносливость лучше в мутной воде
        assert weights[12] < 1.0  # штраф за мутность

    # Аккумулятор (14): органика + мутная вода
    def test_accumulator_weight_crisis(self, director, cell):
        cell.organic = 80.0
        cell.save()
        weights = director._calculate_phyto_weights(cell)
        assert weights[14] > weights[12]  # аккумулятор > быстрый рост в кризис
        assert weights[14] > 1.0

    # Пустой (10): штраф при плотности
    def test_empty_penalized_by_density(self, director, cell, db):
        for i in range(30):
            Phytoplankton.objects.create(cell=cell, energy=10.0, birth_hour=i, max_age=72, run_id=1)
        weights = director._calculate_phyto_weights(cell)
        assert weights[10] < 0.5  # штраф
        assert weights[10] < weights[13]  # синергия выгоднее

    # Хищник vs Падальщик
    def test_predator_weight_many_phyto(self, director, cell, db):
        for i in range(30):
            Phytoplankton.objects.create(cell=cell, energy=10.0, birth_hour=i, max_age=72, run_id=1)
        for i in range(10):
            DeadOrganism.objects.create(
                organism_type='phyto', energy=5.0,
                x=cell.x, y=cell.y, cause='old_age', hour_of_death=i, run_id=1,
            )
        weights = director._calculate_zoo_weights(cell)
        assert weights[20] > weights[21]  # хищник > падальщик

    def test_scavenger_weight_many_dead(self, director, cell, db):
        for i in range(10):
            Phytoplankton.objects.create(cell=cell, energy=10.0, birth_hour=i, max_age=72, run_id=1)
        for i in range(30):
            DeadOrganism.objects.create(
                organism_type='phyto', energy=5.0,
                x=cell.x, y=cell.y, cause='old_age', hour_of_death=i, run_id=1,
            )
        weights = director._calculate_zoo_weights(cell)
        assert weights[21] > weights[20]  # падальщик > хищник

    # Фильтратор (24): органика
    def test_filter_weight_high_organic(self, director, cell):
        cell.organic = 80.0
        cell.save()
        weights = director._calculate_zoo_weights(cell)
        assert weights[24] > weights[20]  # фильтратор > хищник при чистой органике
        assert weights[24] > 2.0

    # _weighted_choice
    def test_weighted_choice_dominant(self, director):
        weights = {10: 100.0, 11: 1.0, 12: 1.0}
        results = [director._weighted_choice(weights) for _ in range(100)]
        assert results.count(10) > 80  # единственный тест на случайность, где доминирование очевидно

    def test_weighted_choice_respects_zero(self, director):
        weights = {10: 0.0, 11: 10.0}
        results = [director._weighted_choice(weights) for _ in range(50)]
        assert 10 not in results
