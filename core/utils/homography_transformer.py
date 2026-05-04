"""
Homography Transformer
Converts camera pixel coordinates to real-world GPS coordinates.
Uses float64 precision to ensure accurate GPS distance calculations.
"""
import cv2
import numpy as np

class HomographyTransformer:
    """
    Handles transformation between camera image coordinates and GPS coordinates
    using homography matrices.
    """
    
    def __init__(self, camera):
        """
        Initialize transformer with camera object.
        
        Args:
            camera: Camera model instance with calibration data
        """
        self.camera = camera
        self.homography_matrix = self._get_matrix()
        self.is_calibrated = self.camera.is_calibrated and self.homography_matrix is not None

    def _get_matrix(self):
        """Helper to get matrix as float64"""
        matrix = self.camera.get_homography_matrix()
        if matrix is not None:
            return np.array(matrix, dtype=np.float64)
        return None
    
    def pixel_to_gps(self, x, y):
        """
        Transform pixel coordinates to GPS coordinates.
        
        Args:
            x: Pixel x coordinate (column)
            y: Pixel y coordinate (row)
            
        Returns:
            tuple: (latitude, longitude) as standard python floats
        """
        if not self.is_calibrated:
            return None
        
        # Create point in homogeneous coordinates with 64-bit precision
        # Input shape must be (1, 1, 2) for perspectiveTransform
        point = np.array([[[x, y]]], dtype=np.float64)
        
        try:
            # Apply homography transformation
            transformed = cv2.perspectiveTransform(point, self.homography_matrix)
            
            # Extract transformed coordinates
            # Our calibration maps: Image X -> Lng, Image Y -> Lat
            real_x = transformed[0][0][0]
            real_y = transformed[0][0][1]
            
            # Return as standard python floats to prevent JSON errors
            return (float(real_y), float(real_x))
        except Exception:
            return None
    
    def gps_to_pixel(self, lat, lng):
        """
        Transform GPS coordinates to pixel coordinates (inverse).
        
        Args:
            lat: Latitude
            lng: Longitude
        
        Returns:
            tuple: (x, y) pixel coordinates or None
        """
        if not self.is_calibrated:
            return None
        
        try:
            # Calculate inverse homography
            inv_homography = np.linalg.inv(self.homography_matrix)
            
            # Create point (lng, lat) - Note the order!
            point = np.array([[[lng, lat]]], dtype=np.float64)
            
            # Apply inverse transformation
            transformed = cv2.perspectiveTransform(point, inv_homography)
            
            x = int(transformed[0][0][0])
            y = int(transformed[0][0][1])
            
            return (x, y)
        except Exception:
            return None
    
    def calculate_pixel_to_meter_ratio(self, x, y):
        """
        Calculate pixel-to-meter ratio at specific point in image.
        This varies with depth due to perspective.
        
        Args:
            x: Pixel x coordinate
            y: Pixel y coordinate
        
        Returns:
            float: Meters per pixel at this location
        """
        if not self.is_calibrated:
            return 0.05  # Default fallback
        
        # 1. Get GPS for current pixel
        center = self.pixel_to_gps(x, y)
        
        # 2. Get GPS for a pixel 10 units away (for better float precision)
        # Using 10 pixels helps avoid "distance is 0" errors with very small GPS deltas
        right = self.pixel_to_gps(x + 10, y)
        
        if center is None or right is None:
            return 0.05
        
        # 3. Calculate distance in meters
        distance_meters = self._haversine_distance(
            center[0], center[1],
            right[0], right[1]
        )
        
        # 4. Normalize back to 1 pixel (divide by the 10 pixel gap)
        ratio = distance_meters / 10.0
        
        # Sanity check: If ratio is 0 or infinite, return default
        if ratio <= 0 or ratio > 100:
            return 0.05
            
        return float(ratio)
    
    def _haversine_distance(self, lat1, lon1, lat2, lon2):
        """
        Calculate distance between two GPS points in meters using Haversine formula.
        Uses 64-bit precision math.
        
        Args:
            lat1, lon1: First point
            lat2, lon2: Second point
        
        Returns:
            float: Distance in meters
        """
        R = 6371000.0  # Earth radius in meters
        
        # Convert degrees to radians (float64)
        phi1 = np.radians(lat1, dtype=np.float64)
        phi2 = np.radians(lat2, dtype=np.float64)
        delta_phi = np.radians(lat2 - lat1, dtype=np.float64)
        delta_lambda = np.radians(lon2 - lon1, dtype=np.float64)
        
        # Haversine formula
        a = np.sin(delta_phi/2)**2 + \
            np.cos(phi1) * np.cos(phi2) * np.sin(delta_lambda/2)**2
        
        # Safety clamp for numerical stability
        a = np.clip(a, 0.0, 1.0)
        
        c = 2.0 * np.arctan2(np.sqrt(a), np.sqrt(1.0 - a))
        
        return float(R * c)
    
    @staticmethod
    def calculate_homography(image_points, real_points):
        """
        Calculate homography matrix from reference points.
        
        Args:
            image_points: List of [x, y] pixel coordinates
            real_points: List of [lng, lat] GPS coordinates
        
        Returns:
            numpy.ndarray: 3x3 homography matrix or None if invalid
        """
        if len(image_points) < 4 or len(real_points) < 4:
            return None
        
        # Convert to numpy arrays with float64 precision
        src_pts = np.array(image_points, dtype=np.float64)
        dst_pts = np.array(real_points, dtype=np.float64)
        
        try:
            # Calculate homography using RANSAC for robustness
            # RANSAC ignores outliers (bad clicks)
            H, status = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 5.0)
            return H
        except Exception:
            return None