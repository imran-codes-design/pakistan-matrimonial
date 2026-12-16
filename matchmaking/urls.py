from django.urls import path
from . import views
app_name = 'matchmaking'
urlpatterns = [
    path('', views.browse_matches, name='browse'),
    path('profile/<int:pk>/', views.profile_detail, name='profile_detail'),
    path('profile/<int:pk>/interest/', views.send_interest, name='send_interest'),
    path('interests/<int:pk>/respond/', views.respond_to_interest, name='respond_interest'),
    path('interests/received/', views.received_interests, name='received_interests'),
    path('interests/sent/', views.sent_interests, name='sent_interests'),
]
