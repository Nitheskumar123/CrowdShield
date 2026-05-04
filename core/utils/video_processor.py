import cv2
import os
from pathlib import Path
from django.conf import settings

class VideoProcessor:
    """Handles video processing operations like frame extraction"""
    
    def __init__(self, video_path):
        self.video_path = video_path
        self.cap = None
        
    def extract_frames(self, fps=5, max_frames=100):
        """
        Extract frames from video at specified FPS
        
        Args:
            fps: Frames per second to extract (default: 5)
            max_frames: Maximum number of frames to extract (default: 100)
            
        Returns:
            List of extracted frame paths
        """
        try:
            # Open video file
            self.cap = cv2.VideoCapture(self.video_path)
            
            if not self.cap.isOpened():
                print(f"Error: Could not open video {self.video_path}")
                return []
            
            # Get video properties
            video_fps = self.cap.get(cv2.CAP_PROP_FPS)
            total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
            
            print(f"Video FPS: {video_fps}, Total Frames: {total_frames}")
            
            # Calculate frame interval
            frame_interval = int(video_fps / fps) if video_fps > fps else 1
            
            # Create output directory
            video_name = Path(self.video_path).stem
            output_dir = Path(settings.MEDIA_ROOT) / 'frames' / video_name
            output_dir.mkdir(parents=True, exist_ok=True)
            
            extracted_frames = []
            frame_count = 0
            saved_count = 0
            
            while True:
                ret, frame = self.cap.read()
                
                if not ret:
                    break
                
                # Save frame at intervals
                if frame_count % frame_interval == 0 and saved_count < max_frames:
                    frame_filename = f"frame_{saved_count:04d}.jpg"
                    frame_path = output_dir / frame_filename
                    
                    # Save frame
                    cv2.imwrite(str(frame_path), frame)
                    
                    # Store relative path for database
                    relative_path = f"frames/{video_name}/{frame_filename}"
                    extracted_frames.append(relative_path)
                    
                    saved_count += 1
                    print(f"Extracted frame {saved_count}/{max_frames}")
                
                frame_count += 1
                
                if saved_count >= max_frames:
                    break
            
            self.cap.release()
            print(f"Successfully extracted {saved_count} frames")
            return extracted_frames
            
        except Exception as e:
            print(f"Error extracting frames: {str(e)}")
            if self.cap:
                self.cap.release()
            return []
    
    def get_video_info(self):
        """Get basic information about the video"""
        try:
            self.cap = cv2.VideoCapture(self.video_path)
            
            if not self.cap.isOpened():
                return None
            
            info = {
                'fps': self.cap.get(cv2.CAP_PROP_FPS),
                'frame_count': int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT)),
                'width': int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                'height': int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
                'duration': self.cap.get(cv2.CAP_PROP_FRAME_COUNT) / self.cap.get(cv2.CAP_PROP_FPS)
            }
            
            self.cap.release()
            return info
            
        except Exception as e:
            print(f"Error getting video info: {str(e)}")
            if self.cap:
                self.cap.release()
            return None
