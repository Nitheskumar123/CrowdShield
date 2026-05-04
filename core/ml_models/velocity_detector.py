"""Velocity Detection using Optical Flow
Detects crowd movement speed, direction, and panic states"""

import cv2
import numpy as np
import os
from django.conf import settings


class VelocityDetector:
    """Detects crowd velocity and panic states using Optical Flow"""
    
    # Movement state thresholds (meters/second)
    VELOCITY_THRESHOLDS = {
        'STATIONARY': 0.5,      # < 0.5 m/s (standing/very slow)
        'NORMAL_FLOW': 2.0,     # 0.5-2 m/s (walking)
        'RUSH': 4.0,            # 2-4 m/s (fast walking/jogging)
        'PANIC': 6.0,           # 4-6 m/s (running)
        'STAMPEDE': 6.0         # > 6 m/s (full sprint/panic)
    }
    
    # Panic detection thresholds
    PANIC_UNIFORMITY_THRESHOLD = 0.4  # Below this = chaotic movement
    PANIC_SPEED_VARIANCE_THRESHOLD = 2.0  # High variance = panic
    
    def __init__(self, fps=30, pixel_to_meter_ratio=0.05):
        """
        Initialize velocity detector
        
        Args:
            fps: Video frames per second
            pixel_to_meter_ratio: How many meters per pixel (camera dependent)
        
        ⚠️ IMPORTANT - Perspective Limitation:
        This implementation uses a constant pixel_to_meter_ratio for all crowd members.
        In reality, the ratio varies with distance from camera:
        - Front of crowd (near camera): 1 pixel ≈ 1 cm (people look large/fast)
        - Back of crowd (far away): 1 pixel ≈ 20 cm (people look small/slow)
        
        This causes a back-of-crowd person running at 4 m/s to appear as walking (2 pixels/frame)
        while a front-of-crowd person walking at 1 m/s appears running (50 pixels/frame).
        
        FIX: Phase 7A will implement Homography transformation to correct for perspective
        distortion based on camera calibration (height, tilt, viewing angle).
        """
        self.fps = fps
        self.pixel_to_meter_ratio = pixel_to_meter_ratio
        self.prev_frame = None
    
    def calculate_optical_flow(self, current_frame, prev_frame):
        """
        Calculate optical flow between two frames using Farneback method
        
        Args:
            current_frame: Current frame (grayscale)
            prev_frame: Previous frame (grayscale)
        
        Returns:
            flow: Optical flow field (height, width, 2) - (dx, dy) vectors
        """
        # Farneback Optical Flow - dense optical flow
        flow = cv2.calcOpticalFlowFarneback(
            prev_frame, 
            current_frame,
            None,
            pyr_scale=0.5,      # Pyramid scale
            levels=3,           # Number of pyramid layers
            winsize=15,         # Averaging window size
            iterations=3,       # Iterations at each pyramid level
            poly_n=5,           # Size of pixel neighborhood
            poly_sigma=1.2,     # Standard deviation
            flags=0
        )
        
        return flow
    
    def flow_to_velocity(self, flow):
        """
        Convert optical flow vectors to velocity in m/s
        
        Args:
            flow: Optical flow field (height, width, 2)
        
        Returns:
            velocity_magnitude: Speed at each pixel (m/s)
            velocity_angle: Direction at each pixel (degrees)
        """
        # Calculate magnitude and angle
        magnitude, angle = cv2.cartToPolar(flow[..., 0], flow[..., 1])
        
        # Convert pixels/frame to meters/second
        # magnitude is in pixels per frame
        # velocity = (pixels/frame) * (meters/pixel) * (frames/second)
        velocity_magnitude = magnitude * self.pixel_to_meter_ratio * self.fps
        
        # Convert angle from radians to degrees
        velocity_angle = np.degrees(angle)
        
        return velocity_magnitude, velocity_angle
    
    def analyze_movement(self, velocity_magnitude, velocity_angle):
        """
        Analyze movement patterns to detect panic and chaos
        
        Args:
            velocity_magnitude: Speed at each pixel (m/s)
            velocity_angle: Direction at each pixel (degrees)
        
        Returns:
            dict with movement analysis
        """
        # Filter out very low velocities (noise)
        moving_mask = velocity_magnitude > 0.2
        
        if not moving_mask.any():
            return {
                'avg_velocity': 0.0,
                'max_velocity': 0.0,
                'velocity_std': 0.0,
                'uniformity': 1.0,
                'panic_score': 0.0,
                'movement_state': 'STATIONARY'
            }
        
        # Calculate statistics on moving regions only
        moving_velocities = velocity_magnitude[moving_mask]
        moving_angles = velocity_angle[moving_mask]
        
        avg_velocity = float(np.mean(moving_velocities))
        max_velocity = float(np.max(moving_velocities))
        velocity_std = float(np.std(moving_velocities))
        
        # Calculate directional uniformity (0-1)
        # High uniformity = everyone moving same direction (orderly)
        # Low uniformity = random directions (chaos/panic)
        
        # Convert angles to unit vectors
        angle_rad = np.radians(moving_angles)
        cos_angles = np.cos(angle_rad)
        sin_angles = np.sin(angle_rad)
        
        # Average direction vector
        avg_cos = np.mean(cos_angles)
        avg_sin = np.mean(sin_angles)
        
        # Uniformity = length of average vector (max 1.0)
        uniformity = float(np.sqrt(avg_cos**2 + avg_sin**2))
        
        # Calculate panic score (0-100)
        panic_score = self._calculate_panic_score(
            avg_velocity, 
            max_velocity, 
            velocity_std, 
            uniformity
        )
        
        # Determine movement state
        movement_state = self._classify_movement_state(
            avg_velocity, 
            uniformity, 
            panic_score
        )
        
        return {
            'avg_velocity': avg_velocity,
            'max_velocity': max_velocity,
            'velocity_std': velocity_std,
            'uniformity': uniformity,
            'panic_score': panic_score,
            'movement_state': movement_state
        }
    
    def _calculate_panic_score(self, avg_vel, max_vel, vel_std, uniformity):
        """
        Calculate panic score based on movement characteristics
        
        Score components:
        - High speed = higher panic
        - High variance = higher panic
        - Low uniformity (chaos) = higher panic
        
        Returns:
            float: Panic score (0-100)
        """
        score = 0.0
        
        # Component 1: Speed-based panic (0-40 points)
        if avg_vel > self.VELOCITY_THRESHOLDS['PANIC']:
            score += 40
        elif avg_vel > self.VELOCITY_THRESHOLDS['RUSH']:
            ratio = (avg_vel - self.VELOCITY_THRESHOLDS['RUSH']) / \
                    (self.VELOCITY_THRESHOLDS['PANIC'] - self.VELOCITY_THRESHOLDS['RUSH'])
            score += ratio * 40
        
        # Component 2: Chaos-based panic (0-40 points)
        # Low uniformity = high chaos
        chaos_score = (1.0 - uniformity) * 40
        score += chaos_score
        
        # Component 3: Variance-based panic (0-20 points)
        # High speed variance = inconsistent movement (panic)
        if vel_std > self.PANIC_SPEED_VARIANCE_THRESHOLD:
            score += 20
        else:
            variance_ratio = vel_std / self.PANIC_SPEED_VARIANCE_THRESHOLD
            score += variance_ratio * 20
        
        return min(score, 100.0)
    
    def _classify_movement_state(self, avg_vel, uniformity, panic_score):
        """
        Classify overall movement state
        
        Returns:
            str: Movement state classification
        """
        # STAMPEDE: High speed + chaos OR very high panic
        if (avg_vel > self.VELOCITY_THRESHOLDS['PANIC'] and 
            uniformity < self.PANIC_UNIFORMITY_THRESHOLD) or panic_score > 80:
            return 'STAMPEDE'
        
        # PANIC: High speed OR moderate chaos
        if avg_vel > self.VELOCITY_THRESHOLDS['PANIC'] or \
           (avg_vel > self.VELOCITY_THRESHOLDS['RUSH'] and uniformity < 0.5):
            return 'PANIC'
        
        # RUSH: Fast movement, mostly uniform
        if avg_vel > self.VELOCITY_THRESHOLDS['RUSH']:
            return 'RUSH'
        
        # NORMAL_FLOW: Walking speed
        if avg_vel > self.VELOCITY_THRESHOLDS['STATIONARY']:
            return 'NORMAL_FLOW'
        
        # STATIONARY: Very slow or no movement
        return 'STATIONARY'
    
    def process_frame_pair(self, current_frame_path, prev_frame_path):
        """
        Process two consecutive frames to detect velocity
        
        Args:
            current_frame_path: Path to current frame
            prev_frame_path: Path to previous frame
        
        Returns:
            dict: Velocity analysis results
        """
        # Load frames
        current = cv2.imread(current_frame_path)
        prev = cv2.imread(prev_frame_path)
        
        if current is None or prev is None:
            return None
        
        # --- OPTIMIZATION: Resize frames for faster processing ---
        # REASON: cv2.calcOpticalFlowFarneback is CPU-intensive. Processing 1080p or 4K
        # video frame-by-frame would result in ~1 frame/second. Optical flow doesn't need
        # high resolution to detect movement direction - we only need to track motion vectors.
        #
        # APPROACH: Downscale to max 640px width before optical flow calculation.
        # This maintains motion detection accuracy while running at 30+ fps.
        height, width = current.shape[:2]
        scale_factor = 1.0
        if width > 640:
            scale_factor = 640 / width
            new_width = 640
            new_height = int(height * scale_factor)
            current = cv2.resize(current, (new_width, new_height), interpolation=cv2.INTER_LINEAR)
            prev = cv2.resize(prev, (new_width, new_height), interpolation=cv2.INTER_LINEAR)
        # --- END OPTIMIZATION ---
        
        # Convert to grayscale
        current_gray = cv2.cvtColor(current, cv2.COLOR_BGR2GRAY)
        prev_gray = cv2.cvtColor(prev, cv2.COLOR_BGR2GRAY)
        
        # Calculate optical flow
        flow = self.calculate_optical_flow(current_gray, prev_gray)
        
        # --- ADJUSTMENT: Compensate for frame resizing ---
        # When we resize the frame, pixel distances shrink proportionally.
        # If we resize by 0.5x (640/1280), pixels appear to move half as far.
        # We must divide the pixel_to_meter_ratio by the scale_factor to compensate.
        # Example: If pixel_to_meter=0.05 and scale=0.5, adjusted ratio = 0.05/0.5 = 0.1
        # This ensures velocity calculations remain accurate after resizing.
        original_ratio = self.pixel_to_meter_ratio
        self.pixel_to_meter_ratio = original_ratio / scale_factor if scale_factor > 0 else original_ratio
        
        # Convert to velocity (now with adjusted pixel_to_meter_ratio)
        velocity_mag, velocity_ang = self.flow_to_velocity(flow)
        
        # Reset ratio for next frame pair
        self.pixel_to_meter_ratio = original_ratio
        # --- END ADJUSTMENT ---
        
        # Analyze movement
        analysis = self.analyze_movement(velocity_mag, velocity_ang)
        
        return analysis
    
    def visualize_flow(self, flow, save_path=None):
        """
        Create visualization of optical flow
        
        Args:
            flow: Optical flow field
            save_path: Optional path to save visualization
        
        Returns:
            flow_rgb: RGB visualization of flow
        """
        # Create HSV image
        h, w = flow.shape[:2]
        hsv = np.zeros((h, w, 3), dtype=np.uint8)
        
        # Calculate magnitude and angle
        mag, ang = cv2.cartToPolar(flow[..., 0], flow[..., 1])
        
        # Set hue based on angle (direction)
        hsv[..., 0] = ang * 180 / np.pi / 2
        
        # Set value based on magnitude (speed)
        hsv[..., 2] = cv2.normalize(mag, None, 0, 255, cv2.NORM_MINMAX)
        
        # Set saturation to max
        hsv[..., 1] = 255
        
        # Convert to RGB
        flow_rgb = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
        
        if save_path:
            cv2.imwrite(save_path, flow_rgb)
        
        return flow_rgb
