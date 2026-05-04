from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db.models import Avg, Max, Count, Q
from django.http import JsonResponse
from django.utils import timezone
from .models import VideoFeed, Camera, ExtractedFrame, Venue
from .utils.homography_transformer import HomographyTransformer
import json
import os
from django.conf import settings

def home(request):
    videos = VideoFeed.objects.all()
    context = {
        'videos': videos
    }
    return render(request, 'core/home.html', context)

def upload_video(request):
    cameras = Camera.objects.filter(is_active=True)
    
    if request.method == 'POST':
        camera_id = request.POST.get('camera')
        video_file = request.FILES.get('video_file')
        
        if camera_id and video_file:
            try:
                camera = Camera.objects.get(id=camera_id)
                video = VideoFeed.objects.create(
                    camera=camera,
                    video_file=video_file
                )
                messages.success(request, f'Video uploaded successfully for {camera.name}!')
                return redirect('home')
            except Camera.DoesNotExist:
                messages.error(request, 'Selected camera does not exist.')
        else:
            messages.error(request, 'Please select a camera and video file.')
    
    context = {
        'cameras': cameras
    }
    return render(request, 'core/upload.html', context)

def video_detail(request, video_id):
    video = get_object_or_404(VideoFeed, id=video_id)
    frames = ExtractedFrame.objects.filter(video=video)
    
    context = {
        'video': video,
        'frames': frames,
        'frame_count': frames.count()
    }
    return render(request, 'core/video_detail.html', context)

def risk_dashboard(request, video_id):
    video = get_object_or_404(VideoFeed, id=video_id)
    
    if not video.risk_calculated:
        messages.warning(request, 'Risk scores not calculated yet. Run the calculate_risk command.')
        return redirect('video_detail', video_id=video_id)
    
    frames = ExtractedFrame.objects.filter(video=video).order_by('frame_number')
    
    # Calculate statistics
    risk_distribution = {
        'SAFE': frames.filter(risk_level='SAFE').count(),
        'CAUTION': frames.filter(risk_level='CAUTION').count(),
        'DANGER': frames.filter(risk_level='DANGER').count(),
        'CRITICAL': frames.filter(risk_level='CRITICAL').count()
    }
    
    # Prepare data for chart
    chart_data = {
        'frame_numbers': [f.frame_number for f in frames],
        'risk_scores': [float(f.risk_score) for f in frames],
        'crowd_counts': [f.crowd_count for f in frames],
        'densities': [float(f.crowd_density) for f in frames]
    }
    
    # Find critical moments
    critical_frames = frames.filter(Q(risk_level='CRITICAL') | Q(risk_level='DANGER')).order_by('-risk_score')[:5]
    
    context = {
        'video': video,
        'frames': frames,
        'risk_distribution': risk_distribution,
        'chart_data_json': json.dumps(chart_data),
        'critical_frames': critical_frames,
        'total_frames': frames.count()
    }
    return render(request, 'core/risk_dashboard.html', context)


def live_monitor(request, video_id):
    """Real-time monitoring page with WebSocket connection"""
    video = get_object_or_404(VideoFeed, id=video_id)
    
    context = {
        'video': video,
        'video_id': video_id
    }
    return render(request, 'core/live_monitor.html', context)
# UPDATED - Map view with coverage polygons and heatmap
def map_view(request, venue_id=None):
    """Interactive map showing camera coverage and density heatmap"""
    
    if venue_id:
        venue = get_object_or_404(Venue, id=venue_id)
        cameras = Camera.objects.filter(venue=venue, is_active=True)
    else:
        venues = Venue.objects.all()
        if venues.count() == 1:
            return redirect('map_view_venue', venue_id=venues.first().id)
        venue = None
        cameras = Camera.objects.filter(is_active=True)
    
    # Prepare camera data with coverage polygons
    camera_data = []
    all_heatmap_points = []
    
    for camera in cameras:
        latest_video = camera.get_latest_video()
        
        # Get coverage polygon
        coverage_polygon = camera.get_coverage_polygon()
        
        camera_info = {
            'id': camera.id,
            'name': camera.name,
            'location': camera.location,
            'latitude': float(camera.latitude),
            'longitude': float(camera.longitude),
            'risk_level': camera.get_current_risk_level(),
            'crowd_count': camera.get_current_crowd_count(),
            'video_id': latest_video.id if latest_video else None,
            'has_data': latest_video is not None,
            'coverage_polygon': coverage_polygon,
            'viewing_angle': float(camera.viewing_angle),
            'viewing_direction': float(camera.viewing_direction),
            'coverage_radius': float(camera.coverage_radius)
        }
        camera_data.append(camera_info)
        
        # Get heatmap data from latest video
        if latest_video:
            heatmap_points = latest_video.get_density_heatmap_data()
            all_heatmap_points.extend(heatmap_points)
    
    # Get venue center coordinates
    if venue:
        center_lat = float(venue.latitude)
        center_lng = float(venue.longitude)
    elif cameras.exists():
        # Force the center to be the first camera's precise location
        first_cam = cameras.first()
        center_lat = float(first_cam.latitude)
        center_lng = float(first_cam.longitude)
    else:
        center_lat = 12.9692  # Default to Vellore
        center_lng = 79.1559
    
    # Set a very low initial zoom level - starts zoomed out (Country/Continent level)
    zoom_level = 3
    
    context = {
        'venue': venue,
        'cameras': cameras,
        'camera_data_json': json.dumps(camera_data),
        'heatmap_data_json': json.dumps(all_heatmap_points),
        'center_lat': center_lat,
        'center_lng': center_lng,
        'zoom_level': zoom_level
    }
    
    return render(request, 'core/map_view.html', context)

def camera_data_api(request, camera_id):
    """API endpoint to get current camera data"""
    camera = get_object_or_404(Camera, id=camera_id)
    latest_video = camera.get_latest_video()
    
    data = {
        'id': camera.id,
        'name': camera.name,
        'location': camera.location,
        'latitude': float(camera.latitude),
        'longitude': float(camera.longitude),
        'risk_level': camera.get_current_risk_level(),
        'crowd_count': camera.get_current_crowd_count(),
        'video_id': latest_video.id if latest_video else None,
        'has_data': latest_video is not None,
        'avg_risk_score': float(latest_video.avg_risk_score) if latest_video else 0,
        'max_risk_score': float(latest_video.max_risk_score) if latest_video else 0,
        'viewing_angle': float(camera.viewing_angle),
        'viewing_direction': float(camera.viewing_direction),
        'coverage_radius': float(camera.coverage_radius),
        'coverage_polygon': camera.get_coverage_polygon(),
        'heatmap_data': latest_video.get_density_heatmap_data() if latest_video else []
    }
    
    return JsonResponse(data)


# NEW: Calibration views
def camera_list_calibration(request):
    """List all cameras with calibration status"""
    cameras = Camera.objects.all()
    
    context = {
        'cameras': cameras
    }
    return render(request, 'core/camera_list_calibration.html', context)


def calibrate_camera(request, camera_id):
    """
    Calibration interface for a specific camera
    Allows user to click 4 reference points and enter GPS coordinates
    """
    camera = get_object_or_404(Camera, id=camera_id)
    
    # Get a sample frame from latest video for calibration
    latest_video = camera.videos.filter(processed=True).order_by('-uploaded_at').first()
    
    if not latest_video:
        messages.error(request, 'No processed video available. Upload and process a video first.')
        return redirect('home')
    
    # Get first frame from video
    sample_frame = latest_video.frames.first()
    
    if not sample_frame:
        messages.error(request, 'No frames available for calibration.')
        return redirect('home')
    
    # Store frame path for calibration
    frame_path = sample_frame.frame_path
    frame_url = f"/media/{frame_path}"
    
    context = {
        'camera': camera,
        'frame_url': frame_url,
        'frame_path': frame_path,
        'existing_points': camera.get_reference_points() if camera.is_calibrated else []
    }
    
    return render(request, 'core/calibrate_camera.html', context)


def save_calibration(request, camera_id):
    """
    Save calibration data (AJAX endpoint)
    Receives reference points and calculates homography matrix
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'POST required'})
    
    camera = get_object_or_404(Camera, id=camera_id)
    
    try:
        data = json.loads(request.body)
        reference_points = data.get('reference_points', [])
        frame_path = data.get('frame_path', '')
        
        if len(reference_points) < 4:
            return JsonResponse({
                'success': False,
                'error': 'At least 4 reference points required'
            })
        
        # Extract image points and real GPS points
        image_points = []
        real_points = []
        
        for point in reference_points:
            image_points.append([point['image_x'], point['image_y']])
            # Note: OpenCV expects (x, y) where x=longitude, y=latitude
            real_points.append([point['real_lng'], point['real_lat']])
        
        # Calculate homography matrix
        H = HomographyTransformer.calculate_homography(image_points, real_points)
        
        if H is None:
            return JsonResponse({
                'success': False,
                'error': 'Failed to calculate homography. Check your reference points.'
            })
        
        # Save to camera
        camera.set_reference_points(reference_points)
        camera.set_homography_matrix(H)
        camera.calibration_frame_path = frame_path
        camera.is_calibrated = True
        camera.calibration_date = timezone.now()
        camera.save()
        
        return JsonResponse({
            'success': True,
            'message': f'Camera {camera.name} calibrated successfully!',
            'calibration_date': camera.calibration_date.strftime('%Y-%m-%d %H:%M')
        })
    
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        })


def test_calibration(request, camera_id):
    """
    Test calibration by transforming a point
    """
    camera = get_object_or_404(Camera, id=camera_id)
    
    if not camera.is_calibrated:
        return JsonResponse({
            'success': False,
            'error': 'Camera not calibrated yet'
        })
    
    # Get test point from request
    x = int(request.GET.get('x', 0))
    y = int(request.GET.get('y', 0))
    
    transformer = HomographyTransformer(camera)
    gps_coords = transformer.pixel_to_gps(x, y)
    
    if gps_coords:
        # FIX: Explicitly convert numpy.float32 to standard python float
        return JsonResponse({
            'success': True,
            'pixel': {'x': x, 'y': y},
            'gps': {
                'lat': float(gps_coords[0]), 
                'lng': float(gps_coords[1])
            },
            'pixel_to_meter_ratio': float(transformer.calculate_pixel_to_meter_ratio(x, y))
        })
    else:
        return JsonResponse({
            'success': False,
            'error': 'Transformation failed'
        })