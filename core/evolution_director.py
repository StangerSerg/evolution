from __future__ import annotations

import random
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.models.cell import Cell


class EvolutionDirector:
    """Выбирает trait для нового организма на основе глобальных условий"""

    def choose_trait(self, cell: Cell, is_phyto: bool) -> int:
        if is_phyto:
            return self._choose_phyto(cell)
        return self._choose_zoo(cell)

    # ГЛОБАЛЬНАЯ СТАТИСТИКА
    def _get_global_stats(self):
        from core.models.organism import Phytoplankton, Zooplankton
        from core.models.dead_organism import DeadOrganism
        from core.models.cell import Cell

        total_phyto = Phytoplankton.objects.filter(alive=True).count()
        total_zoo = Zooplankton.objects.filter(alive=True).count()
        total_dead = DeadOrganism.objects.filter(eaten=False).count()
        water_cells = max(Cell.objects.filter(terrain='water').count(), 1)
        total_living = total_phyto + total_zoo

        return {
            'phyto_factor': min(1.0, total_phyto / 50.0),
            'dead_factor': min(1.0, total_dead / 50.0),
            'density': min(1.0, (total_living / water_cells) / 10.0),
            'total_living': total_living,
        }

    def _calculate_phyto_weights(self, cell: Cell) -> dict[int, float]:
        """
        Экологическая сукцессия фитопланктона.
        Все стартуют с равной базы, множители зависят от условий.
        """
        co2_ratio = cell.co2 / 100.0
        org_ratio = cell.organic / 100.0
        clarity = cell.water_clarity

        stats = self._get_global_stats()
        global_density = stats['density']

        weights = {10: 1.0, 11: 1.0, 12: 1.0, 13: 1.0, 14: 1.0}

        # 12 Быстрый рост: чистая вода + хороший CO₂ + низкая плотность
        if clarity > 0.6 and co2_ratio > 0.2 and global_density < 0.5:
            weights[12] *= 5.0
        elif clarity < 0.3 or global_density > 0.7:
            weights[12] *= 0.2

        # 11 Выносливость: умеренное загрязнение ИЛИ высокий CO₂
        if (0.3 < clarity < 0.8) or co2_ratio > 0.7:
            weights[11] *= 3.0
        elif clarity > 0.9 and co2_ratio < 0.3:
            weights[11] *= 0.3

        # 13 Синергия: высокая плотность, но не кризис
        if global_density > 0.3 and clarity > 0.3:
            weights[13] *= 4.0
        else:
            weights[13] *= 0.2

        # 14 Аккумулятор: кризис (мутная вода или высокая органика + плотность)
        if clarity < 0.3 or (org_ratio > 0.5 and global_density > 0.6):
            weights[14] *= 6.0
        else:
            weights[14] *= 0.1

        # 10 Эукариот: всегда штраф
        weights[10] *= 0.3

        return weights

    def _choose_phyto(self, cell: Cell) -> int:
        weights = self._calculate_phyto_weights(cell)
        return self._weighted_choice(weights)

    # ЗООПЛАНКТОН
    def _calculate_zoo_weights(self, cell: Cell) -> dict[int, float]:
        """
        Веса для зоопланктона.
        Каждый trait получает множитель в зависимости от условий.
        На старте (без фито/падали) все равны → рандом.
        При появлении условий — явные лидеры.

        20 Хищник:      3 + phyto_factor * 3   — пик x6 при 50+ фито, x0.3 без фито
        21 Падальщик:   2 + dead_factor * 4    — пик x6 при 50+ мёртвых, x0.3 без падали
        22 Универсал:   всегда x1.5            — стабильный середняк
        23 Паразит:     2 + density * 4        — пик x6 при density=1.0, x0.1 при низкой
        24 Фильтратор:  2 + organic_ratio * 4  — пик x6 при organic=100%, x0.1 без органики
        """
        stats = self._get_global_stats()
        organic_ratio = cell.organic / 100.0

        weights = {20: 1.0, 21: 1.0, 22: 1.0, 23: 1.0, 24: 1.0}

        # 20 Хищник: доминирует при наличии фито
        if stats['phyto_factor'] > 0:
            weights[20] *= 3.0 + stats['phyto_factor'] * 3.0
        else:
            weights[20] *= 0.3

        # 21 Падальщик: много мёртвых
        if stats['dead_factor'] > 0.2:
            weights[21] *= 2.0 + stats['dead_factor'] * 4.0
        else:
            weights[21] *= 0.3

        # 22 Универсал: всегда стабилен
        weights[22] *= 1.5

        # 23 Паразит: высокая плотность
        if stats['density'] > 0.3:
            weights[23] *= 2.0 + stats['density'] * 4.0
        else:
            weights[23] *= 0.1

        # 24 Фильтратор: много органики в клетке
        if organic_ratio > 0.3:
            weights[24] *= 2.0 + organic_ratio * 4.0
        else:
            weights[24] *= 0.1

        return weights

    def _choose_zoo(self, cell: Cell) -> int:
        weights = self._calculate_zoo_weights(cell)
        return self._weighted_choice(weights)

    # СЛУЧАЙНЫЙ ВЫБОР
    def _weighted_choice(self, weights: dict[int, float]) -> int:
        items = list(weights.keys())
        probs = [weights[k] for k in items]
        total = sum(probs)
        probs = [p / total for p in probs]
        return random.choices(items, weights=probs, k=1)[0]