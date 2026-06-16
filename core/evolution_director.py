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
        Веса для фитопланктона.
        Каждый trait получает множитель 0.1..3.0 в зависимости от условий.

        11 Выносливость:  (1 - O₂/100) × 3 — пик при 0% O2
        12 Быстрый рост:  CO₂/100 × clarity × 3 — пик при 100% CO2, чистой воде
        13 Синергия:      density × 3  — пик при высокой плотности
        14 Аккумулятор:   org/100 × (1-clarity) × 3 — пик при кризисе
        10 Эукариот:        0.3 × (1 - density×0.7) — штраф при плотности
        """
        o2_ratio = cell.oxygen / 100.0
        co2_ratio = cell.co2 / 100.0
        org_ratio = cell.organic / 100.0
        clarity = cell.water_clarity

        stats = self._get_global_stats()
        global_density = stats['density']

        weights = {10: 1.0, 11: 1.0, 12: 1.0, 13: 1.0, 14: 1.0}

        # 11 Выносливость: мутная вода (низкая прозрачность)
        # При clarity = 0.1  -> (1 - 0.1) * 3 = 2.7, при clarity = 1.0 -> 0.1
        weights[11] *= max(0.1, (1.0 - clarity) * 3.0)

        # 12 Быстрый рост: высокий CO2 + чистая вода
        # При CO2 = 100%, clarity = 1.0 -> 1.0 * 1.0 * 3 = 3.0
        weights[12] *= max(0.1, co2_ratio * clarity * 3.0)

        # 13 Синергия: высокая глобальная плотность
        # При density = 1.0 -> 3.0, при density = 0 -> 0.1
        weights[13] *= max(0.1, global_density * 3.0)

        # 14 Аккумулятор: высокая органика + мутная вода в клетке
        # При organic = 100%, clarity = 0.1 -> 1.0 * 0.9 * 3 = 2.7
        weights[14] *= max(0.1, org_ratio * (1.0 - clarity) * 3.0)

        # 10 Эукариот: штраф от глобальной плотности
        # При density=0 -> 0.3, при density=1.0 -> 0.09
        weights[10] *= max(0.1, 0.3 * (1.0 - global_density * 0.7))

        return weights

    def _choose_phyto(self, cell: Cell) -> int:
        weights = self._calculate_phyto_weights(cell)
        return self._weighted_choice(weights)

    # ЗООПЛАНКТОН
    def _calculate_zoo_weights(self, cell: Cell) -> dict[int, float]:
        """
        Веса для зоопланктона.
        Каждый trait получает множитель 1.0..6.0 в зависимости от условий.

        20 Хищник:      1 + phyto_factor * 5   — пик при 50+ фито
        21 Падальщик:   1 + dead_factor * 5    — пик при 50+ мёртвых
        22 Универсал:   1 + avg(phyto,dead) * 3 — универсал слабее специалистов
        23 Паразит:     1 + density * 5        — пик при высокой плотности
        24 Фильтратор:  1 + organic/100 * 5    — пик при высокой органике в клетке
        """
        stats = self._get_global_stats()
        organic_ratio = cell.organic / 100.0

        weights = {20: 1.0, 21: 1.0, 22: 1.0, 23: 1.0, 24: 1.0}

        # 20 Хищник: много фито глобально
        # При 50+ фито: 1 + 1.0 * 5 = 6.0
        weights[20] *= 1.0 + stats['phyto_factor'] * 5.0

        # 21 Падальщик: много мёртвых глобально
        # При 50+ dead: 1 + 1.0 * 5 = 6.0
        weights[21] *= 1.0 + stats['dead_factor'] * 5.0

        # 22 Универсал: всего понемногу
        # Специалисты (x6) сильнее универсала (x4) в своих нишах
        weights[22] *= 1.0 + (stats['phyto_factor'] + stats['dead_factor']) / 2 * 3.0

        # 23 Паразит: высокая глобальная плотность живых
        # При density=1.0: 1 + 1.0 * 5 = 6.0
        weights[23] *= 1.0 + stats['density'] * 5.0

        # 24 Фильтратор: много органики в клетке
        # При organic=100%: 1 + 1.0 * 5 = 6.0
        weights[24] *= (1.0 + organic_ratio * 5.0) if organic_ratio else 0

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