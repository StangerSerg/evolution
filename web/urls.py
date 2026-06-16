from django.urls import path
from . import views

urlpatterns = [
    path('', views.index, name='index'),
    path('api/cell/<int:x>/<int:y>/', views.cell_detail, name='cell_detail'),
    path('api/summary/', views.world_summary, name='world_summary'),
]