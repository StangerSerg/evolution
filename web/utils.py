from django.db.models import F, ExpressionWrapper, FloatField


def get_organism_data(qs, current_hour, org_type):
    """Возвращает список словарей с данными организмов"""
    qs = qs.filter(alive=True).annotate(
        age=ExpressionWrapper(
            current_hour - F("birth_hour"),
            output_field=FloatField()
        )
    )

    if org_type == "zoo":
        data = list(qs.values('id', 'trait', 'energy', 'age', 'max_age'))
        for item in data:
            item['type'] = 'zoo'

        # Паразиты: отдельный запрос
        parasite_qs = qs.filter(trait=23).values_list(
            'id',
            'parasite_target_phyto__id',
            'parasite_target_zoo__id',
            'parasite_target_phyto__energy',
            'parasite_target_zoo__energy'
        )
        # Строим словарь {org_id: (phyto_id, zoo_id, phyto_energy, zoo_energy)}
        parasite_map = {
            row[0]: (row[1], row[2], row[3], row[4])
            for row in parasite_qs
        }

        for item in data:
            if item['trait'] == 23 and item['id'] in parasite_map:
                targets = parasite_map[item['id']]
                if targets[0]:  # phyto target
                    item['parasite_target_type'] = 'phyto'
                    item['parasite_target_id'] = targets[0]
                    item['parasite_target_energy'] = targets[2]
                elif targets[1]:  # zoo target
                    item['parasite_target_type'] = 'zoo'
                    item['parasite_target_id'] = targets[1]
                    item['parasite_target_energy'] = targets[3]

        return data
    else:
        data = list(qs.values('id', 'trait', 'energy', 'reserve', 'age', 'max_age'))
        for item in data:
            item['type'] = 'phyto'
        return data

def build_counts(queryset, cell_positions):
    result = {}
    for item in queryset:
        pos = cell_positions.get(item["cell_id"])
        if pos:
            key = f"{pos[0]},{pos[1]}"
            result[key] = item["count"]
    return result