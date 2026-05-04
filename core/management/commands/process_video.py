from django.core.management.base import BaseCommand
from core.models import VideoFeed, ExtractedFrame
from core.utils.video_processor import VideoProcessor
from django.conf import settings
import os

class Command(BaseCommand):
    help = 'Process video and extract frames'

    def add_arguments(self, parser):
        parser.add_argument('video_id', type=int, help='Video ID to process')
        parser.add_argument('--fps', type=int, default=5, help='Frames per second to extract')
        parser.add_argument('--max-frames', type=int, default=100, help='Maximum frames to extract')

    def handle(self, *args, **options):
        video_id = options['video_id']
        fps = options['fps']
        max_frames = options['max_frames']
        
        try:
            video = VideoFeed.objects.get(id=video_id)
            self.stdout.write(f"Processing video: {video}")
            
            # Get full path to video file
            video_path = os.path.join(settings.MEDIA_ROOT, str(video.video_file))
            
            if not os.path.exists(video_path):
                self.stdout.write(self.style.ERROR(f"Video file not found: {video_path}"))
                return
            
            # Initialize processor
            processor = VideoProcessor(video_path)
            
            # Get video info
            self.stdout.write("Getting video information...")
            video_info = processor.get_video_info()
            
            if video_info:
                self.stdout.write(self.style.SUCCESS(f"Video Info: {video_info}"))
                
                # Update video metadata
                video.fps = video_info['fps']
                video.duration = video_info['duration']
                video.save()
            
            # Extract frames
            self.stdout.write(f"Extracting frames at {fps} FPS (max {max_frames} frames)...")
            extracted_frames = processor.extract_frames(fps=fps, max_frames=max_frames)
            
            if extracted_frames:
                # Delete old frames if any
                ExtractedFrame.objects.filter(video=video).delete()
                
                # Save frame records to database
                frame_objects = []
                for idx, frame_path in enumerate(extracted_frames):
                    frame_objects.append(
                        ExtractedFrame(
                            video=video,
                            frame_number=idx,
                            frame_path=frame_path
                        )
                    )
                
                ExtractedFrame.objects.bulk_create(frame_objects)
                
                # Update video status
                video.processed = True
                video.frame_count = len(extracted_frames)
                video.save()
                
                self.stdout.write(self.style.SUCCESS(
                    f"Successfully extracted {len(extracted_frames)} frames"
                ))
            else:
                self.stdout.write(self.style.ERROR("No frames extracted"))
                
        except VideoFeed.DoesNotExist:
            self.stdout.write(self.style.ERROR(f"Video with ID {video_id} not found"))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Error: {str(e)}"))
