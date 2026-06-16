from django.db.models import F, ExpressionWrapper, FloatField


def get_organism_data(qs, current_hour, type):
    qs_data = (
        qs.filter(alive=True)
        .annotate(
            age=ExpressionWrapper(
                current_hour - F("birth_hour"),
                output_field=FloatField()
            )
        )
        .values("id", "trait", "energy", "reserve", "age", "max_age")
    )
    data = [{"type": type, **item} for item in qs_data]

    return data