from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('upload/', views.upload_video, name='upload_video'),
    path('video/<int:video_id>/', views.video_detail, name='video_detail'),
    path('video/<int:video_id>/risk/', views.risk_dashboard, name='risk_dashboard'),
    path('video/<int:video_id>/monitor/', views.live_monitor, name='live_monitor'),
    path('map/', views.map_view, name='map_view'),
    path('map/venue/<int:venue_id>/', views.map_view, name='map_view_venue'),
    path('api/camera/<int:camera_id>/', views.camera_data_api, name='camera_data_api'),
    
    # Calibration URLs
    path('calibration/', views.camera_list_calibration, name='camera_list_calibration'),
    path('calibration/camera/<int:camera_id>/', views.calibrate_camera, name='calibrate_camera'),
    path('calibration/camera/<int:camera_id>/save/', views.save_calibration, name='save_calibration'),
    path('calibration/camera/<int:camera_id>/test/', views.test_calibration, name='test_calibration'),
]
