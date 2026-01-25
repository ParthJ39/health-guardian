"""
Audio transcription utility using SpeechRecognition library.
"""

import speech_recognition as sr
import logging
import io
import os
from typing import Optional

logger = logging.getLogger(__name__)

class AudioTranscriber:
    """Helper class for transcribing audio files."""
    
    @staticmethod
    def transcribe_audio(audio_bytes: bytes) -> Optional[str]:
        """
        Transcribe audio bytes to text using Google Web Speech API.
        
        Args:
            audio_bytes: Raw audio bytes
            
        Returns:
            Transcribed text or None if failed
        """
        recognizer = sr.Recognizer()
        
        try:
            # Create a virtual file from bytes
            audio_file = io.BytesIO(audio_bytes)
            
            # Load audio file
            with sr.AudioFile(audio_file) as source:
                # Record the audio data
                audio_data = recognizer.record(source)
                
                # Recognize using Google Web Speech API (default)
                # Note: This requires internet connection
                text = recognizer.recognize_google(audio_data)
                
                logger.info(f"Audio transcription successful: {text[:50]}...")
                return text
                
        except sr.UnknownValueError:
            logger.warning("Speech Recognition could not understand audio")
            return None
        except sr.RequestError as e:
            logger.error(f"Could not request results from Speech Recognition service; {e}")
            return None
        except Exception as e:
            logger.error(f"Error during transcription: {e}")
            return None
