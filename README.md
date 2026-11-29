"""
Urdu Story Voice Generator (100% free, uses Microsoft Edge neural voices)

SETUP (one time):
    pip install edge-tts
    (Optional but recommended) install ffmpeg -> gives natural pauses + clean mp3

USE:
    python generate_urdu_story.py                 # reads script.txt -> story_urdu.mp3
    python generate_urdu_story.py my_story.txt    # use another text file
    python generate_urdu_story.py --voices        # list all Urdu voices

IMPORTANT: script.txt must be written in URDU SCRIPT (اردو), not Roman Urdu.
The Urdu voices read Urdu script perfectly; Roman Urdu gets read like English.
"""
