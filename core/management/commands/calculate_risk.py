from django.core.management.base import BaseCommand
from core.models import VideoFeed, ExtractedFrame
from core.utils.risk_calculator import RiskCalculator
from core.consumers import send_websocket_message


class Command(BaseCommand):
    help = 'Calculate risk scores with audio factors'
    
    def add_arguments(self, parser):
        parser.add_argument('video_id', type=int, help='Video ID to process')
    
    def handle(self, *args, **options):
        video_id = options['video_id']
        
        try:
            video = VideoFeed.objects.get(id=video_id)
            
            if not video.prediction_completed:
                self.stdout.write(self.style.ERROR(
                    "Predictions not completed. Run 'predict_crowd' first."
                ))
                return
            
            frames = ExtractedFrame.objects.filter(video=video, predicted=True)
            
            if not frames.exists():
                self.stdout.write(self.style.ERROR("No predicted frames found"))
                return
            
            total_frames = frames.count()
            has_audio = video.has_audio
            
            self.stdout.write(f"Calculating risk for {total_frames} frames (multi-modal: audio {'✅' if has_audio else '❌'})...")
            
            send_websocket_message(
                video_id,
                'progress_update',
                {
                    'stage': 'risk_calculation',
                    'progress': 0,
                    'message': 'Starting multi-modal risk assessment...'
                }
            )
            
            venue_capacity = video.camera.venue.capacity
            
            total_risk = 0
            max_risk = 0
            critical_frames = 0
            danger_frames = 0
            stampede_frames = 0
            
            for idx, frame in enumerate(frames, 1):
                # Calculate risk with ALL factors (density + velocity + visual panic + audio panic)
                risk_data = RiskCalculator.calculate_frame_risk(
                    frame.crowd_count,
                    venue_capacity,
                    velocity=frame.avg_velocity,
                    panic_score=frame.panic_score,
                    audio_panic_score=frame.audio_panic_score  # NEW
                )
                
                # Check for stampede (multi-modal)
                is_stampede = RiskCalculator.check_stampede_condition(
                    risk_data['density'],
                    frame.avg_velocity,
                    frame.panic_score,
                    frame.audio_panic_score  # NEW
                )
                
                # Update frame
                frame.risk_score = risk_data['risk_score']
                frame.risk_level = risk_data['risk_level']
                frame.crowd_density = risk_data['density']
                frame.save()
                
                # Update statistics
                total_risk += risk_data['risk_score']
                max_risk = max(max_risk, risk_data['risk_score'])
                
                if is_stampede or risk_data['risk_level'] == 'CRITICAL':
                    critical_frames += 1
                    stampede_frames += (1 if is_stampede else 0)
                elif risk_data['risk_level'] == 'DANGER':
                    danger_frames += 1
                
                # Send alert for high-risk
                if risk_data['risk_score'] >= 80 or is_stampede:
                    alert_msg = risk_data['risk_message']
                    if is_stampede:
                        alert_msg = f"🚨 STAMPEDE: Density {risk_data['density']:.2f}, Velocity {frame.avg_velocity:.1f} m/s"
                        if has_audio:
                            alert_msg += f", Audio Panic {frame.audio_panic_score:.0f}"
                    
                    send_websocket_message(
                        video_id,
                        'risk_alert',
                        {
                            'frame_number': frame.frame_number,
                            'risk_score': risk_data['risk_score'],
                            'risk_level': 'STAMPEDE' if is_stampede else risk_data['risk_level'],
                            'crowd_count': frame.crowd_count,
                            'velocity': frame.avg_velocity,
                            'panic_score': frame.panic_score,
                            'audio_panic_score': frame.audio_panic_score,
                            'message': alert_msg
                        }
                    )
                
                # Progress
                progress_percent = int((idx / total_frames) * 100)
                send_websocket_message(
                    video_id,
                    'progress_update',
                    {
                        'stage': 'risk_calculation',
                        'progress': progress_percent,
                        'message': f'Analyzing frame {idx}/{total_frames}...'
                    }
                )
                
                # Console output
                color = risk_data['risk_color']
                if color == 'success':
                    style = self.style.SUCCESS
                elif color == 'warning':
                    style = self.style.WARNING
                else:
                    style = self.style.ERROR
                
                stampede_indicator = " 🚨 STAMPEDE" if is_stampede else ""
                audio_indicator = f" | Audio: {frame.audio_panic_score:.0f}" if has_audio else ""
                scream_indicator = " 🎤" if frame.has_scream else ""
                
                self.stdout.write(style(
                    f"Frame {frame.frame_number}: "
                    f"{frame.crowd_count} people | "
                    f"Density: {risk_data['density']:.3f} | "
                    f"Velocity: {frame.avg_velocity:.1f} m/s | "
                    f"Visual Panic: {frame.panic_score:.0f}"
                    f"{audio_indicator}{scream_indicator} | "
                    f"Risk: {risk_data['risk_score']:.1f} ({risk_data['risk_level']})"
                    f"{stampede_indicator}"
                ))
            
            # Calculate video-level statistics
            avg_risk = total_risk / frames.count()
            overall_level = RiskCalculator.get_risk_level(max_risk)
            
            # Update video
            video.avg_risk_score = avg_risk
            video.max_risk_score = max_risk
            video.risk_level = overall_level
            video.risk_calculated = True
            video.save()
            
            # Send completion
            send_websocket_message(
                video_id,
                'processing_complete',
                {
                    'message': f'Multi-modal risk assessment complete! Overall: {overall_level}',
                    'video_id': video_id,
                    'total_frames': total_frames
                }
            )
            
            # Summary
            self.stdout.write("\n" + "="*60)
            self.stdout.write(self.style.SUCCESS("📊 MULTI-MODAL RISK ASSESSMENT COMPLETE"))
            self.stdout.write("="*60)
            self.stdout.write(f"Average Risk Score: {avg_risk:.2f}")
            self.stdout.write(f"Maximum Risk Score: {max_risk:.2f}")
            self.stdout.write(f"Overall Risk Level: {overall_level}")
            self.stdout.write(f"\nFrame Distribution:")
            self.stdout.write(f"  🔴 Critical: {critical_frames}")
            self.stdout.write(f"  🟠 Danger: {danger_frames}")
            self.stdout.write(f"  🟡 Caution: {frames.filter(risk_level='CAUTION').count()}")
            self.stdout.write(f"  🟢 Safe: {frames.filter(risk_level='SAFE').count()}")
            
            if has_audio:
                self.stdout.write(f"\nAudio Analysis:")
                self.stdout.write(f"  Avg Audio Panic: {video.avg_audio_panic_score:.1f}")
                self.stdout.write(f"  Max Audio Panic: {video.max_audio_panic_score:.1f}")
                self.stdout.write(f"  Scream Detected: {'YES' if video.scream_detected else 'NO'}")
            
            if stampede_frames > 0:
                self.stdout.write(self.style.ERROR(f"\n🚨 STAMPEDE CONDITIONS in {stampede_frames} frames!"))
        
        except VideoFeed.DoesNotExist:
            self.stdout.write(self.style.ERROR(f"Video {video_id} not found"))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Error: {str(e)}"))
            import traceback
            traceback.print_exc()

