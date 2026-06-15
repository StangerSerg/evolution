import json

from django.shortcuts import render
from django.http import JsonResponse
from core.models import Cell, Organism, DeadOrganism, EventLog


def index(request):
    cells = Cell.objects.all().order_by('y', 'x')
    max_x = max(c.x for c in cells) + 1 if cells else 0
    max_y = max(c.y for c in cells) + 1 if cells else 0

    # Только количество организмов на клетку (быстро!)
    cell_counts = {}
    organisms = Organism.objects.filter(alive=True)
    for org in organisms.iterator():
        if org.cell:
            key = f"{org.cell.x},{org.cell.y}"
            cell_counts[key] = cell_counts.get(key, 0) + 1

    stats = {
        'total_microbes': organisms.filter(organism_type='microbe').count(),
        'total_plants': organisms.filter(organism_type='plant').count(),
        'total_fungi': organisms.filter(organism_type='fungi').count(),
        'total_worms': organisms.filter(organism_type='worm').count(),
        'total_tetrapods': organisms.filter(organism_type='tetrapod').count(),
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

    # Живые
    alive = Organism.objects.filter(cell=cell, alive=True).only(
        'id', 'trait', 'energy', 'birth_hour', 'max_age', 'behavior'
    )
    alive_data = []
    for org in alive:
        alive_data.append({
            'id': org.id,
            'trait': org.trait,
            'energy': org.energy,
            'age': current_hour - org.birth_hour,
            'max_age': org.max_age,
            'behavior': org.behavior,
        })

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
        'nutrients': cell.nutrients,
        'alive_count': len(alive_data),
        'dead_count': len(dead_data),
        'alive': alive_data,
        'dead': dead_data,
    })