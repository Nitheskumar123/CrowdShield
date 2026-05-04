"""
Management Command: predict_crowd
------------------------------------------------------------------------------
Executes the Multi-Modal Crowd Analysis Pipeline.

This command serves as the central orchestrator for the Crowd Safety System.
It integrates three distinct perception layers to determine crowd risk:

1. 👁️ Phase 7: Visual Perception (Crowd Density & Velocity)
   - Uses CSRNet to count people and generate density maps.
   - Uses Optical Flow (Farneback) to detect movement speed and direction.

2. 📐 Phase 8: Spatial Perception (Homography Calibration)
   - Converts 2D pixel measurements into real-world meters.
   - Ensures velocity is reported in m/s (meters/second), not pixels/frame.

3. 🎙️ Phase 8.5: Auditory Perception (Panic Detection)
   - Analyzes audio tracks for screaming, high pitch, and chaos.
   - Serves as a validation layer for visual data.

Usage:
    python manage.py predict_crowd <video_id> [--skip-audio]

------------------------------------------------------------------------------
"""

from django.core.management.base import BaseCommand
from django.conf import settings
from django.utils import timezone
from django.db.models import Avg, Max

# Core Models
from core.models import VideoFeed, ExtractedFrame

# Machine Learning Models
from core.ml_models.predictor import CrowdPredictor
from core.ml_models.velocity_detector import VelocityDetector
from core.ml_models.audio_analyzer import AudioAnalyzer

# Utilities
from core.utils.homography_transformer import HomographyTransformer
from core.consumers import send_websocket_message

# Standard Libraries
import os
import cv2
import numpy as np
import traceback
import time
import json


class Command(BaseCommand):
    help = 'Run comprehensive multi-modal crowd prediction (Visual + Velocity + Audio)'

    def add_arguments(self, parser):
        parser.add_argument(
            'video_id', 
            type=int, 
            help='The ID of the VideoFeed to process'
        )
        parser.add_argument(
            '--skip-audio',
            action='store_true',
            help='Skip audio analysis (useful for silent CCTV feeds)'
        )

    def handle(self, *args, **options):
        """
        Main execution entry point.
        """
        video_id = options['video_id']
        skip_audio = options['skip_audio']
        start_time = time.time()

        try:
            # ==================================================================
            # 1. INITIALIZATION & SETUP
            # ==================================================================
            self.stdout.write(self.style.SUCCESS(f"🚀 Initializing Crowd Analysis for Video ID: {video_id}"))

            # Fetch Video Record
            try:
                video = VideoFeed.objects.get(id=video_id)
            except VideoFeed.DoesNotExist:
                self.stdout.write(self.style.ERROR(f"❌ Video with ID {video_id} not found in database."))
                return

            # Fetch Frames
            frames = ExtractedFrame.objects.filter(video=video).order_by('frame_number')
            total_frames = frames.count()

            if total_frames == 0:
                self.stdout.write(self.style.ERROR("❌ No extracted frames found. Please run 'process_video' command first."))
                return

            video_path = os.path.join(settings.MEDIA_ROOT, str(video.video_file))
            
            # --- FIX: Removed .title, using ID and Camera Name ---
            self.stdout.write(f"📂 Loading resources for: Video {video.id} - {video.camera.name} ({total_frames} frames)")

            # Send Initial WebSocket Handshake
            self._send_progress(video_id, 0, "Initializing AI models and calibration...")

            # ==================================================================
            # 2. PHASE 8: SPATIAL CALIBRATION (Homography)
            # ==================================================================
            # We must calculate the "Pixel-to-Meter Ratio" before initializing velocity.
            # If calibrated, we calculate the real ratio at the center of the image.
            
            pixel_ratio = 0.05  # Default fallback (5cm per pixel)
            calibration_status = "⚠️ UNCALIBRATED (Using default 0.05m)"
            is_calibrated = False

            if video.camera.is_calibrated:
                self.stdout.write("📐 Camera is calibrated. Calculating real-world dimensions...")
                try:
                    # Initialize Transformer
                    transformer = HomographyTransformer(video.camera)
                    
                    # Load the first frame to determine image center
                    first_frame_path = os.path.join(settings.MEDIA_ROOT, frames.first().frame_path)
                    if os.path.exists(first_frame_path):
                        img_sample = cv2.imread(first_frame_path)
                        if img_sample is not None:
                            height, width = img_sample.shape[:2]
                            center_x, center_y = width // 2, height // 2
                            
                            # Calculate real-world distance for 1 pixel movement at the center
                            real_ratio = transformer.calculate_pixel_to_meter_ratio(center_x, center_y)
                            
                            if real_ratio > 0:
                                pixel_ratio = real_ratio
                                is_calibrated = True
                                calibration_status = f"✅ CALIBRATED (1 px = {pixel_ratio:.4f} meters)"
                            else:
                                self.stdout.write(self.style.WARNING("⚠️ Calibration math returned 0. Reverting to default."))
                    else:
                        self.stdout.write(self.style.WARNING("⚠️ Could not load first frame for calibration check."))
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f"❌ Calibration Error: {str(e)}"))
                    traceback.print_exc()
            
            self.stdout.write(self.style.SUCCESS(f"📏 Distance Calibration: {calibration_status}"))

            # ==================================================================
            # 3. PHASE 8.5: AUDIO PERCEPTION
            # ==================================================================
            # Extract and analyze audio track if available
            
            audio_analyzer = AudioAnalyzer()
            audio_results = None
            has_audio = False
            
            if not skip_audio:
                self.stdout.write("🎙️ Checking video for audio track...")
                has_audio_track = AudioAnalyzer.check_video_has_audio(video_path)
                
                if has_audio_track:
                    self.stdout.write(self.style.SUCCESS("✅ Audio track detected."))
                    self._send_progress(video_id, 5, "Extracting and analyzing audio track...")
                    
                    # Prepare audio directory
                    audio_dir = os.path.join(settings.MEDIA_ROOT, 'audio', f'video_{video.id}')
                    os.makedirs(audio_dir, exist_ok=True)
                    audio_export_path = os.path.join(audio_dir, 'extracted_audio.wav')
                    
                    # Extract WAV
                    extracted_path = audio_analyzer.extract_audio_from_video(video_path, audio_export_path)
                    
                    if extracted_path:
                        self.stdout.write("📊 analyzing spectral features (Pitch, RMS, Chaos)...")
                        
                        # Use video metadata for sync, fallback to defaults
                        vid_fps = video.fps if video.fps else 30
                        vid_dur = video.duration if video.duration else (total_frames / vid_fps)
                        
                        audio_results = audio_analyzer.analyze_audio_file(
                            extracted_path, 
                            vid_dur, 
                            vid_fps
                        )
                        
                        if audio_results.get('has_audio'):
                            has_audio = True
                            self.stdout.write(self.style.SUCCESS("✅ Audio analysis complete."))
                        else:
                            self.stdout.write(self.style.WARNING("⚠️ Audio analysis failed to return data."))
                    else:
                        self.stdout.write(self.style.WARNING("⚠️ Audio extraction failed."))
                else:
                    self.stdout.write(self.style.WARNING("🔇 No audio track found in video file."))
            else:
                self.stdout.write("⏭️ Skipping audio analysis (--skip-audio flag is set).")

            # Update Video Model with Audio Status
            video.has_audio = has_audio
            video.audio_analyzed = has_audio
            video.save()

            # ==================================================================
            # 4. PHASE 7: MODEL LOADING (Visual & Velocity)
            # ==================================================================
            self._send_progress(video_id, 10, "Loading AI Vision Models...")
            
            # Load CSRNet (Crowd Counting)
            self.stdout.write("🧠 Loading CSRNet (Crowd Counting Model)...")
            crowd_predictor = CrowdPredictor()
            crowd_predictor.load_model()
            
            # Initialize Velocity Detector (Optical Flow)
            # CRITICAL: Passing the calibrated 'pixel_ratio' here connects Phase 8 to Phase 7
            self.stdout.write(f"🧠 Initializing Velocity Detector with ratio: {pixel_ratio:.5f}")
            velocity_detector = VelocityDetector(
                fps=video.fps if video.fps else 30,
                pixel_to_meter_ratio=pixel_ratio
            )

            # ==================================================================
            # 5. PREPARE OUTPUT DIRECTORIES
            # ==================================================================
            heatmap_dir = os.path.join(settings.MEDIA_ROOT, 'heatmaps', f'video_{video.id}')
            density_dir = os.path.join(settings.MEDIA_ROOT, 'density_maps', f'video_{video.id}')
            flow_dir = os.path.join(settings.MEDIA_ROOT, 'flow_maps', f'video_{video.id}')
            
            os.makedirs(heatmap_dir, exist_ok=True)
            os.makedirs(density_dir, exist_ok=True)
            os.makedirs(flow_dir, exist_ok=True)

            # ==================================================================
            # 6. MAIN PROCESSING LOOP
            # ==================================================================
            self.stdout.write(self.style.SUCCESS(f"▶️ Starting frame-by-frame analysis..."))
            
            # Global Accumulators for Video-Level Stats
            stats = {
                'total_count': 0, 'max_count': 0,
                'total_velocity': 0, 'max_velocity': 0,
                'total_panic': 0, 'max_panic': 0,
                'total_audio_panic': 0, 'max_audio_panic': 0,
                'stampede_frames': 0, 'scream_frames': 0,
                'danger_frames': 0, 'critical_frames': 0
            }
            
            prev_frame_path = None
            
            # Loop through all frames
            for idx, frame in enumerate(frames, 1):
                frame_full_path = os.path.join(settings.MEDIA_ROOT, frame.frame_path)
                
                # Validation
                if not os.path.exists(frame_full_path):
                    self.stdout.write(self.style.WARNING(f"⚠️ Missing frame file: {frame.frame_path}"))
                    continue

                # --- A. VISUAL DENSITY ANALYSIS (CSRNet) ---
                try:
                    result = crowd_predictor.predict_from_path(frame_full_path)
                    count = result['count']
                    
                    # Generate and Save Heatmap (Visual Overlay)
                    heatmap_filename = f"heatmap_{frame.frame_number:04d}.jpg"
                    crowd_predictor.generate_heatmap(
                        result['density_map'], 
                        result['original_image'],
                        save_path=os.path.join(heatmap_dir, heatmap_filename)
                    )
                    
                    # Generate and Save Raw Density Map
                    density_filename = f"density_{frame.frame_number:04d}.jpg"
                    crowd_predictor.generate_density_map_image(
                        result['density_map'],
                        save_path=os.path.join(density_dir, density_filename)
                    )
                    
                    # Update Frame Data
                    frame.crowd_count = count
                    frame.heatmap_path = f"heatmaps/video_{video.id}/{heatmap_filename}"
                    frame.density_map_path = f"density_maps/video_{video.id}/{density_filename}"
                    
                    # Update Stats
                    stats['total_count'] += count
                    stats['max_count'] = max(stats['max_count'], count)
                    
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f"❌ CSRNet Failed on Frame {idx}: {e}"))
                    count = 0  # Fallback

                # --- B. VELOCITY ANALYSIS (Optical Flow) ---
                velocity_analysis = None
                
                if prev_frame_path and os.path.exists(prev_frame_path):
                    try:
                        # Compare current frame vs previous frame
                        velocity_analysis = velocity_detector.process_frame_pair(
                            frame_full_path,
                            prev_frame_path
                        )
                        
                        if velocity_analysis:
                            # Apply data to frame
                            frame.avg_velocity = velocity_analysis['avg_velocity']
                            frame.max_velocity = velocity_analysis['max_velocity']
                            frame.velocity_uniformity = velocity_analysis['uniformity']
                            frame.panic_score = velocity_analysis['panic_score']
                            frame.movement_state = velocity_analysis['movement_state']
                            
                            # Update Stats
                            stats['total_velocity'] += velocity_analysis['avg_velocity']
                            stats['max_velocity'] = max(stats['max_velocity'], velocity_analysis['max_velocity'])
                            stats['total_panic'] += velocity_analysis['panic_score']
                            stats['max_panic'] = max(stats['max_panic'], velocity_analysis['panic_score'])
                            
                    except Exception as e:
                        self.stdout.write(self.style.ERROR(f"❌ Velocity Failed on Frame {idx}: {e}"))
                else:
                    # First frame has zero velocity
                    frame.avg_velocity = 0.0
                    frame.max_velocity = 0.0
                    frame.velocity_uniformity = 1.0
                    frame.movement_state = 'STATIONARY'

                # --- C. AUDIO PANIC SYNC ---
                current_audio_panic = 0.0
                
                if has_audio and audio_results:
                    # Calculate matching index in audio array
                    # Note: Audio chunks are 1:1 with video frames if calculated correctly
                    audio_idx = idx - 1
                    
                    if audio_idx < len(audio_results['frame_analyses']):
                        audio_data = audio_results['frame_analyses'][audio_idx]
                        
                        frame.audio_panic_score = audio_data['audio_panic_score']
                        frame.audio_intensity = audio_data['audio_intensity']
                        frame.has_scream = audio_data['has_scream']
                        
                        current_audio_panic = audio_data['audio_panic_score']
                        
                        stats['total_audio_panic'] += current_audio_panic
                        stats['max_audio_panic'] = max(stats['max_audio_panic'], current_audio_panic)
                        
                        if frame.has_scream:
                            stats['scream_frames'] += 1
                    else:
                        # Handle audio length mismatch (edge case)
                        frame.audio_panic_score = 0.0

                # --- D. MULTI-MODAL DECISION LOGIC (STAMPEDE DETECTION) ---
                is_stampede = False
                
                # Logic: Combine Visual Velocity + Visual Chaos + Audio Screaming
                if velocity_analysis:
                    # 1. Visual Stampede Criteria (Fast + High Density + Chaos)
                    visual_danger = (frame.get_stampede_status() or frame.panic_score > 80)
                    
                    # 2. Audio Stampede Criteria (High Screaming Score)
                    audio_danger = (current_audio_panic > 85)
                    
                    # 3. Combined Trigger
                    if visual_danger or audio_danger:
                        is_stampede = True
                        stats['stampede_frames'] += 1
                        
                        # Generate Alert Message
                        alert_reasons = []
                        if frame.get_stampede_status(): alert_reasons.append("High Velocity/Density")
                        if frame.panic_score > 80: alert_reasons.append("Visual Chaos")
                        if audio_danger: alert_reasons.append("Screaming Detected")
                        
                        reason_str = ", ".join(alert_reasons)
                        
                        # Send High Priority Alert
                        alert_msg = f"🚨 STAMPEDE: {count} people, {frame.avg_velocity:.1f} m/s [{reason_str}]"
                        
                        send_websocket_message(
                            video_id, 'risk_alert',
                            {
                                'frame_number': frame.frame_number,
                                'risk_score': 100,
                                'risk_level': 'STAMPEDE',
                                'crowd_count': count,
                                'velocity': frame.avg_velocity,
                                'audio_panic_score': current_audio_panic,
                                'message': alert_msg
                            }
                        )
                        
                        self.stdout.write(self.style.ERROR(f"  --> {alert_msg}"))

                # Finalize Frame
                frame.predicted = True
                frame.save()
                
                # Store for next iteration
                prev_frame_path = frame_full_path

                # --- E. LIVE CONSOLE & WEBSOCKET UPDATES ---
                # Build status string
                status_icon = "✅"
                if is_stampede: status_icon = "🚨"
                elif frame.has_scream: status_icon = "🎤"
                elif velocity_analysis and velocity_analysis['movement_state'] == 'PANIC': status_icon = "⚠️"
                
                vel_str = f" | Vel: {frame.avg_velocity:.2f} m/s" if velocity_analysis else ""
                aud_str = f" | Audio: {current_audio_panic:.0f}" if has_audio else ""
                
                self.stdout.write(f"{status_icon} Frame {idx}/{total_frames}: {count} people{vel_str}{aud_str}")

                # Send Standard Update (Throttled to save bandwidth)
                if idx % 5 == 0 or is_stampede:
                    send_websocket_message(
                        video_id, 'frame_processed',
                        {
                            'frame_number': frame.frame_number,
                            'total_frames': total_frames,
                            'crowd_count': count,
                            'velocity': frame.avg_velocity,
                            'audio_panic': current_audio_panic,
                            'message': f"Frame {idx}: {count} people ({frame.movement_state})"
                        }
                    )
                    
                    # Update Progress Bar
                    progress_pct = int((idx / total_frames) * 100)
                    self._send_progress(video_id, progress_pct, f"Analyzing frame {idx}/{total_frames}...")

            # ==================================================================
            # 7. FINAL AGGREGATION & DATABASE UPDATE
            # ==================================================================
            self.stdout.write("\n" + "="*60)
            self.stdout.write("💾 Saving Final Statistics...")
            
            processed_count = frames.filter(predicted=True).count()
            
            if processed_count > 0:
                # Calculate Averages
                video.total_crowd_count = stats['total_count']
                video.avg_crowd_count = stats['total_count'] / processed_count
                video.max_crowd_count = stats['max_count']
                
                # Velocity Stats (exclude first frame which is always 0)
                vel_frames = processed_count - 1 if processed_count > 1 else 1
                video.avg_velocity = stats['total_velocity'] / vel_frames
                video.max_velocity = stats['max_velocity']
                video.avg_panic_score = stats['total_panic'] / vel_frames
                video.max_panic_score = stats['max_panic']
                
                # Audio Stats
                if has_audio:
                    video.avg_audio_panic_score = stats['total_audio_panic'] / processed_count
                    video.max_audio_panic_score = stats['max_audio_panic']
                
                # Flags
                video.scream_detected = (stats['scream_frames'] > 0)
                video.chaos_audio_detected = (stats['max_audio_panic'] > 70)
                video.stampede_detected = (stats['stampede_frames'] > 0)
                
                # Mark Complete
                video.prediction_completed = True
                video.save()
            
            # ==================================================================
            # 8. FINAL SUMMARY & REPORT
            # ==================================================================
            execution_time = time.time() - start_time
            
            self.stdout.write(self.style.SUCCESS("📊 MULTI-MODAL ANALYSIS COMPLETE"))
            self.stdout.write("="*60)
            self.stdout.write(f"⏱️ Time Taken:      {execution_time:.2f} seconds")
            self.stdout.write(f"📏 Calibration:     {calibration_status}")
            self.stdout.write(f"👥 Avg Crowd:       {video.avg_crowd_count:.1f} people")
            self.stdout.write(f"🏃 Avg Velocity:    {video.avg_velocity:.2f} m/s")
            self.stdout.write(f"🔊 Audio Analyzed:  {'Yes' if has_audio else 'No'}")
            
            if has_audio:
                self.stdout.write(f"🎤 Screams Detected: {stats['scream_frames']} frames")
            
            if stats['stampede_frames'] > 0:
                self.stdout.write(self.style.ERROR(f"\n🚨 DANGER: {stats['stampede_frames']} Stampede Frames Detected!"))
                completion_msg = f"Analysis Complete. 🚨 {stats['stampede_frames']} Stampede Frames Detected!"
            else:
                self.stdout.write(self.style.SUCCESS("\n✅ Analysis Clean. No Stampede Detected."))
                completion_msg = "Analysis Complete. Crowd behavior is normal."

            # Send Final Completion Signal
            send_websocket_message(
                video_id,
                'processing_complete',
                {
                    'message': completion_msg,
                    'video_id': video_id,
                    'total_frames': total_frames,
                    'stampede_detected': video.stampede_detected
                }
            )

        except KeyboardInterrupt:
            self.stdout.write(self.style.WARNING("\n🛑 Processing interrupted by user."))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"❌ Critical System Error: {str(e)}"))
            traceback.print_exc()
            self._send_error(video_id, str(e))

    def _send_progress(self, video_id, percent, message):
        """Helper to send progress updates"""
        send_websocket_message(
            video_id, 'progress_update',
            {
                'stage': 'multimodal_prediction',
                'progress': percent,
                'message': message
            }
        )

    def _send_error(self, video_id, error_msg):
        """Helper to send error updates"""
        send_websocket_message(
            video_id, 'error',
            {'message': f"Processing Failed: {error_msg}"}
        )