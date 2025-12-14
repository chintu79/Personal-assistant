import speech_recognition as sr

def wake_word_detection():
    r = sr.Recognizer()

    with sr.Microphone() as source:
        print("Calibrating for background noise...")
        r.adjust_for_ambient_noise(source, duration=1)
        print("Ready. Say 'neo' to wake me.")

        while True:
            try:
                print("Listening for wake word...")
                audio = r.listen(source, phrase_time_limit=4)
                print("Recognizing...")

                word = r.recognize_google(audio).lower()
                print("Heard:", word)


            except sr.UnknownValueError:
                print("Could not understand audio")
            except sr.RequestError as e:
                print("API error:", e)
            except Exception as e:
                print("Error:", e)


if __name__ == "__main__":
    wake_word_detection()
