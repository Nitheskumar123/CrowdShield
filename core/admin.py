from django.contrib import admin
from .models import Venue, Camera, VideoFeed, ExtractedFrame


@admin.register(Venue)
class VenueAdmin(admin.ModelAdmin):
    list_display = ['name', 'location', 'capacity', 'latitude_str', 'longitude_str', 'created_at']
    search_fields = ['name', 'location']


@admin.register(Camera)
class CameraAdmin(admin.ModelAdmin):
    list_display = [
        'name', 'venue', 'location', 'is_active', 
        'is_calibrated', 'viewing_direction', 'coverage_radius'
    ]
    list_filter = ['venue', 'is_active', 'is_calibrated']
    search_fields = ['name', 'location']


@admin.register(VideoFeed)
class VideoFeedAdmin(admin.ModelAdmin):
    list_display = [
        'camera', 'uploaded_at', 'processed', 'frame_count',
        'risk_level', 'avg_crowd_count', 'avg_velocity',
        'has_audio', 'scream_detected', 'stampede_detected'
    ]
    list_filter = ['processed', 'risk_level', 'stampede_detected', 'has_audio', 'scream_detected', 'camera']
    date_hierarchy = 'uploaded_at'
    readonly_fields = [
        'uploaded_at', 'frame_count', 'total_crowd_count', 'avg_crowd_count',
        'max_crowd_count', 'avg_velocity', 'max_velocity', 'avg_panic_score',
        'max_panic_score', 'stampede_detected',
        'has_audio', 'audio_analyzed', 'avg_audio_panic_score', 'max_audio_panic_score',
        'scream_detected', 'chaos_audio_detected'
    ]
    
    fieldsets = (
        ('Video Info', {
            'fields': ('camera', 'video_file', 'uploaded_at')
        }),
        ('Processing Status', {
            'fields': ('processed', 'prediction_completed', 'risk_calculated', 'frame_count', 'fps', 'duration')
        }),
        ('Crowd Statistics', {
            'fields': ('total_crowd_count', 'avg_crowd_count', 'max_crowd_count')
        }),
        ('Velocity & Movement', {
            'fields': ('avg_velocity', 'max_velocity', 'avg_panic_score', 'max_panic_score')
        }),
        ('Audio Analysis', {
            'fields': (
                'has_audio', 'audio_analyzed',
                'avg_audio_panic_score', 'max_audio_panic_score',
                'scream_detected', 'chaos_audio_detected', 'avg_audio_intensity'
            )
        }),
        ('Risk Assessment', {
            'fields': ('avg_risk_score', 'max_risk_score', 'risk_level', 'stampede_detected')
        }),
    )


@admin.register(ExtractedFrame)
class ExtractedFrameAdmin(admin.ModelAdmin):
    list_display = [
        'video', 'frame_number', 'crowd_count', 'avg_velocity',
        'movement_state', 'panic_score', 'audio_panic_score',
        'has_scream', 'risk_level', 'risk_score'
    ]
    list_filter = ['risk_level', 'movement_state', 'has_scream', 'video']
    search_fields = ['video__camera__name']
    
    fieldsets = (
        ('Frame Info', {
            'fields': ('video', 'frame_number', 'frame_path', 'extracted_at')
        }),
        ('Crowd Density', {
            'fields': ('crowd_count', 'crowd_density', 'density_map_path', 'heatmap_path')
        }),
        ('Velocity & Movement', {
            'fields': ('avg_velocity', 'max_velocity', 'velocity_uniformity', 'movement_state', 'flow_map_path')
        }),
        ('Visual Panic', {
            'fields': ('panic_score',)
        }),
        ('Audio Analysis', {
            'fields': ('audio_panic_score', 'audio_intensity', 'has_scream')
        }),
        ('Risk Assessment', {
            'fields': ('risk_score', 'risk_level')
        }),
    )
