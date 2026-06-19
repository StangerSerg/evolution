from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

from django.db.models import Count

from core.base_engine import BaseEvolutionEngine
from core.evolution_director import EvolutionDirector
from core.models import Cell
from core.models.organism import Phytoplankton, Zooplankton
from core.models.dead_organism import DeadOrganism

if TYPE_CHECKING:
    from core.world_state import WorldState


class MicrobeEngine(BaseEvolutionEngine):
    name = "carbon_microbe"
    version = "2.0"
    dependencies = []

    def __init__(self, config=None):
        super().__init__(config)
        self.evolution = EvolutionDirector()

    def initialize(self, ws: WorldState) -> None:
        water = ws.get_water_cells()
        if water and random.random() < 0.3:
            cell = random.choice(water)
            self._spawn_random(ws, cell)

    def process_hour(
            self,
            ws: WorldState,
            hour: int,
            is_day: bool
    ) -> list[dict]:
        events = []

        if random.random() < 0.3:
            water = ws.get_water_cells()
            if water:
                self._spawn_random(ws, random.choice(water))

        self._process_all_phyto(ws, is_day, events)
        self._process_all_zoo(ws, is_day, events)
        self._update_environment(ws, hour)
        self._migrate_all(ws)

        return events

    # ОБРАБОТКА ВСЕХ
    def _process_all_phyto(self, ws, is_day, events):
        for org in Phytoplankton.objects.filter(alive=True):
            self._process_phyto(org, is_day)
            self._check_division(org, is_phyto=True, ws=ws, events=events)
            self._check_death(org, ws=ws)

    def _process_all_zoo(self, ws, is_day, events):
        for org in Zooplankton.objects.filter(alive=True):
            self._process_zoo(org, is_day, ws)
            self._check_division(org, is_phyto=False, ws=ws, events=events)
            self._check_death(org, ws=ws)

    def _check_division(self, org, is_phyto: bool, ws, events):
        if org.energy + org.reserve >= 24:
            if is_phyto:
                self._divide_phyto(ws, org, events)
            else:
                self._divide_zoo(ws, org, events)

    def _check_death(self, org, ws):
        if (org.energy + org.reserve) <= 0:
            self._kill(ws, org, 'starvation')
        elif (ws.hour - org.birth_hour) >= org.max_age:
            self._kill(ws, org, 'old_age')

    def _update_environment(self, ws: WorldState, current_hour: int):
        # Агрегация фито по клеткам
        phyto_by_cell = dict(
            Phytoplankton.objects.filter(alive=True)
            .values('cell_id')
            .annotate(count=Count('id'))
            .values_list('cell_id', 'count')
        )

        # Агрегация зоо по клеткам
        zoo_by_cell = dict(
            Zooplankton.objects.filter(alive=True)
            .values('cell_id')
            .annotate(count=Count('id'))
            .values_list('cell_id', 'count')
        )

        # Обновление O₂ и CO₂
        cells_to_update = []
        for cell in ws.get_water_cells():
            phyto_count = phyto_by_cell.get(cell.id, 0)
            zoo_count = zoo_by_cell.get(cell.id, 0)

            delta_o2 = phyto_count * 0.01 - zoo_count * 0.01
            delta_co2 = zoo_count * 0.01 - phyto_count * 0.01

            cell.oxygen = max(0.0, min(100.0, cell.oxygen + delta_o2))
            cell.co2 = max(0.0, min(100.0, cell.co2 + delta_co2))
            cells_to_update.append(cell)

        # 4. Батчевое обновление
        if cells_to_update:
            Cell.objects.bulk_update(cells_to_update, ['oxygen', 'co2'])

        # 5. Гниение падали
        self._decay_dead(ws, current_hour)

    # СПАВН
    def _spawn_random(self, ws: WorldState, cell):
        total_gas = cell.oxygen + cell.co2
        total_phyto = Phytoplankton.objects.filter(alive=True).count()
        if total_gas == 0:
            return
        # Зоо только если есть 30+ фито в мире
        if total_phyto < 30 or random.random() <= cell.co2 / total_gas:
            self._spawn_phyto(ws, cell)
        else:
            self._spawn_zoo(ws, cell)

    def _spawn_phyto(self, ws: WorldState, cell):
        org = Phytoplankton.objects.create(
            cell=cell,
            energy=12.0,
            birth_hour=ws.hour,
            max_age=random.randint(24, 72),
            run_id=ws.run_id,
            trait=10,
        )
        ws.log_event(
            'birth',
            self.name,
            organism_id=org.id,
            x=cell.x,
            y=cell.y,
            details={'type': 'phyto', 'trait': 10}
        )

    def _spawn_zoo(self, ws: WorldState, cell):
        trait = self.evolution.choose_trait(cell, is_phyto=False)
        org = Zooplankton.objects.create(
            cell=cell,
            energy=12.0,
            birth_hour=ws.hour,
            max_age=random.randint(24, 72),
            run_id=ws.run_id,
            trait=trait,
        )
        ws.log_event(
            'birth',
            self.name,
            organism_id=org.id,
            x=cell.x,
            y=cell.y,
            details={'type': 'zoo', 'trait': trait}
        )

    # ФИТОПЛАНКТОН
    def _process_phyto(self, org, is_day: bool):
        if not is_day:
            self._reduce_energy(org)
        else:
            cell = org.cell
            mult = 60 if org.trait == 12 else 30
            clarity = cell.water_clarity
            # чем больше в клетке CO2, тем эффективнее фотосинтез
            gain = clarity * mult * (cell.co2 * 0.01 if cell.co2 else 0.01)
            org.energy += gain

            if org.trait == 13 and is_day:
                buddies = cell.phyto.filter(alive=True, trait=13).exclude(id=org.id).count()
                org.energy += math.log2(buddies + 1)

            if org.trait == 14 and org.energy > 10:
                excess = org.energy - 10
                org.reserve += excess
                org.energy = 10
                org.save(update_fields=['energy', 'reserve'])
            else:
                org.save(update_fields=['energy'])

    def _divide_phyto(self, ws, parent, events):
        if parent.energy < 24 and parent.reserve > 0:
            needed = 24 - parent.energy
            take = min(needed, parent.reserve)
            parent.energy += take
            parent.reserve -= take

        parent.energy /= 2
        parent.save(update_fields=['energy', 'reserve'])

        child_trait = parent.trait
        if child_trait == 10:
            child_trait = self.evolution.choose_trait(parent.cell, is_phyto=True)

        child = Phytoplankton.objects.create(
            cell=parent.cell, energy=parent.energy,
            reserve=parent.reserve,
            birth_hour=ws.hour, max_age=random.randint(24, 72),
            run_id=ws.run_id, trait=child_trait,
        )
        events.append({'type': 'division', 'parent': parent.id, 'child': child.id})
        ws.log_event(
            'division',
            self.name,
            organism_id=parent.id,
            details={'child_id': child.id, 'trait': child_trait}
        )

    # ЗООПЛАНКТОН
    def _process_zoo(self, org, is_day, ws):
        cell = org.cell

        # Смерть от удушья
        if cell.oxygen <= 0:
            self._kill(ws, org, 'asphyxiation')
            return

        # Адаптация поведения
        self._adapt_zoo_behavior(org)

        if not is_day:
            self._reduce_energy(org)

        if org.energy < 15.0 or org.trait in (23, 24):
            self._feed_zoo(org)

        org.save(update_fields=['energy'])

    def _feed_zoo(self, org):
        match org.trait:
            case 20:
                self._hunt(org, 1.0)
            case 21:
                self._scavenge(org, 1.0)
            case 22:
                if not self._hunt(org, 0.7):
                    self._scavenge(org, 0.7)
            case 23:
                self._parasite_drain(org)
            case 24:
                self._filter_feed(org)

    def _hunt(self, org, efficiency: float) -> bool:
        prey_list = list(org.cell.phyto.filter(alive=True).only('id', 'energy'))
        if not prey_list:
            return False
        prey = max(prey_list, key=lambda o: o.energy)
        org.energy += prey.energy * efficiency
        prey.die(0, 'predation')
        prey.save(update_fields=['alive', 'death_hour', 'death_cause'])
        self._create_dead(prey, 'predation')
        self._add_organic(org.cell, 0.1)
        return True

    def _scavenge(self, org, efficiency: float) -> bool:
        dead_list = list(org.cell.dead_organisms.filter(eaten=False).only('id', 'energy'))
        if not dead_list:
            return False
        target = dead_list[0]
        org.energy += 3.0 + target.energy * efficiency
        target.eaten = True
        target.save(update_fields=['eaten'])
        self._add_organic(org.cell, 0.1)
        return True

    def _parasite_drain(self, org):
        target = org.parasite_target_phyto or org.parasite_target_zoo
        if not target or not target.alive:
            # Собираем списки жертв
            phyto_prey = list(org.cell.phyto.filter(alive=True).only('id', 'energy'))
            zoo_prey = list(org.cell.zoo.filter(alive=True).exclude(id=org.id).only('id', 'energy'))

            # Находим самого толстого в каждом списке
            best_phyto = max(phyto_prey, key=lambda o: o.energy) if phyto_prey else None
            best_zoo = max(zoo_prey, key=lambda o: o.energy) if zoo_prey else None

            # Сравниваем и выбираем
            phyto_energy = best_phyto.energy if best_phyto else 0
            zoo_energy = best_zoo.energy if best_zoo else 0

            if phyto_energy == 0 and zoo_energy == 0:
                return  # никого нет

            if phyto_energy >= zoo_energy:
                target = best_phyto
                org.parasite_target_phyto = target
                org.parasite_target_zoo = None
            else:
                target = best_zoo
                org.parasite_target_zoo = target
                org.parasite_target_phyto = None

            org.save(update_fields=['parasite_target_phyto', 'parasite_target_zoo'])

        # Воруем
        steal = min((org.energy / 5), target.energy)
        org.energy += steal
        target.energy -= steal
        target.save(update_fields=['energy'])
        self._add_organic(org.cell, 0.1)

    def _filter_feed(self, org):
        cell = org.cell
        if cell.organic <= 0:
            return
        consume = min(0.3, cell.organic)
        cell.organic -= consume
        cell.save(update_fields=['organic'])
        org.energy += 1.0
        self._add_organic(cell, 0.1)

    def _add_organic(self, cell, amount: float):
        cell.organic = min(100.0, cell.organic + amount)
        cell.save(update_fields=['organic'])

    def _divide_zoo(self, ws, parent, events):
        parent.energy /= 2
        parent.save(update_fields=['energy'])

        child = Zooplankton.objects.create(
            cell=parent.cell,
            energy=parent.energy,
            birth_hour=ws.hour,
            max_age=random.randint(24, 72),
            run_id=ws.run_id,
            trait=self._mutate_zoo_trait(parent),
        )
        events.append(
            {'type': 'division',
             'parent': parent.id,
             'child': child.id
             }
        )
        ws.log_event(
            'division',
            self.name,
            organism_id=parent.id,
            details={'child_id': child.id, 'trait': parent.trait}
        )

    def _reduce_energy(self, org):
        cost = 0.5 if org.trait == 11 else 1.0
        org.energy -= cost
        org.save(update_fields=['energy'])

    def _mutate_zoo_trait(self, parent) -> int:
        if parent.trait not in (20, 22):
            return parent.trait

        cell = parent.cell
        organic_ratio = cell.organic / 100.0
        zoo_count = cell.zoo.filter(alive=True).count()
        phyto_count = cell.phyto.filter(alive=True).count()
        ratio_factor = min(1.0, zoo_count / max(phyto_count, 1) / 10.0)

        if random.random() < organic_ratio * ratio_factor * 0.1:
            return 24 if organic_ratio > 0.5 else 21

        return parent.trait

    def _adapt_zoo_behavior(self, org):
        """Адаптация поведения зоопланктона при изменении условий"""
        cell = org.cell

        # Хищник → Универсал: если в клетке только хищники и есть падаль
        if org.trait == 20:
            phyto_count = cell.phyto.filter(alive=True).count()
            dead_count = cell.dead_organisms.filter(eaten=False).count()
            if phyto_count == 0 and dead_count > 0:
                if random.random() < 0.3:  # 30% шанс за тик
                    org.trait = 22
                    org.save(update_fields=['trait'])
                    return

        # Универсал → Фильтратор: нет еды, много органики
        if org.trait == 22:
            phyto_count = cell.phyto.filter(alive=True).count()
            dead_count = cell.dead_organisms.filter(eaten=False).count()
            if phyto_count == 0 and dead_count == 0 and cell.organic > 50:
                if random.random() < 0.3:
                    org.trait = 24
                    org.save(update_fields=['trait'])
                    return

    # СМЕРТЬ
    def _kill(self, ws, org, cause: str):
        org.die(ws.hour, cause)
        org.save(update_fields=['alive', 'death_hour', 'death_cause'])
        self._create_dead(org, cause)
        ws.log_event('death', self.name, organism_id=org.id,
                     x=org.cell.x, y=org.cell.y,
                     details={'cause': cause, 'energy': org.energy})

    def _create_dead(self, org, cause: str):
        DeadOrganism.objects.create(
            organism_type='phyto' if org.is_phyto else 'zoo',
            trait=org.trait,
            energy=org.energy,
            x=org.cell.x,
            y=org.cell.y,
            cell=org.cell,
            cause=cause,
            hour_of_death=org.death_hour or 0,
            run_id=org.run_id,
        )

    # ГНИЕНИЕ
    def _decay_dead(self, ws: WorldState, current_hour: int):
        decay_hours = 10
        old = DeadOrganism.objects.filter(
            eaten=False, hour_of_death__lte=current_hour - decay_hours
        ).only('id', 'energy', 'x', 'y')
        for dead in old:
            cell = ws.get_cell(dead.x, dead.y)
            if cell:
                cell.organic = min(100.0, cell.organic + dead.energy * 0.1)
                cell.save(update_fields=['organic'])
            dead.eaten = True
            dead.save(update_fields=['eaten'])


    # МИГРАЦИЯ
    def _migrate_all(self, ws: WorldState):
        self._migrate_phyto_all(ws)
        self._migrate_zoo_all(ws)
        self._crowding_push(ws)

    def _migrate_phyto_all(self, ws):
        for org in Phytoplankton.objects.filter(alive=True).only(
                'id',
                'energy',
                'cell_id',
                'trait'
        ):
            self._migrate_phyto(org, ws)

    def _migrate_zoo_all(self, ws):
        for org in Zooplankton.objects.filter(alive=True).only(
                'id',
                'energy',
                'cell_id',
                'trait'
        ):
            self._migrate_zoo(org, ws)

    def _crowding_push(self, ws):
        moves = []  # [(org, target_cell), ...]

        for cell in ws.get_water_cells():
            total = cell.get_organisms_count()
            if total <= 100:
                continue

            excess = total - 100
            push_count = max(1, excess // 100)

            # Слабейшие — первые push_count
            all_orgs = (
                list(cell.phyto.filter(alive=True).only('id', 'energy', 'cell_id')) +
                list(
                    cell.zoo.filter(alive=True)
                    .only('id', 'energy', 'cell_id')
                    .exclude(trait=23)
                )
            )
            all_orgs.sort(key=lambda o: o.energy)
            weaklings = all_orgs[:push_count]

            # Ищем самую свободную соседнюю клетку
            neighbors = [n for n in cell.get_neighbors(ws.cells) if n.is_water]
            if not neighbors:
                continue

            best_neighbor = min(neighbors, key=lambda n: n.get_organisms_count())

            for org in weaklings:
                moves.append((org, best_neighbor))

        # Батчевое обновление
        if moves:
            for org, target in moves:
                org.cell = target
            # Обновляем всех разом
            phyto_moves = [(org, target) for org, target in moves if isinstance(org, Phytoplankton)]
            zoo_moves = [(org, target) for org, target in moves if isinstance(org, Zooplankton)]

            if phyto_moves:
                Phytoplankton.objects.bulk_update(
                    [org for org, _ in phyto_moves], ['cell']
                )
            if zoo_moves:
                Zooplankton.objects.bulk_update(
                    [org for org, _ in zoo_moves], ['cell']
                )

    def _migrate_phyto(self, org, ws):
        current = org.cell
        water = [n for n in current.get_neighbors(ws.cells) if n.is_water]
        if not water:
            return

        current_score = current.phyto_score
        better = [n for n in water if n.phyto_score > current_score]
        if better:
            target = random.choice(better)
            delta = target.phyto_score - current_score
            if random.random() < (delta / 50.0):
                org.cell = target
                org.save(update_fields=['cell'])

    def _migrate_zoo(self, org, ws):
        current = org.cell
        water = [n for n in current.get_neighbors(ws.cells) if n.is_water]
        if not water:
            return

        # Паразит: следует за жертвой или не мигрирует
        if org.trait == 23:
            target = org.parasite_target_phyto or org.parasite_target_zoo
            if target and target.alive and target.cell != current:
                # Жертва ушла — следуем за ней
                org.cell = target.cell
                org.save(update_fields=['cell'])
                return

        # Если в клетке есть добыча и кислород — остаёмся
        if current.oxygen > 5 and self._targets(current, org.trait) > 0:
            return

        # Ищем добычу в радиусе 5 клеток
        visible = self._get_cells_in_radius(ws, current, radius=5)
        water = [c for c in visible if c.is_water and c.oxygen > 0]
        cells_with_prey = [c for c in water if self._targets(c, org.trait) > 0]

        if cells_with_prey:
            # Идём на 1 шаг в сторону ближайшей клетки с добычей
            target = min(cells_with_prey, key=lambda c: self._manhattan(current, c))
            next_cell = self._step_towards(ws, current, target)
            if next_cell:
                org.cell = next_cell
                org.save(update_fields=['cell'])
        else:
            # Нет добычи в радиусе — идём к противоположному краю карты
            opposite = self._opposite_direction(ws, current)
            if opposite:
                org.cell = opposite
                org.save(update_fields=['cell'])

    def _opposite_direction(self, ws, current):
        """Возвращает соседнюю клетку в сторону противоположного края карты"""
        neighbors = [n for n in current.get_neighbors(ws.cells) if n.is_water]
        if not neighbors:
            return None

        # Определяем центр карты
        all_cells = list(ws.cells.values())
        max_x = max(c.x for c in all_cells)
        max_y = max(c.y for c in all_cells)
        center_x, center_y = max_x / 2, max_y / 2

        # Куда идти: от центра к краю
        if current.x <= center_x and current.y <= center_y:
            # Левый верхний угол → идём вправо-вниз
            preferred = [(1, 0), (0, 1), (1, 1)]
        elif current.x > center_x and current.y <= center_y:
            # Правый верхний → идём влево-вниз
            preferred = [(-1, 0), (0, 1), (-1, 1)]
        elif current.x <= center_x and current.y > center_y:
            # Левый нижний → идём вправо-вверх
            preferred = [(1, 0), (0, -1), (1, -1)]
        else:
            # Правый нижний → идём влево-вверх
            preferred = [(-1, 0), (0, -1), (-1, -1)]

        # На границе: идём строго от края
        if current.x == 0:
            preferred = [(1, dy) for dx, dy in preferred if dx >= 0]
        if current.x == max_x:
            preferred = [(-1, dy) for dx, dy in preferred if dx <= 0]
        if current.y == 0:
            preferred = [(dx, 1) for dx, dy in preferred if dy >= 0]
        if current.y == max_y:
            preferred = [(dx, -1) for dx, dy in preferred if dy <= 0]

        # Ищем подходящего соседа
        for dx, dy in preferred:
            cell = ws.get_cell(current.x + dx, current.y + dy)
            if cell and cell.is_water:
                return cell

        # Запасной вариант — любой сосед
        return random.choice(neighbors) if neighbors else None

    @staticmethod
    def _manhattan(a, b) -> int:
        return abs(a.x - b.x) + abs(a.y - b.y)

    def _step_towards(self, ws, current, target):
        """Один шаг в сторону цели"""
        neighbors = [n for n in current.get_neighbors(ws.cells) if n.is_water]
        if not neighbors:
            return None
        return min(neighbors, key=lambda n: self._manhattan(n, target))

    @staticmethod
    def _targets(cell, trait):
        match trait:
            case 20 | 22:
                phyto = cell.phyto.filter(alive=True).count()
                zoo = cell.zoo.filter(alive=True).count()
                return max(0, phyto - zoo * 10)
            case 21:
                dead = cell.dead_organisms.filter(eaten=False).count()
                zoo = cell.zoo.filter(alive=True, trait=21).count()
                return dead - zoo
            case 24:
                return cell.organic
            case _:
                return cell.phyto.filter(alive=True).count()

    def _get_cells_in_radius(
            self,
            ws: WorldState,
            center: Cell,
            radius: int
    ) -> list[Cell]:
        """ Возвращает все клетки в радиусе <radius> от центра (метод Манхэттен)"""
        cells = []
        for dx in range(-radius, radius + 1):
            for dy in range(-radius, radius + 1):
                if dx == 0 and dy == 0:
                    continue
                cell = ws.get_cell(center.x + dx, center.y + dy)
                if cell:
                    cells.append(cell)

        return cells

    # СТАТИСТИКА
    def get_statistics(self, ws) -> dict:
        phyto = Phytoplankton.objects.filter(alive=True).count()
        zoo = Zooplankton.objects.filter(alive=True).count()
        return {'phyto': phyto, 'zoo': zoo, 'total': phyto + zoo}