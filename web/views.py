import json
from django.shortcuts import render
from django.http import JsonResponse
from django.db.models import Count, F, ExpressionWrapper, FloatField
from django.db.models.functions import Now
from core.models import Cell, Phytoplankton, Zooplankton, DeadOrganism, EventLog

from web.utils import get_organism_data

def index(request):
    cells = Cell.objects.all().order_by("y", "x")
    max_x = max(c.x for c in cells) + 1 if cells else 0
    max_y = max(c.y for c in cells) + 1 if cells else 0

    phyto_counts = (
        Phytoplankton.objects.filter(alive=True)
        .values("cell_id")
        .annotate(count=Count("id"))
    )
    zoo_counts = (
        Zooplankton.objects.filter(alive=True)
        .values("cell_id")
        .annotate(count=Count("id"))
    )
    # Счётчики для карты
    cell_counts = {}
    cell_positions = {c.id: (c.x, c.y) for c in cells}
    for item in phyto_counts:
        pos = cell_positions.get(item["cell_id"])
        if pos:
            key = f"{pos[0]},{pos[1]}"
            cell_counts[key] = cell_counts.get(key, 0) + item["count"]

    for item in zoo_counts:
        pos = cell_positions.get(item["cell_id"])
        if pos:
            key = f"{pos[0]},{pos[1]}"
            cell_counts[key] = cell_counts.get(key, 0) + item["count"]

    stats = {
        'total_phyto': Phytoplankton.objects.filter(alive=True).count(),
        'total_zoo': Zooplankton.objects.filter(alive=True).count(),
    }

    return render(request, 'index.html', {
        'cells': cells,
        'max_x': range(max_x),
        'max_y': range(max_y),
        'stats': stats,
        'cell_counts_json': json.dumps(cell_counts, ensure_ascii=False),
    })


def cell_detail(request, x, y):
    """API: детали клетки"""
    last_event = EventLog.objects.order_by('-hour').first()
    current_hour = last_event.hour if last_event else 0

    cell = Cell.objects.filter(x=x, y=y).first()
    if not cell:
        return JsonResponse({'error': 'Cell not found'}, status=404)

    # Живые фито
    phyto_data = get_organism_data(cell.phyto, current_hour, "phyto")

    # Живые зоо
    zoo_data = get_organism_data(cell.zoo, current_hour, "zoo")

    alive_data = phyto_data + zoo_data

    # Мёртвые
    dead = DeadOrganism.objects.filter(x=x, y=y, eaten=False).only(
        'organism_type', 'trait', 'energy', 'cause', 'hour_of_death'
    )
    dead_data = []
    for d in dead:
        dead_data.append({
            'type': d.organism_type,
            'trait': d.trait,
            'energy': d.energy,
            'cause': d.cause,
            'hour': d.hour_of_death,
        })

    return JsonResponse({
        'terrain': cell.terrain,
        'oxygen': cell.oxygen,
        'co2': cell.co2,
        'organic': cell.organic,
        'salt': cell.salt,
        'alive_count': len(alive_data),
        'dead_count': len(dead_data),
        'alive': alive_data,
        'dead': dead_data,
    })


def world_summary(request):
    """API: сводка мира"""
    phyto_count = Phytoplankton.objects.filter(alive=True).count()
    zoo_count = Zooplankton.objects.filter(alive=True).count()
    dead_count = DeadOrganism.objects.filter(eaten=False).count()

    # По trait'ам фито
    phyto_by_trait = dict(
        Phytoplankton.objects.filter(alive=True)
        .values_list('trait')
        .annotate(count=Count('id'))
    )
    zoo_by_trait = dict(
        Zooplankton.objects.filter(alive=True)
        .values_list('trait')
        .annotate(count=Count('id'))
    )

    last_event = EventLog.objects.order_by('-hour').first()
    current_hour = last_event.hour if last_event else 0

    return JsonResponse({
        'phyto': phyto_count,
        'zoo': zoo_count,
        'dead': dead_count,
        'total': phyto_count + zoo_count,
        'phyto_by_trait': phyto_by_trait,
        'zoo_by_trait': zoo_by_trait,
        'hour': current_hour,
    })