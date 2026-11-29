"""Speech service contracts with a dependency-free development implementation."""


class SpeechService:
    def speak(self, text: str) -> None:
        raise NotImplementedError


class ConsoleSpeechService(SpeechService):
    def speak(self, text: str) -> None:
        print(f"[语音] {text}")


class Pyttsx3SpeechService(SpeechService):
    def __init__(self) -> None:
        import pyttsx3

        self._engine = pyttsx3.init()

    def speak(self, text: str) -> None:
        self._engine.say(text)
        self._engine.runAndWait()

