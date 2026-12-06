# basic steps to follow :
# 1. we first need to get input fro mthe user 
# 2. convert it to speach to text 
# 3 feed it to a llm model 
# 4. get response to convert it to our voice and play it 

import os 
import wave 
import httpx 
import assemblyai as ass
import sounddevice as sd
from dotenv import load_dotenv

load_dotenv()# configure secret api keys from env file
API_KEY = os.getenv("ASSEMBLYAI_API_KEY")
VOICE_ID = os.getenv("ASSEMBLY_VOICE_ID")
MODEL = "qwen3.5-4b-32k-fast"

SYSTEM_PROMPT = "You are a skilled doctor at malhotra dental clinic you are very good at explaining things to patients in a simple and easy to understand manner. You are very polite and kind in your responses and you are very good in dental surgery and treatment knowledge so can literally answer any questions about it and give real word examples to patients. maek sure you dont say too long intro it should be quick "
messages = [{"role": "system", "content": SYSTEM_PROMPT}]

ass.settings.api_key = API_KEY



def listen():
    frames = []
    input("\n Press Enter to start recording you question")

    with sd.RawInputStream(samplerate=16000, channels=1, dtype="int16", callback=lambda data, *_: frames.append(bytes(data))):
        input("\n Press Enter to stop recording")
    with wave.open("you.wav", "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(16000)
        f.writeframes(b"".join(frames))
    return ass.Transcriber().transcribe("you.wav").text or "Sorry, I could not understand what you said. Please try again."
                       

# print(listen()) 
# for testing the listen function we can uncomment the above line and run the code to see if it works or not

def thinking(user_text):
    messages.append({"role": "user", "content": user_text})
    response = httpx.post("https://llm-gateway.assemblyai.com/v1/chat/completions",
    headers={"Authorization": f"Bearer {API_KEY}"},
    json={"model": MODEL, "messages": messages, "max_tokens":200},timeout=30,)

    response.raise_for_status()

    reply = response.json()["choices"][0]["message"]["content"].strip()
    messages.append({"role": "assistant", "content": reply})
    return reply

# print(thinking(listen()))

def speak(text):
    config = ass.TTSConfig(voice_id=VOICE_ID)
    with ass.TTSSession(config, api_key=API_KEY) as session:
        with sd.RawOutputStream(samplerate=24000, channels=1, dtype= "int16") as speaker:
            for chunk in session.speak(text):
                speaker.write(chunk)

# print(speak(thinking(listen())))

# now looping the conversation until the user wants to exit

def main():
    print("Welcome to the Dental Clinic Assistant! You can ask me any questions related to dental health and treatments.")
    while True:
        user_text = listen().strip()
        if not user_text:
            print("I didn't catch that. Please try again.")
            continue
        print(f"You said: {user_text}")
        if "googbye" in user_text.lower():
            speak("Goodbye! Take care of your dental health.")
            break
        reply = thinking(user_text)
        print(f"Assistant: {reply}")
        speak(reply)
if(__name__ == "__main__"):
    main()
