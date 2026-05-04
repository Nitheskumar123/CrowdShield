from django.db import models
from django.utils import timezone
import math
import re
import json

class Venue(models.Model):
    name = models.CharField(max_length=200)
    location = models.CharField(max_length=300)
    capacity = models.IntegerField()
    created_at = models.DateTimeField(default=timezone.now)
    
    # Geographic coordinates - DMS format
    latitude_str = models.CharField(
        max_length=50, 
        default="0.0", 
        help_text='Format: 35°40\'17.8"N or decimal 35.6716'
    )
    longitude_str = models.CharField(
        max_length=50, 
        default="0.0", 
        help_text='Format: 139°42\'11.2"E or decimal 139.7031'
    )
    
    # These are calculated from DMS strings (not user-editable)
    latitude = models.FloatField(editable=False, default=0.0)
    longitude = models.FloatField(editable=False, default=0.0)
    
    def __str__(self):
        return self.name
    
    def save(self, *args, **kwargs):
        """Convert DMS string to Decimal before saving"""
        self.latitude = self.dms_to_decimal(self.latitude_str)
        self.longitude = self.dms_to_decimal(self.longitude_str)
        super().save(*args, **kwargs)
    
    def dms_to_decimal(self, dms_str):
        """Convert DMS format (35°40'17.8"N) to decimal (35.6716)"""
        try:
            # If it's already a decimal number, just return it
            return float(dms_str)
        except ValueError:
            # Use regex to find numbers
            parts = re.findall(r"(\d+\.?\d*)", dms_str)
            if len(parts) < 3:
                return 0.0
            
            degrees = float(parts[0])
            minutes = float(parts[1])
            seconds = float(parts[2])
            
            decimal = degrees + (minutes / 60) + (seconds / 3600)
            
            # If it's South or West, make it negative
            if 'S' in dms_str.upper() or 'W' in dms_str.upper():
                decimal *= -1
            return decimal


class Camera(models.Model):
    venue = models.ForeignKey(Venue, on_delete=models.CASCADE, related_name='cameras')
    name = models.CharField(max_length=100)
    location = models.CharField(max_length=200)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)
    
    # Camera installation position - DMS format (Degrees, Minutes, Seconds)
    # Format examples: 35°40'17.8"N or 139°42'11.2"E
    latitude_str = models.CharField(
        max_length=50, 
        default="0.0", 
        help_text='Format: 35°40\'17.8"N or decimal 35.6716'
    )
    longitude_str = models.CharField(
        max_length=50, 
        default="0.0", 
        help_text='Format: 139°42\'11.2"E or decimal 139.7031'
    )
    
    # These are calculated from DMS strings (not user-editable)
    latitude = models.FloatField(editable=False, default=0.0)
    longitude = models.FloatField(editable=False, default=0.0)
    
    # NEW: Camera viewing parameters
    viewing_angle = models.FloatField(default=90.0, help_text="Field of view in degrees (e.g., 90)")
    viewing_direction = models.FloatField(default=0.0, help_text="Direction camera is facing: 0=North, 90=East, 180=South, 270=West")
    coverage_radius = models.FloatField(default=50.0, help_text="Maximum viewing distance in meters")
    
    # NEW: Camera calibration (for density mapping)
    camera_height = models.FloatField(default=5.0, help_text="Camera height above ground in meters")
    camera_tilt = models.FloatField(default=30.0, help_text="Camera tilt angle from horizontal (degrees)")
    
    # NEW: Homography calibration fields
    is_calibrated = models.BooleanField(default=False, help_text="Has homography been calibrated?")
    calibration_date = models.DateTimeField(null=True, blank=True, help_text="When was calibration performed")
    
    # Store reference points as JSON
    # Format: [{"image_x": 100, "image_y": 200, "real_lat": 35.6716, "real_lng": 139.7031}, ...]
    reference_points = models.TextField(
        blank=True,
        default='[]',
        help_text='JSON array of calibration reference points'
    )
    
    # Store homography matrix as JSON (3x3 matrix flattened to 9 values)
    homography_matrix = models.TextField(
        blank=True,
        default='[]',
        help_text='Homography transformation matrix (3x3 flattened)'
    )
    
    # Reference frame for calibration (path to sample frame image)
    calibration_frame_path = models.CharField(
        max_length=500,
        blank=True,
        null=True,
        help_text='Path to frame used for calibration'
    )
    
    def __str__(self):
        return f"{self.name} - {self.venue.name}"
    
    def save(self, *args, **kwargs):
        """Convert DMS string to Decimal before saving"""
        self.latitude = self.dms_to_decimal(self.latitude_str)
        self.longitude = self.dms_to_decimal(self.longitude_str)
        super().save(*args, **kwargs)
    
    def dms_to_decimal(self, dms_str):
        """Convert DMS format (35°40'17.8"N) to decimal (35.6716)"""
        try:
            # If it's already a decimal number, just return it
            return float(dms_str)
        except ValueError:
            # Use regex to find numbers
            parts = re.findall(r"(\d+\.?\d*)", dms_str)
            if len(parts) < 3:
                return 0.0
            
            degrees = float(parts[0])
            minutes = float(parts[1])
            seconds = float(parts[2])
            
            decimal = degrees + (minutes / 60) + (seconds / 3600)
            
            # If it's South or West, make it negative
            if 'S' in dms_str.upper() or 'W' in dms_str.upper():
                decimal *= -1
            return decimal
    
    def get_latest_video(self):
        """Get most recent video from this camera"""
        return self.videos.filter(risk_calculated=True).order_by('-uploaded_at').first()
    
    def get_current_risk_level(self):
        """Get current risk level from latest video"""
        video = self.get_latest_video()
        return video.risk_level if video else 'UNKNOWN'
    
    def get_current_crowd_count(self):
        """Get current crowd count from latest video"""
        video = self.get_latest_video()
        return int(video.avg_crowd_count) if video else 0
    
    def get_coverage_polygon(self):
        """Calculate camera viewing area as polygon coordinates"""
        # Convert to radians
        angle_rad = math.radians(self.viewing_angle)
        direction_rad = math.radians(self.viewing_direction)
        
        # Start and end angles
        start_angle = direction_rad - (angle_rad / 2)
        end_angle = direction_rad + (angle_rad / 2)
        
        # Generate polygon points
        points = [(self.latitude, self.longitude)]  # Start at camera position
        
        # Create arc points
        num_points = 20
        for i in range(num_points + 1):
            angle = start_angle + (end_angle - start_angle) * (i / num_points)
            
            # Calculate point at coverage_radius distance
            # Approximate degrees (good enough for small areas)
            lat_offset = (self.coverage_radius / 111320) * math.cos(angle)
            lng_offset = (self.coverage_radius / (111320 * math.cos(math.radians(self.latitude)))) * math.sin(angle)
            
            point_lat = self.latitude + lat_offset
            point_lng = self.longitude + lng_offset
            points.append((point_lat, point_lng))
        
        points.append((self.latitude, self.longitude))  # Close polygon
        return points
    
    # Homography helper methods
    def get_reference_points(self):
        """Parse reference points from JSON"""
        try:
            return json.loads(self.reference_points)
        except:
            return []
    
    def set_reference_points(self, points):
        """Store reference points as JSON"""
        self.reference_points = json.dumps(points)
    
    def get_homography_matrix(self):
        """Parse homography matrix from JSON"""
        try:
            import numpy as np
            matrix_list = json.loads(self.homography_matrix)
            if len(matrix_list) == 9:
                # Reshape flattened array to 3x3 matrix
                return np.array(matrix_list).reshape(3, 3)
            return None
        except:
            return None
    
    def set_homography_matrix(self, matrix):
        """Store homography matrix as JSON"""
        import numpy as np
        # Flatten 3x3 matrix to list
        matrix_list = np.array(matrix).flatten().tolist()
        self.homography_matrix = json.dumps(matrix_list)


class VideoFeed(models.Model):
    camera = models.ForeignKey(Camera, on_delete=models.CASCADE, related_name='videos')
    video_file = models.FileField(upload_to='videos/')
    uploaded_at = models.DateTimeField(default=timezone.now)
    processed = models.BooleanField(default=False)
    frame_count = models.IntegerField(default=0)
    fps = models.FloatField(null=True, blank=True)
    duration = models.FloatField(null=True, blank=True)
    
    # NEW FIELDS for crowd prediction
    total_crowd_count = models.IntegerField(default=0)
    avg_crowd_count = models.FloatField(default=0.0)
    max_crowd_count = models.IntegerField(default=0)
    prediction_completed = models.BooleanField(default=False)
    
    # NEW: Risk assessment fields
    avg_risk_score = models.FloatField(default=0.0)
    max_risk_score = models.FloatField(default=0.0)
    risk_level = models.CharField(max_length=20, default='SAFE')
    risk_calculated = models.BooleanField(default=False)
    
    # NEW: Velocity and panic fields
    avg_velocity = models.FloatField(default=0.0, help_text="Average crowd velocity (m/s)")
    max_velocity = models.FloatField(default=0.0, help_text="Maximum velocity detected (m/s)")
    avg_panic_score = models.FloatField(default=0.0, help_text="Average panic score (0-100)")
    max_panic_score = models.FloatField(default=0.0, help_text="Maximum panic score")
    stampede_detected = models.BooleanField(default=False, help_text="True if stampede conditions detected")
    
    # NEW: Audio analysis fields
    has_audio = models.BooleanField(default=False, help_text="Does video contain audio track?")
    audio_analyzed = models.BooleanField(default=False, help_text="Has audio been analyzed?")
    avg_audio_panic_score = models.FloatField(default=0.0, help_text="Average audio panic score (0-100)")
    max_audio_panic_score = models.FloatField(default=0.0, help_text="Maximum audio panic detected")
    scream_detected = models.BooleanField(default=False, help_text="High-pitched screaming detected")
    chaos_audio_detected = models.BooleanField(default=False, help_text="Chaotic audio patterns detected")
    avg_audio_intensity = models.FloatField(default=0.0, help_text="Average audio volume/intensity (dB)")

    def __str__(self):
        return f"Video from {self.camera.name} at {self.uploaded_at}"
    
    def get_density_heatmap_data(self):
        """
        Generate heatmap data using homography if available
        Falls back to approximate method if camera not calibrated
        """
        frames = self.frames.filter(predicted=True).order_by('frame_number')
        if not frames.exists():
            return []

        camera = self.camera
        heatmap_points = []
        
        # Check if camera has homography calibration
        use_homography = camera.is_calibrated and camera.get_homography_matrix() is not None
        
        if use_homography:
            # Use accurate homography-based mapping
            from core.utils.homography_transformer import HomographyTransformer
            transformer = HomographyTransformer(camera)
            
            sample_frames = frames[::15]
            
            for frame in sample_frames:
                # Get density map points from frame
                # Note: This requires storing density map or recalculating
                # For now, approximate with distributed points
                intensity = min(frame.crowd_density, 5.0) / 5.0
                num_points = max(5, int(frame.crowd_count / 8))
                
                # Generate sample points across frame
                # In production, use actual density map pixels
                frame_width = 640  # Approximate - should get from actual frame
                frame_height = 480
                
                for i in range(num_points):
                    # Distribute points across frame
                    x = int((i % 10) * (frame_width / 10))
                    y = int((i // 10) * (frame_height / 10))
                    
                    # Transform to GPS
                    gps_coords = transformer.pixel_to_gps(x, y)
                    
                    if gps_coords:
                        heatmap_points.append({
                            'lat': gps_coords[0],
                            'lng': gps_coords[1],
                            'intensity': intensity
                        })
        else:
            # Fall back to approximate cone-based distribution
            sample_frames = frames[::15]
            
            for frame in sample_frames:
                intensity = min(frame.crowd_density, 5.0) / 5.0
                num_points = max(5, int(frame.crowd_count / 8))
                
                for i in range(num_points):
                    relative_x = (i / num_points) - 0.5
                    offset_angle = camera.viewing_angle * relative_x
                    target_heading = math.radians(camera.viewing_direction + offset_angle)
                    
                    depth_factor = (i % 10) / 10.0 
                    distance = camera.coverage_radius * (0.1 + (depth_factor * 0.8))
                    lat_offset = (distance / 111320) * math.cos(target_heading)
                    lng_offset = (distance / (111320 * math.cos(math.radians(camera.latitude)))) * math.sin(target_heading)
                    
                    heatmap_points.append({
                        'lat': camera.latitude + lat_offset,
                        'lng': camera.longitude + lng_offset,
                        'intensity': intensity
                    })
        
        return heatmap_points
    
    
    class Meta:
        ordering = ['-uploaded_at']

class ExtractedFrame(models.Model):
    video = models.ForeignKey(VideoFeed, on_delete=models.CASCADE, related_name='frames')
    frame_number = models.IntegerField()
    frame_path = models.CharField(max_length=500)
    extracted_at = models.DateTimeField(default=timezone.now)
    
    # NEW FIELDS for predictions
    crowd_count = models.IntegerField(default=0)
    density_map_path = models.CharField(max_length=500, blank=True, null=True)
    heatmap_path = models.CharField(max_length=500, blank=True, null=True)
    predicted = models.BooleanField(default=False)
    
    # NEW: Risk fields
    risk_score = models.FloatField(default=0.0)
    risk_level = models.CharField(max_length=20, default='SAFE')
    crowd_density = models.FloatField(default=0.0)
    
    # NEW: Velocity and movement fields
    avg_velocity = models.FloatField(default=0.0, help_text="Average velocity in m/s")
    max_velocity = models.FloatField(default=0.0, help_text="Maximum velocity in m/s")
    velocity_uniformity = models.FloatField(default=0.0, help_text="0-1: How uniform is movement (1=orderly, 0=chaos)")
    panic_score = models.FloatField(default=0.0, help_text="0-100: Panic indicator")
    movement_state = models.CharField(
        max_length=20,
        default='STATIONARY',
        help_text="STATIONARY, NORMAL_FLOW, RUSH, PANIC, STAMPEDE"
    )
    flow_map_path = models.CharField(max_length=500, blank=True, null=True, help_text="Path to optical flow visualization")
    
    # NEW: Audio fields (per frame)
    audio_panic_score = models.FloatField(default=0.0, help_text="Audio-based panic score for this frame's time segment")
    audio_intensity = models.FloatField(default=0.0, help_text="Audio intensity (dB) during this frame")
    has_scream = models.BooleanField(default=False, help_text="Scream detected in this time segment")
    
    def __str__(self):
        return f"Frame {self.frame_number} from {self.video}"
    
    def get_stampede_status(self):
        """Determine if this frame shows stampede conditions"""
        # CRITICAL: High density + High velocity + Low uniformity = STAMPEDE
        if (self.crowd_density > 2.5 and 
            self.avg_velocity > 4.0 and 
            self.velocity_uniformity < 0.3):
            return True
        
        # CRITICAL: Very high panic score
        if self.panic_score > 80:
            return True
        
        return False
    
    class Meta:
        ordering = ['frame_number']
